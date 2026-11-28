"""Seed isolated PostgreSQL test data for security and performance exercises.

This command only runs when APP_ENVIRONMENT=test, the database name contains ``test``,
and PERF_SEED_CONFIRM is explicitly set. It creates synthetic example.invalid identities.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import re
import secrets
import string
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.engine import make_url


COHORTS = {"role": 3, "load25": 25, "load50": 50, "load100": 100, "load200": 200}
TEST_CONFIRMATION = "I_CONFIRM_THIS_IS_AN_ISOLATED_TEST_DATABASE"


def password() -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-"
    return "Aa1!" + "".join(secrets.choice(alphabet) for _ in range(36))


def secure_manifest(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    if os.name == "nt":
        principal = f"{os.environ.get('USERDOMAIN', '.') }\\{os.environ.get('USERNAME', getpass.getuser())}"
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:(F)"],
            check=True,
            capture_output=True,
            text=True,
        )


def validate_environment(database_url: str, environment: str, confirmation: str) -> str:
    if environment != "test":
        raise SystemExit("Refusing to seed: set APP_ENVIRONMENT=test in a dedicated test process.")
    if confirmation != TEST_CONFIRMATION:
        raise SystemExit("Refusing to seed: set PERF_SEED_CONFIRM to the documented isolated-test confirmation.")
    database_name = make_url(database_url).database or ""
    if not re.search(r"(^|[_-])test([_-]|$)", database_name, flags=re.IGNORECASE):
        raise SystemExit("Refusing to seed: database name must contain a separate '_test' or '-test' segment.")
    return database_name


def load_manifest(path: Path, namespace: str) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit("Credential manifest is unreadable; keep it private or move it aside before reseeding.") from exc
        if data.get("namespace") != namespace or not isinstance(data.get("accounts"), dict):
            raise SystemExit("Credential manifest namespace does not match PERF_SEED_NAMESPACE.")
        return data
    return {"namespace": namespace, "created_at": datetime.now(UTC).isoformat(), "accounts": {}}


def ensure_credentials(manifest: dict, key: str, identifier: str, display_name: str, role: str) -> dict:
    account = manifest["accounts"].get(key)
    if account and account.get("identifier") == identifier and account.get("password"):
        return account
    account = {"identifier": identifier, "display_name": display_name, "role": role, "password": password()}
    manifest["accounts"][key] = account
    return account


async def seed(namespace: str, manifest_path: Path, reset: bool) -> dict:
    from .config import get_settings
    from .db import SessionLocal, engine
    from .models import (
        AuditLog,
        CriteriaVersion,
        Criterion,
        Evaluation,
        EvaluationRevision,
        EvaluationScore,
        Event,
        EventMembership,
        EventState,
        EvaluationState,
        EvaluatorProfile,
        RecordState,
        Role,
        Team,
        User,
    )
    from .security import hash_password

    cfg = get_settings()
    database_name = validate_environment(cfg.database_url, cfg.environment, os.getenv("PERF_SEED_CONFIRM", ""))
    if reset:
        if os.getenv("PERF_SEED_RESET_CONFIRM", "") != f"RESET_{database_name}":
            raise SystemExit(f"Refusing reset: set PERF_SEED_RESET_CONFIRM=RESET_{database_name} after verifying this dedicated test database.")
        async with engine.begin() as connection:
            await connection.execute(text(
                "TRUNCATE TABLE idempotency_records, login_rate_buckets, evaluation_scores, "
                "evaluation_revisions, evaluations, audit_logs, sessions, admin_mfa_credentials, "
                "event_memberships, team_members, teams, criteria, criteria_versions, events, "
                "evaluator_profiles, users RESTART IDENTITY CASCADE"
            ))

    if not re.fullmatch(r"[a-z0-9_-]{1,16}", namespace):
        raise SystemExit("PERF_SEED_NAMESPACE must contain 1-16 lowercase letters, digits, '_' or '-'.")
    manifest = load_manifest(manifest_path, namespace)
    admin_identifier = f"perf-admin-{namespace}@example.invalid"
    admin_name = f"PERF {namespace} Administrator"
    admin_account = ensure_credentials(manifest, "admin", admin_identifier, admin_name, "ADMIN")
    evaluator_specs = []
    for cohort, size in COHORTS.items():
        for index in range(1, size + 1):
            key = f"{cohort}-{index:03d}"
            identifier = f"perf-{namespace}-{cohort}-{index:03d}@example.invalid"
            name = f"PERF {namespace} {cohort} {index:03d}"
            evaluator_specs.append((key, identifier, name, ensure_credentials(manifest, key, identifier, name, "EVALUATOR")))

    async with SessionLocal() as db:
        existing = (await db.execute(select(User).where(User.email.in_([admin_identifier, *(x[1] for x in evaluator_specs)])))).scalars().all()
        users_by_email = {user.email: user for user in existing}
        admin = users_by_email.get(admin_identifier)
        if admin is None:
            admin = User(role=Role.ADMIN, email=admin_identifier, display_name=admin_name, password_hash=hash_password(admin_account["password"]))
            db.add(admin)
            await db.flush()
        elif admin.role != Role.ADMIN:
            raise SystemExit("Seed account collision: synthetic administrator identifier has a different role.")
        else:
            admin.password_hash = hash_password(admin_account["password"])

        evaluators: dict[str, User] = {}
        for key, identifier, name, account in evaluator_specs:
            evaluator = users_by_email.get(identifier)
            if evaluator is None:
                evaluator = User(role=Role.EVALUATOR, email=identifier, display_name=name, password_hash=hash_password(account["password"]))
                db.add(evaluator)
                await db.flush()
                users_by_email[identifier] = evaluator
                profile = EvaluatorProfile(user_id=evaluator.id, evaluator_code=f"PERF-{namespace.upper()}-{key.upper()}", created_by=admin.id)
                db.add(profile)
            elif evaluator.role != Role.EVALUATOR:
                raise SystemExit(f"Seed account collision: {key} identifier has a different role.")
            else:
                evaluator.password_hash = hash_password(account["password"])
                profile = await db.get(EvaluatorProfile, evaluator.id)
                if profile is None:
                    db.add(EvaluatorProfile(user_id=evaluator.id, evaluator_code=f"PERF-{namespace.upper()}-{key.upper()}", created_by=admin.id))
            evaluators[key] = evaluator
        await db.flush()

        events = []
        rubric_lengths = [3, 4, 5]
        states = [EvaluationState.OPEN, EvaluationState.OPEN, EvaluationState.LOCKED]
        for event_index, rubric_length in enumerate(rubric_lengths, 1):
            name = f"PERF-{namespace}-EVENT-{event_index}"
            event = (await db.execute(select(Event).where(Event.name == name))).scalar_one_or_none()
            if event is None:
                event = Event(
                    name=name,
                    description=f"Synthetic performance/security event {event_index}",
                    lifecycle_state=EventState.ACTIVE,
                    evaluation_state=states[event_index - 1],
                    created_by=admin.id,
                )
                db.add(event)
                await db.flush()
            else:
                event.lifecycle_state = EventState.ACTIVE
                event.evaluation_state = states[event_index - 1]

            version = (await db.execute(select(CriteriaVersion).where(CriteriaVersion.event_id == event.id, CriteriaVersion.version == 1))).scalar_one_or_none()
            if version is None:
                version = CriteriaVersion(event_id=event.id, version=1, state="ACTIVE", created_by=admin.id, published_at=datetime.now(UTC))
                db.add(version)
                await db.flush()
                for criterion_index in range(rubric_length):
                    db.add(Criterion(
                        event_id=event.id,
                        criteria_version_id=version.id,
                        key=f"criterion-{criterion_index + 1}",
                        name=f"Criterion {criterion_index + 1}",
                        description="Synthetic rubric criterion",
                        max_score=Decimal(10 + criterion_index * 5),
                        decimal_places=2,
                        required=True,
                        enabled=True,
                        display_order=criterion_index,
                    ))
                event.active_criteria_version_id = version.id
            elif event.active_criteria_version_id != version.id:
                event.active_criteria_version_id = version.id
            await db.flush()
            events.append((event, version))

            team_count = 30 if event_index == 1 else 0
            if team_count:
                current_teams = (await db.execute(select(Team).where(Team.event_id == event.id))).scalars().all()
                known = {team.team_code for team in current_teams}
                for team_index in range(1, team_count + 1):
                    code = f"PERF-{team_index:03d}"
                    if code not in known:
                        db.add(Team(
                            event_id=event.id,
                            team_code=code,
                            name=f"Synthetic Performance Team {team_index:03d}",
                            project_title=f"Synthetic Project {team_index:03d}",
                            project_description="Generated exclusively for isolated testing.",
                        ))

        event_ids = [event.id for event, _ in events]
        for key, evaluator in evaluators.items():
            memberships = event_ids if key.startswith("role-") else [events[0][0].id]
            for event_id in memberships:
                member = await db.get(EventMembership, (event_id, evaluator.id))
                if member is None:
                    db.add(EventMembership(event_id=event_id, evaluator_id=evaluator.id, status="ACTIVE", granted_by=admin.id))
                else:
                    member.status = "ACTIVE"
                    member.revoked_at = None

        await db.flush()
        first_event, first_version = events[0]
        teams = (await db.execute(select(Team).where(Team.event_id == first_event.id).order_by(Team.team_code).limit(5))).scalars().all()
        criteria = (await db.execute(select(Criterion).where(Criterion.criteria_version_id == first_version.id).order_by(Criterion.display_order))).scalars().all()
        for evaluator_index in range(1, 4):
            evaluator = evaluators[f"role-{evaluator_index:03d}"]
            for team_index, team in enumerate(teams, 1):
                evaluation = (await db.execute(select(Evaluation).where(
                    Evaluation.event_id == first_event.id,
                    Evaluation.evaluator_id == evaluator.id,
                    Evaluation.team_id == team.id,
                ))).scalar_one_or_none()
                if evaluation is not None:
                    continue
                evaluation = Evaluation(
                    event_id=first_event.id,
                    evaluator_id=evaluator.id,
                    team_id=team.id,
                    criteria_version_id=first_version.id,
                    state=RecordState.SUBMITTED,
                    revision=1,
                    submitted_at=datetime.now(UTC),
                )
                db.add(evaluation)
                await db.flush()
                score_snapshot = []
                total = Decimal(0)
                for criterion_index, criterion in enumerate(criteria, 1):
                    score = criterion.max_score - Decimal(evaluator_index + team_index + criterion_index) / Decimal(10)
                    score = max(Decimal(0), score).quantize(Decimal("0.01"))
                    total += score
                    db.add(EvaluationScore(
                        evaluation_id=evaluation.id,
                        event_id=first_event.id,
                        criteria_version_id=first_version.id,
                        criterion_id=criterion.id,
                        score=score,
                        comment="Synthetic seed score",
                    ))
                    score_snapshot.append({"criterion_id": str(criterion.id), "score": str(score), "comment": "Synthetic seed score"})
                db.add(EvaluationRevision(
                    evaluation_id=evaluation.id,
                    revision=1,
                    actor_id=evaluator.id,
                    change_kind="SUBMIT",
                    criteria_version_id=first_version.id,
                    scores_snapshot=score_snapshot,
                    total_snapshot=total,
                ))
                db.add(AuditLog(
                    actor_id=evaluator.id,
                    actor_role=Role.EVALUATOR.value,
                    event_id=first_event.id,
                    action="EVALUATION_SUBMITTED",
                    target_type="evaluation",
                    target_id=str(evaluation.id),
                    after_data={"revision": 1, "state": "SUBMITTED", "total": str(total), "synthetic": True},
                ))
        await db.commit()

    secure_manifest(manifest_path, manifest)
    await engine.dispose()
    return {
        "status": "seeded",
        "environment": cfg.environment,
        "database_name": database_name,
        "namespace": namespace,
        "accounts": {"admin": 1, "evaluators": sum(COHORTS.values()), "cohorts": COHORTS},
        "events": 3,
        "teams": 30,
        "preseeded_evaluations": 15,
        "credentials_file": str(manifest_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", default=os.getenv("PERF_SEED_NAMESPACE", "local"))
    parser.add_argument("--credentials-file", default=os.getenv("PERF_CREDENTIALS_FILE", "../.tools/perf-accounts.json"))
    parser.add_argument("--reset-test-database", action="store_true", help="TRUNCATE app data in this dedicated *_test database before seeding")
    args = parser.parse_args()
    try:
        result = asyncio.run(seed(args.namespace, Path(args.credentials_file), args.reset_test_database))
    except SystemExit:
        raise
    except Exception as exc:
        print(f"Synthetic performance seed failed ({type(exc).__name__}); inspect test database logs without printing credentials.", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
