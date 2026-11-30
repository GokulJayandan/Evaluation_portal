"""Admin recovery: validation (always) and PostgreSQL behaviour (RUN_DB_INTEGRATION=1)."""
import os
from uuid import uuid4

import httpx
import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import select

from app import recover_admin
from app.recover_admin import CONFIRMATION_PHRASE, RecoveryError, mask_email, strong_password

NEW_PASSWORD = "Recovered-Admin-Password-2026!"
OLD_PASSWORD = "Original-Admin-Password-2026!"


def test_strong_password_policy():
    assert strong_password(NEW_PASSWORD)
    for weak in ["short-Aa1!", "alllowercase-password-1!", "ALLUPPERCASE-PASSWORD-1!", "No-Digits-In-This-Password!", "NoSymbolsInThisPassword2026"]:
        assert not strong_password(weak)


def test_mask_email_hides_address():
    masked = mask_email("admin.person@example.org")
    assert "admin.person" not in masked and "example" not in masked


class _NoDb:
    def begin(self):  # pragma: no cover - must never be reached
        raise AssertionError("validation must fail before touching the database")


@pytest.mark.asyncio
@pytest.mark.parametrize(("email", "password", "confirmation", "message"), [
    ("admin@example.com", NEW_PASSWORD, "yes", "Confirmation"),
    ("admin@example.com", NEW_PASSWORD, "", "Confirmation"),
    ("Admin Name", NEW_PASSWORD, CONFIRMATION_PHRASE, "email address"),
    ("admin@example.com", "weak", CONFIRMATION_PHRASE, r"16\+ characters"),
])
async def test_reset_validates_before_database(email, password, confirmation, message):
    with pytest.raises(RecoveryError, match=message):
        await recover_admin.reset(_NoDb(), email, password, confirmation, reset_mfa=False)


def test_cli_refuses_without_required_environment(monkeypatch, capsys):
    for name in ["ADMIN_RECOVERY_DATABASE_URL", "ADMIN_RECOVERY_EMAIL", "ADMIN_RECOVERY_PASSWORD"]:
        monkeypatch.delenv(name, raising=False)
    assert recover_admin.main(["reset"]) == 2
    assert "ADMIN_RECOVERY_DATABASE_URL is not set" in capsys.readouterr().err


def test_startup_never_runs_recovery():
    source = open(os.path.join(os.path.dirname(recover_admin.__file__), "main.py")).read()
    assert "recover_admin" not in source


if os.getenv("RUN_DB_INTEGRATION") == "1":
    from app import main as main_module
    from app.db import SessionLocal, engine
    from app.main import app
    from app.models import AdminMFA, AuditLog, Role, Session as LoginSession, User
    from app.security import hash_password, verify_password

    db_only = pytest.mark.asyncio
else:
    db_only = pytest.mark.skip(reason="Set RUN_DB_INTEGRATION=1 with an isolated PostgreSQL database")


@pytest_asyncio.fixture
async def admin_with_mfa():
    if os.getenv("RUN_DB_INTEGRATION") != "1":
        pytest.skip("database not enabled")
    suffix = uuid4().hex[:10]
    email = f"Recover-{suffix}@Example.com"
    async with SessionLocal() as db:
        admin = User(role=Role.ADMIN, email=email.lower(), display_name=f"Recover Admin {suffix}", password_hash=hash_password(OLD_PASSWORD))
        other = User(role=Role.ADMIN, email=f"other-{suffix}@example.com", display_name=f"Other Admin {suffix}", password_hash=hash_password(OLD_PASSWORD))
        db.add_all([admin, other])
        await db.flush()
        secret = pyotp.random_base32()
        db.add(AdminMFA(user_id=admin.id, secret_ciphertext=main_module.encrypt_mfa_secret(secret), enabled_at=main_module.datetime.now(main_module.UTC)))
        idle, absolute = main_module.session_expiries()
        db.add(LoginSession(user_id=admin.id, secret_hash=os.urandom(32), csrf_hash=os.urandom(32), idle_expires_at=idle, absolute_expires_at=absolute))
        await db.commit()
        ids = (admin.id, other.id)
    yield email, ids, secret
    await engine.dispose()


@db_only
async def test_check_is_read_only_and_reports_state(admin_with_mfa):
    email, (admin_id, _), _ = admin_with_mfa
    async with SessionLocal() as db:
        before = (await db.get(User, admin_id)).password_hash
        report = await recover_admin.check(db, email, "Wrong-Password-For-Check-1!")
        assert report.email_matches_admin is True
        assert report.password_verifies is False
        assert report.mfa_enabled is True
        assert report.active_sessions == 1
        assert report.schema_revision is not None
        assert all("password_hash" not in line and "$argon2" not in line for line in report.lines())
        report = await recover_admin.check(db, email, OLD_PASSWORD)
        assert report.password_verifies is True
    async with SessionLocal() as db:
        assert (await db.get(User, admin_id)).password_hash == before


@db_only
async def test_reset_targets_exactly_one_admin_and_is_audited(admin_with_mfa):
    email, (admin_id, other_id), _ = admin_with_mfa
    async with SessionLocal() as db:
        result = await recover_admin.reset(db, email, NEW_PASSWORD, CONFIRMATION_PHRASE, reset_mfa=False, run_reference="run-123")
    assert result.user_id == str(admin_id) and result.sessions_revoked == 1 and result.mfa_reset is False
    async with SessionLocal() as db:
        admin = await db.get(User, admin_id)
        other = await db.get(User, other_id)
        assert verify_password(admin.password_hash, NEW_PASSWORD)
        assert admin.must_change_password is True
        assert verify_password(other.password_hash, OLD_PASSWORD) and other.must_change_password is False
        assert (await db.get(AdminMFA, admin_id)).enabled_at is not None
        active = (await db.execute(select(LoginSession).where(LoginSession.user_id == admin_id, LoginSession.revoked_at.is_(None)))).scalars().all()
        assert active == []
        log = (await db.execute(select(AuditLog).where(AuditLog.action == recover_admin.RECOVERY_ACTION, AuditLog.target_id == str(admin_id)))).scalar_one()
        assert log.request_id == "run-123"
        assert NEW_PASSWORD not in str(log.after_data) and email.lower() not in str(log.after_data)


@db_only
async def test_reset_with_mfa_allows_fresh_enrollment_then_login(admin_with_mfa):
    email, (admin_id, _), _ = admin_with_mfa
    async with SessionLocal() as db:
        result = await recover_admin.reset(db, email, NEW_PASSWORD, CONFIRMATION_PHRASE, reset_mfa=True)
    assert result.mfa_reset is True
    previous = main_module.cfg.require_admin_mfa
    main_module.cfg.require_admin_mfa = True
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            old = await client.post("/api/v1/auth/login", json={"identifier": email, "password": OLD_PASSWORD})
            assert old.status_code == 401
            setup = await client.post("/api/v1/auth/login", json={"identifier": email, "password": NEW_PASSWORD})
            assert setup.status_code == 200 and setup.json()["mfa_setup_required"] is True
            done = await client.post("/api/v1/auth/login", json={"identifier": email, "password": NEW_PASSWORD, "otp": pyotp.TOTP(setup.json()["mfa_secret"]).now()})
            assert done.status_code == 200, done.text
            assert done.json()["user"]["must_change_password"] is True
    finally:
        main_module.cfg.require_admin_mfa = previous


@db_only
async def test_wrong_otp_for_enrolled_admin_is_not_reported_as_bad_password(admin_with_mfa):
    email, _, _ = admin_with_mfa
    previous = main_module.cfg.require_admin_mfa
    main_module.cfg.require_admin_mfa = True
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/auth/login", json={"identifier": email, "password": OLD_PASSWORD, "otp": "000000"})
            assert response.status_code == 401
            assert response.json()["detail"] == "Invalid authenticator code"
    finally:
        main_module.cfg.require_admin_mfa = previous


@db_only
async def test_reset_refuses_non_admin_inactive_and_unknown(admin_with_mfa):
    suffix = uuid4().hex[:10]
    async with SessionLocal() as db:
        db.add(User(role=Role.EVALUATOR, email=f"eval-{suffix}@example.com", display_name=f"Eval {suffix}", password_hash=hash_password(OLD_PASSWORD)))
        db.add(User(role=Role.ADMIN, email=f"inactive-{suffix}@example.com", display_name=f"Inactive {suffix}", password_hash=hash_password(OLD_PASSWORD), is_active=False))
        await db.commit()
    for email, message in [
        (f"eval-{suffix}@example.com", "not an administrator"),
        (f"inactive-{suffix}@example.com", "inactive"),
        (f"missing-{suffix}@example.com", "found 0"),
    ]:
        async with SessionLocal() as db:
            with pytest.raises(RecoveryError, match=message):
                await recover_admin.reset(db, email, NEW_PASSWORD, CONFIRMATION_PHRASE, reset_mfa=True)
        async with SessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            assert user is None or verify_password(user.password_hash, OLD_PASSWORD)


@pytest.mark.asyncio
@pytest.mark.parametrize(("email", "name", "password", "confirmation", "message"), [
    ("admin@example.com", "Admin", NEW_PASSWORD, CONFIRMATION_PHRASE, "CREATE FIRST ADMIN"),
    ("admin@example.com", "Admin", NEW_PASSWORD, "", "CREATE FIRST ADMIN"),
    ("not-an-email", "Admin", NEW_PASSWORD, recover_admin.CREATE_CONFIRMATION_PHRASE, "email address"),
    ("admin@example.com", "   ", NEW_PASSWORD, recover_admin.CREATE_CONFIRMATION_PHRASE, "display name"),
    ("admin@example.com", "Admin", "weak", recover_admin.CREATE_CONFIRMATION_PHRASE, r"16\+ characters"),
])
async def test_create_validates_before_database(email, name, password, confirmation, message):
    with pytest.raises(RecoveryError, match=message):
        await recover_admin.create_first_admin(_NoDb(), email, name, password, confirmation)


@db_only
async def test_create_refuses_when_any_admin_exists(admin_with_mfa):
    async with SessionLocal() as db:
        with pytest.raises(RecoveryError, match="already exist"):
            await recover_admin.create_first_admin(db, f"new-{uuid4().hex[:8]}@example.com", "New Admin", NEW_PASSWORD, recover_admin.CREATE_CONFIRMATION_PHRASE)


@db_only
async def test_create_first_admin_on_empty_database_then_login():
    """Use a throwaway database so 'no admin exists' is actually true."""
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from app.config import get_settings, normalize_async_database_url
    from app.models import Base

    base_url = make_url(normalize_async_database_url(get_settings().database_url))
    scratch = f"recover_{uuid4().hex[:10]}"
    admin_engine = create_async_engine(base_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        await conn.exec_driver_sql(f'CREATE DATABASE "{scratch}"')
    scratch_engine = create_async_engine(base_url.set(database=scratch))
    try:
        async with scratch_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(scratch_engine, class_=AsyncSession, expire_on_commit=False)
        async with factory() as db:
            created = await recover_admin.create_first_admin(db, "First.Admin@Example.com", "  First   Admin ", NEW_PASSWORD, recover_admin.CREATE_CONFIRMATION_PHRASE, "run-9")
        async with factory() as db:
            user = await db.get(User, __import__("uuid").UUID(created.user_id))
            assert user.role == Role.ADMIN and user.email == "first.admin@example.com" and user.display_name == "First Admin"
            assert user.must_change_password is True and verify_password(user.password_hash, NEW_PASSWORD)
            log = (await db.execute(select(AuditLog).where(AuditLog.action == recover_admin.CREATE_ACTION))).scalar_one()
            assert log.target_id == created.user_id and log.request_id == "run-9"
            assert NEW_PASSWORD not in str(log.after_data)
            report = await recover_admin.check(db, "first.admin@example.com", NEW_PASSWORD)
            assert report.admin_count == 1 and report.email_matches_admin and report.password_verifies
        async with factory() as db:
            with pytest.raises(RecoveryError, match="already exist"):
                await recover_admin.create_first_admin(db, "second@example.com", "Second", NEW_PASSWORD, recover_admin.CREATE_CONFIRMATION_PHRASE)
    finally:
        await scratch_engine.dispose()
        async with admin_engine.connect() as conn:
            await conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)')
        await admin_engine.dispose()
