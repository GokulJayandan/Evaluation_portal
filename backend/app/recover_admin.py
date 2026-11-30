"""Manually triggered diagnosis and credential recovery for exactly one admin.

This module is never run on application startup. It is intended to be run by
the "Production admin recovery" GitHub workflow (or an operator shell) with:

    ADMIN_RECOVERY_DATABASE_URL  database URL (the migration/owner credential)
    ADMIN_RECOVERY_EMAIL         email of the one admin to inspect or recover
    ADMIN_RECOVERY_PASSWORD      new password (reset) / password to test (check)
    ADMIN_RECOVERY_CONFIRM       must equal CONFIRMATION_PHRASE for reset
    ADMIN_RECOVERY_RESET_MFA     "true" to also clear MFA enrollment (reset only)

Modes:
    check  read-only; reports booleans/counts only, never user data or hashes
    create creates the first admin only when no admin exists at all (for
           when startup bootstrap did not run); needs CREATE_CONFIRMATION_PHRASE
           and ADMIN_RECOVERY_NAME (optional, default "Administrator")
    reset  sets a new password for exactly one active admin, revokes its
           sessions, forces a password change at next sign-in, optionally
           clears its MFA enrollment, and writes an audit log row

The password and email are never printed or logged.
"""

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import normalize_async_database_url
from .models import AdminMFA, AuditLog, Role, Session as LoginSession, User
from .security import hash_password, verify_password

CONFIRMATION_PHRASE = "RESET ONE ADMIN"
CREATE_CONFIRMATION_PHRASE = "CREATE FIRST ADMIN"
RECOVERY_ACTION = "ADMIN_CREDENTIAL_RECOVERED"
CREATE_ACTION = "FIRST_ADMIN_CREATED_MANUALLY"
_BOOTSTRAP_LOCK_ID = 684_209_177  # shared with app.bootstrap so the two never race
_RECOVERY_LOCK_ID = 684_209_178


class RecoveryError(Exception):
    """A refusal that is safe to show to the operator."""


def strong_password(password: str) -> bool:
    return (
        len(password) >= 16
        and any(c.islower() for c in password)
        and any(c.isupper() for c in password)
        and any(c.isdigit() for c in password)
        and any(not c.isalnum() for c in password)
    )


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain[:1]}***" if domain else "***"


@dataclass(frozen=True)
class CheckReport:
    schema_revision: str | None
    admin_count: int
    active_admin_count: int
    email_matches_admin: bool
    email_matches_non_admin: bool
    display_name_matches: int
    admin_is_active: bool | None
    password_verifies: bool | None
    must_change_password: bool | None
    mfa_row_exists: bool | None
    mfa_enabled: bool | None
    active_sessions: int | None
    failed_logins_last_24h: int
    latest_failed_login_at: datetime | None

    def lines(self) -> list[str]:
        def fmt(value):
            if value is None:
                return "n/a"
            if isinstance(value, datetime):
                return value.isoformat()
            return str(value).lower() if isinstance(value, bool) else str(value)

        return [f"{name}={fmt(getattr(self, name))}" for name in self.__dataclass_fields__]


async def check(db: AsyncSession, email: str, password: str | None) -> CheckReport:
    """Read-only diagnosis. Returns booleans and counts only."""
    identifier = email.strip()
    try:
        revision = (await db.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
    except Exception:  # noqa: BLE001 - table may be missing on an unmigrated database
        await db.rollback()
        revision = None
    admin_count = (await db.execute(select(func.count()).select_from(User).where(User.role == Role.ADMIN))).scalar_one()
    active_admins = (await db.execute(select(func.count()).select_from(User).where(User.role == Role.ADMIN, User.is_active.is_(True)))).scalar_one()
    matched = (await db.execute(select(User).where(func.lower(User.email) == identifier.casefold()))).scalar_one_or_none()
    admin = matched if matched is not None and matched.role == Role.ADMIN else None
    name_matches = (await db.execute(select(func.count()).select_from(User).where(func.lower(User.display_name) == identifier.casefold()))).scalar_one()
    since = datetime.now(UTC) - timedelta(hours=24)
    failed = (await db.execute(select(func.count(), func.max(AuditLog.occurred_at)).where(AuditLog.action == "LOGIN_FAILED", AuditLog.occurred_at >= since))).one()

    mfa = await db.get(AdminMFA, admin.id) if admin else None
    sessions = None
    if admin:
        sessions = (await db.execute(select(func.count()).select_from(LoginSession).where(
            LoginSession.user_id == admin.id, LoginSession.revoked_at.is_(None),
            LoginSession.absolute_expires_at > datetime.now(UTC),
        ))).scalar_one()
    return CheckReport(
        schema_revision=revision,
        admin_count=admin_count,
        active_admin_count=active_admins,
        email_matches_admin=admin is not None,
        email_matches_non_admin=matched is not None and admin is None,
        display_name_matches=name_matches,
        admin_is_active=admin.is_active if admin else None,
        password_verifies=verify_password(admin.password_hash, password) if admin and password else None,
        must_change_password=admin.must_change_password if admin else None,
        mfa_row_exists=(mfa is not None) if admin else None,
        mfa_enabled=bool(mfa and mfa.enabled_at) if admin else None,
        active_sessions=sessions,
        failed_logins_last_24h=failed[0],
        latest_failed_login_at=failed[1],
    )


@dataclass(frozen=True)
class ResetResult:
    user_id: str
    sessions_revoked: int
    mfa_reset: bool


async def reset(db: AsyncSession, email: str, password: str, confirmation: str, reset_mfa: bool, run_reference: str | None = None) -> ResetResult:
    """Reset exactly one active admin's password in a single transaction."""
    if confirmation != CONFIRMATION_PHRASE:
        raise RecoveryError(f"Confirmation must be exactly '{CONFIRMATION_PHRASE}'")
    identifier = email.strip()
    if not identifier or "@" not in identifier:
        raise RecoveryError("ADMIN_RECOVERY_EMAIL must be the admin's email address")
    if not strong_password(password):
        raise RecoveryError("ADMIN_RECOVERY_PASSWORD must be 16+ characters with uppercase, lowercase, a digit, and a symbol")

    async with db.begin():
        await db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _RECOVERY_LOCK_ID})
        matches = (await db.execute(
            select(User).where(func.lower(User.email) == identifier.casefold()).with_for_update().limit(2)
        )).scalars().all()
        if len(matches) != 1:
            raise RecoveryError(f"Expected exactly one account with that email, found {len(matches)}")
        user = matches[0]
        if user.role != Role.ADMIN:
            raise RecoveryError("The account with that email is not an administrator; refusing")
        if not user.is_active:
            raise RecoveryError("The administrator account is inactive; refusing")

        now = datetime.now(UTC)
        user.password_hash = hash_password(password)
        user.must_change_password = True
        user.credential_expires_at = None
        revoked = await db.execute(
            update(LoginSession)
            .where(LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        mfa_reset = False
        if reset_mfa:
            mfa_reset = (await db.execute(delete(AdminMFA).where(AdminMFA.user_id == user.id))).rowcount > 0
        db.add(AuditLog(
            actor_id=None,
            actor_role=None,
            action=RECOVERY_ACTION,
            target_type="user",
            target_id=str(user.id),
            after_data={
                "password_reset": True,
                "must_change_password": True,
                "sessions_revoked": revoked.rowcount,
                "mfa_reset_requested": reset_mfa,
                "mfa_reset": mfa_reset,
                "channel": "manual-recovery",
            },
            request_id=(run_reference or None) and run_reference[:80],
        ))
    return ResetResult(user_id=str(user.id), sessions_revoked=revoked.rowcount, mfa_reset=mfa_reset)


@dataclass(frozen=True)
class CreateResult:
    user_id: str


async def create_first_admin(db: AsyncSession, email: str, name: str, password: str, confirmation: str, run_reference: str | None = None) -> CreateResult:
    """Create the first admin, refusing if any admin (or that email) exists."""
    if confirmation != CREATE_CONFIRMATION_PHRASE:
        raise RecoveryError(f"Confirmation must be exactly '{CREATE_CONFIRMATION_PHRASE}'")
    identifier = email.strip().lower()
    display_name = " ".join(name.split())
    if not identifier or "@" not in identifier:
        raise RecoveryError("ADMIN_RECOVERY_EMAIL must be the admin's email address")
    if not display_name:
        raise RecoveryError("Admin display name cannot be blank")
    if not strong_password(password):
        raise RecoveryError("ADMIN_RECOVERY_PASSWORD must be 16+ characters with uppercase, lowercase, a digit, and a symbol")

    async with db.begin():
        await db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _BOOTSTRAP_LOCK_ID})
        admins = (await db.execute(select(func.count()).select_from(User).where(User.role == Role.ADMIN))).scalar_one()
        if admins:
            raise RecoveryError(f"{admins} administrator account(s) already exist; use check/reset instead")
        taken = (await db.execute(select(User.id).where(func.lower(User.email) == identifier))).scalar_one_or_none()
        if taken is not None:
            raise RecoveryError("A non-admin account already uses that email; refusing")
        user = User(role=Role.ADMIN, email=identifier, display_name=display_name,
                    password_hash=hash_password(password), must_change_password=True)
        db.add(user)
        await db.flush()
        db.add(AuditLog(
            action=CREATE_ACTION, target_type="user", target_id=str(user.id),
            after_data={"role": "ADMIN", "must_change_password": True, "channel": "manual-recovery"},
            request_id=(run_reference or None) and run_reference[:80],
        ))
    return CreateResult(user_id=str(user.id))


def _env(name: str, required: bool = True) -> str | None:
    value = os.environ.get(name)
    if required and not value:
        raise RecoveryError(f"{name} is not set")
    return value or None


async def run(mode: str) -> int:
    url = _env("ADMIN_RECOVERY_DATABASE_URL")
    email = _env("ADMIN_RECOVERY_EMAIL")
    engine = create_async_engine(normalize_async_database_url(url), pool_size=1, max_overflow=0)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as db:
            if mode == "check":
                report = await check(db, email, _env("ADMIN_RECOVERY_PASSWORD", required=False))
                print(f"target_email={mask_email(email)}")
                for line in report.lines():
                    print(line)
                return 0
            if mode == "create":
                created = await create_first_admin(
                    db,
                    email,
                    os.environ.get("ADMIN_RECOVERY_NAME") or "Administrator",
                    _env("ADMIN_RECOVERY_PASSWORD"),
                    os.environ.get("ADMIN_RECOVERY_CONFIRM", ""),
                    os.environ.get("GITHUB_RUN_ID"),
                )
                print(f"first_admin_created user_id={created.user_id} target_email={mask_email(email)} must_change_password=true")
                return 0
            result = await reset(
                db,
                email,
                _env("ADMIN_RECOVERY_PASSWORD"),
                os.environ.get("ADMIN_RECOVERY_CONFIRM", ""),
                os.environ.get("ADMIN_RECOVERY_RESET_MFA", "false").strip().lower() == "true",
                os.environ.get("GITHUB_RUN_ID"),
            )
            print(f"admin_recovered user_id={result.user_id} target_email={mask_email(email)} "
                  f"sessions_revoked={result.sessions_revoked} mfa_reset={str(result.mfa_reset).lower()} "
                  "must_change_password=true")
            return 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["check", "create", "reset"])
    args = parser.parse_args(argv)
    try:
        return asyncio.run(run(args.mode))
    except RecoveryError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
