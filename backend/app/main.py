import hashlib
import json
import logging
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.exceptions import RequestValidationError
import structlog
from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import engine, get_db
from .dependencies import admin_user, authenticated, current_session, event_member, evaluator_user, require_csrf
from .models import (
    AdminMFA, AuditLog, CriteriaVersion, Criterion, Evaluation, EvaluationRevision,
    EvaluationScore, Event, EventMembership, EventState,
    EvaluationState as WindowState, EventState as LifecycleState, IdempotencyRecord,
    LoginRateBucket, RecordState, Role, Session as LoginSession, Team, TeamMember, User, EvaluatorProfile,
)
from .schemas import (
    CriteriaVersionIn, EvaluatorIn, EventIn, EventPatch, EvaluationIn, LoginIn,
    InvalidationIn, MembershipIn, PasswordChangeIn, TeamIn, TeamPatch,
)
from .security import (
    credential_expiry, decrypt_mfa_secret, encrypt_mfa_secret, hash_password,
    keyed_hash, new_csrf_token, new_session_secret, new_temporary_passphrase, new_totp_secret,
    session_expiries, verify_password, verify_totp,
)

cfg = get_settings()
logging.basicConfig(level=logging.INFO, format="%(message)s")
structlog.configure(processors=[structlog.processors.TimeStamper(fmt="iso"), structlog.processors.add_log_level, structlog.processors.JSONRenderer()])
logger = structlog.get_logger("hackathon.api")


@asynccontextmanager
async def lifespan(_app):
    yield
    await engine.dispose()


app = FastAPI(title="Hackathon Evaluation API", version="1.0.0", docs_url=None if cfg.environment == "production" else "/docs", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key", "If-Match", "X-Request-ID"],
)


@app.exception_handler(HTTPException)
async def api_http_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, media_type="application/problem+json", content={
        "type": "about:blank", "title": "Request failed", "status": exc.status_code,
        "code": f"http_{exc.status_code}", "detail": exc.detail,
        "request_id": request.headers.get("X-Request-ID"),
    }, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def api_validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, media_type="application/problem+json", content={
        "type": "about:blank", "title": "Validation failed", "status": 422,
        "code": "validation_error", "detail": "Request did not match the API schema",
        "errors": [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()],
        "request_id": request.headers.get("X-Request-ID"),
    })


@app.middleware("http")
async def security_headers(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    logger.info("request_complete", method=request.method, path=request.url.path, status_code=response.status_code, duration_ms=round((time.perf_counter()-started)*1000, 2), request_id=request.headers.get("X-Request-ID"))
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    response.headers["X-Request-ID"] = request.headers.get("X-Request-ID", str(uuid.uuid4()))[:80]
    if cfg.environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    return response


def audit(db: AsyncSession, actor: User | None, action: str, target: str, target_id: str | None, event_id=None, before=None, after=None, request_id=None):
    def safe(value):
        if isinstance(value, dict):
            return {str(k): safe(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [safe(v) for v in value]
        if isinstance(value, (datetime, uuid.UUID, Decimal)):
            return value.isoformat() if isinstance(value, datetime) else str(value)
        if hasattr(value, "value"):
            return value.value
        return value
    db.add(AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role.value if actor else None,
        event_id=event_id,
        action=action,
        target_type=target,
        target_id=target_id,
        before_data=safe(before),
        after_data=safe(after),
        request_id=request_id,
    ))


def password_policy(password: str) -> bool:
    return (
        len(password) >= 14
        and any(c.islower() for c in password)
        and any(c.isupper() for c in password)
        and any(c.isdigit() for c in password)
        and any(not c.isalnum() for c in password)
    )


async def login_throttle(db: AsyncSession, identifier: str, remote: str) -> bool:
    key = keyed_hash(f"login:{identifier.casefold()}:{remote}")
    now = datetime.now(UTC)
    stmt = insert(LoginRateBucket).values(key_hash=key, window_started_at=now, attempts=1, blocked_until=None)
    stmt = stmt.on_conflict_do_update(
        index_elements=[LoginRateBucket.key_hash],
        set_={
            "attempts": case((LoginRateBucket.window_started_at < now - timedelta(minutes=15), 1), else_=LoginRateBucket.attempts + 1),
            "window_started_at": case((LoginRateBucket.window_started_at < now - timedelta(minutes=15), now), else_=LoginRateBucket.window_started_at),
            "blocked_until": case(
                (LoginRateBucket.window_started_at < now - timedelta(minutes=15), None),
                (LoginRateBucket.attempts >= cfg.login_rate_limit, now + timedelta(minutes=15)),
                else_=LoginRateBucket.blocked_until,
            ),
        },
    )
    await db.execute(stmt)
    await db.flush()
    row = await db.get(LoginRateBucket, key)
    return bool(row and row.blocked_until and row.blocked_until > now)


async def reset_login_throttle(db: AsyncSession, identifier: str, remote: str):
    await db.execute(delete(LoginRateBucket).where(LoginRateBucket.key_hash == keyed_hash(f"login:{identifier.casefold()}:{remote}")))


def set_session_cookie(response: Response, value: str):
    response.set_cookie(
        cfg.session_cookie, value, httponly=True, secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite, domain=cfg.cookie_domain,
        path="/", max_age=cfg.session_absolute_hours * 3600,
    )


@app.get("/health/live", tags=["health"])
async def live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
async def ready(db: AsyncSession = Depends(get_db)):
    await db.execute(select(1))
    return {"status": "ready"}


@app.post("/api/v1/auth/login")
async def login(payload: LoginIn, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    remote = request.client.host if request.client else "unknown"
    if await login_throttle(db, payload.identifier, remote):
        await db.commit()
        raise HTTPException(429, "Too many login attempts")
    identifier = payload.identifier.strip()
    user = (await db.execute(select(User).where(func.lower(User.email) == identifier.casefold()))).scalar_one_or_none()
    if user is None:
        user = (await db.execute(select(User).join(EvaluatorProfile, EvaluatorProfile.user_id == User.id).where(EvaluatorProfile.evaluator_code == identifier))).scalar_one_or_none()
    if user is None:
        name_matches = (await db.execute(select(User).where(func.lower(User.display_name) == identifier.casefold()).limit(2))).scalars().all()
        user = name_matches[0] if len(name_matches) == 1 else None
    valid = user is not None and user.is_active and verify_password(user.password_hash, payload.password)
    if not valid:
        audit(db, None, "LOGIN_FAILED", "user", None, request_id=request.headers.get("X-Request-ID"))
        await db.commit()
        raise HTTPException(401, "Invalid credentials")
    if user.credential_expires_at and user.credential_expires_at <= datetime.now(UTC):
        user.must_change_password = True
    mfa = await db.get(AdminMFA, user.id) if user.role == Role.ADMIN else None
    if user.role == Role.ADMIN and cfg.require_admin_mfa and (not mfa or not mfa.enabled_at):
        await db.rollback()
        raise HTTPException(403, "Administrator MFA must be enrolled before login")
    if mfa and mfa.enabled_at:
        if not payload.otp:
            await db.rollback()
            raise HTTPException(401, "Authenticator code required")
        step = verify_totp(decrypt_mfa_secret(mfa.secret_ciphertext), payload.otp, mfa.last_used_step)
        if step is None:
            audit(db, user, "MFA_FAILED", "user", str(user.id), request_id=request.headers.get("X-Request-ID"))
            await db.commit()
            raise HTTPException(401, "Invalid credentials")
        mfa.last_used_step = step
    await reset_login_throttle(db, payload.identifier, remote)
    token, csrf = new_session_secret(), new_csrf_token()
    idle, absolute = session_expiries()
    db.add(LoginSession(user_id=user.id, secret_hash=keyed_hash(token), csrf_hash=keyed_hash(csrf), idle_expires_at=idle, absolute_expires_at=absolute))
    audit(db, user, "LOGIN_SUCCEEDED", "user", str(user.id), request_id=request.headers.get("X-Request-ID"))
    await db.commit()
    set_session_cookie(response, token)
    return {"user": {"id": str(user.id), "role": user.role.value, "display_name": user.display_name, "must_change_password": user.must_change_password}, "csrf_token": csrf}


@app.post("/api/v1/auth/logout", status_code=204)
async def logout(response: Response, ctx=Depends(current_session), db: AsyncSession = Depends(get_db)):
    user, session = ctx
    session.revoked_at = datetime.now(UTC)
    audit(db, user, "LOGOUT", "session", str(session.id))
    await db.commit()
    response.delete_cookie(cfg.session_cookie, path="/", domain=cfg.cookie_domain)


@app.get("/api/v1/auth/me")
async def me(ctx=Depends(current_session), db: AsyncSession = Depends(get_db)):
    user, _ = ctx
    profile = await db.get(EvaluatorProfile, user.id) if user.role == Role.EVALUATOR else None
    return {"id": str(user.id), "role": user.role.value, "display_name": user.display_name, "evaluator_code": profile.evaluator_code if profile else None, "must_change_password": user.must_change_password}


@app.get("/api/v1/auth/csrf")
async def get_csrf(ctx=Depends(current_session), db: AsyncSession = Depends(get_db)):
    _, session = ctx
    token = new_csrf_token()
    session.csrf_hash = keyed_hash(token)
    await db.commit()
    return {"csrf_token": token}


@app.post("/api/v1/auth/change-password")
async def change_password(payload: PasswordChangeIn, response: Response, ctx=Depends(current_session), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    user, current = ctx
    if not verify_password(user.password_hash, payload.current_password) or not password_policy(payload.new_password):
        raise HTTPException(422, "Password does not meet policy or current password is invalid")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.credential_expires_at = None
    await db.execute(update(LoginSession).where(LoginSession.user_id == user.id, LoginSession.id != current.id, LoginSession.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC)))
    raw = new_session_secret()
    current.secret_hash = keyed_hash(raw)
    audit(db, user, "PASSWORD_CHANGED", "user", str(user.id))
    await db.commit()
    set_session_cookie(response, raw)
    return {"ok": True}


@app.post("/api/v1/admin/auth/mfa/setup")
async def mfa_setup(user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    secret = new_totp_secret()
    row = await db.get(AdminMFA, user.id)
    if row is None:
        row = AdminMFA(user_id=user.id, secret_ciphertext=encrypt_mfa_secret(secret))
        db.add(row)
    else:
        row.secret_ciphertext = encrypt_mfa_secret(secret)
        row.enabled_at = None
    await db.commit()
    return {"secret": secret, "otpauth_uri": f"otpauth://totp/Hackathon:{user.email}?secret={secret}&issuer=Hackathon"}


@app.get("/api/v1/admin/auth/mfa/status")
async def mfa_status(user: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    row = await db.get(AdminMFA, user.id)
    return {"enabled": bool(row and row.enabled_at)}


@app.post("/api/v1/admin/auth/mfa/confirm")
async def mfa_confirm(code: str, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    row = await db.get(AdminMFA, user.id)
    if row is None or not (step := verify_totp(decrypt_mfa_secret(row.secret_ciphertext), code, row.last_used_step)):
        raise HTTPException(422, "Invalid authenticator code")
    row.enabled_at = datetime.now(UTC)
    row.last_used_step = step
    audit(db, user, "MFA_ENABLED", "user", str(user.id))
    await db.commit()
    return {"enabled": True}


@app.get("/api/v1/events")
async def list_events(user: User = Depends(authenticated), db: AsyncSession = Depends(get_db)):
    query = select(Event).order_by(Event.created_at.desc())
    if user.role == Role.EVALUATOR:
        query = query.join(EventMembership, EventMembership.event_id == Event.id).where(EventMembership.evaluator_id == user.id, EventMembership.status == "ACTIVE")
    rows = (await db.execute(query.limit(200))).scalars().unique().all()
    return [{"id": str(x.id), "name": x.name, "description": x.description, "lifecycle_state": x.lifecycle_state.value, "evaluation_state": x.evaluation_state.value, "criteria_configured": x.active_criteria_version_id is not None, "starts_at": x.starts_at, "ends_at": x.ends_at} for x in rows]


@app.get("/api/v1/admin/dashboard")
async def admin_dashboard(_: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    event_count = (await db.execute(select(func.count()).select_from(Event))).scalar_one()
    active_events = (await db.execute(select(func.count()).select_from(Event).where(Event.lifecycle_state == EventState.ACTIVE))).scalar_one()
    team_count = (await db.execute(select(func.count()).select_from(Team).where(Team.status == "ACTIVE"))).scalar_one()
    evaluator_count = (await db.execute(select(func.count()).select_from(User).where(User.role == Role.EVALUATOR, User.is_active.is_(True)))).scalar_one()
    submitted = (await db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.state == RecordState.SUBMITTED))).scalar_one()
    active_pairs = (await db.execute(select(func.count()).select_from(EventMembership).join(Team, Team.event_id == EventMembership.event_id).where(EventMembership.status == "ACTIVE", Team.status == "ACTIVE"))).scalar_one()
    pending = max(active_pairs - submitted, 0)
    activity = (await db.execute(select(AuditLog).where(AuditLog.action.in_(["EVALUATION_SUBMITTED", "EVALUATION_SAVED"])).order_by(AuditLog.occurred_at.desc()).limit(10))).scalars().all()
    return {"total_events": event_count, "active_events": active_events, "total_teams": team_count, "total_evaluators": evaluator_count, "submitted_evaluations": submitted, "pending_evaluations": pending, "completion_percent": round(submitted / active_pairs * 100, 1) if active_pairs else 0, "recent_activity": [{"action": a.action, "event_id": str(a.event_id) if a.event_id else None, "at": a.occurred_at.isoformat()} for a in activity]}


@app.post("/api/v1/admin/events", status_code=201)
async def create_event(payload: EventIn, request: Request, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = Event(**payload.model_dump(), created_by=user.id)
    db.add(event)
    await db.flush()
    audit(db, user, "EVENT_CREATED", "event", str(event.id), event.id, after={"name": event.name}, request_id=request.headers.get("X-Request-ID"))
    await db.commit()
    return {"id": str(event.id), "name": event.name, "lifecycle_state": event.lifecycle_state.value, "evaluation_state": event.evaluation_state.value}


@app.patch("/api/v1/admin/events/{event_id}")
async def patch_event(event_id: uuid.UUID, payload: EventPatch, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await db.get(Event, event_id, with_for_update=True)
    if not event:
        raise HTTPException(404, "Event not found")
    before = {"name": event.name, "lifecycle_state": event.lifecycle_state.value}
    changes = payload.model_dump(exclude_unset=True)
    if event.lifecycle_state == LifecycleState.ARCHIVED and changes:
        raise HTTPException(409, "Archived events are read-only")
    if "lifecycle_state" in changes:
        changes["lifecycle_state"] = EventState(changes["lifecycle_state"])
    for key, value in changes.items():
        setattr(event, key, value)
    audit(db, user, "EVENT_UPDATED", "event", str(event_id), event_id, before=before, after=changes)
    await db.commit()
    return {"id": str(event.id), "name": event.name, "lifecycle_state": event.lifecycle_state.value}


async def lock_event(db: AsyncSession, event_id: uuid.UUID) -> Event:
    event = (await db.execute(select(Event).where(Event.id == event_id).with_for_update())).scalar_one_or_none()
    if not event:
        raise HTTPException(404, "Event not found")
    return event


@app.post("/api/v1/admin/events/{event_id}/open-evaluations")
async def open_evaluations(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    if event.lifecycle_state != EventState.ACTIVE or event.active_criteria_version_id is None:
        raise HTTPException(409, "Activate the event and publish criteria before opening evaluations")
    event.evaluation_state = WindowState.OPEN
    audit(db, user, "EVALUATIONS_OPENED", "event", str(event.id), event.id)
    await db.commit()
    return {"evaluation_state": event.evaluation_state.value}


@app.post("/api/v1/admin/events/{event_id}/close-evaluations")
async def close_evaluations(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    event.evaluation_state = WindowState.CLOSED
    audit(db, user, "EVALUATIONS_CLOSED", "event", str(event.id), event.id)
    await db.commit()
    return {"evaluation_state": event.evaluation_state.value}


@app.post("/api/v1/admin/events/{event_id}/lock")
async def lock_evaluations(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    event.evaluation_state = WindowState.LOCKED
    audit(db, user, "EVENT_LOCKED", "event", str(event.id), event.id)
    await db.commit()
    return {"evaluation_state": event.evaluation_state.value}


@app.post("/api/v1/admin/events/{event_id}/unlock")
async def unlock_evaluations(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    if event.lifecycle_state == EventState.ARCHIVED:
        raise HTTPException(409, "Archived event cannot be unlocked")
    event.evaluation_state = WindowState.OPEN
    audit(db, user, "EVENT_UNLOCKED", "event", str(event.id), event.id)
    await db.commit()
    return {"evaluation_state": event.evaluation_state.value}


@app.post("/api/v1/admin/events/{event_id}/activate")
async def activate_event(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    event.lifecycle_state = EventState.ACTIVE
    audit(db, user, "EVENT_ACTIVATED", "event", str(event.id), event.id)
    await db.commit()
    return {"lifecycle_state": event.lifecycle_state.value}


@app.post("/api/v1/admin/events/{event_id}/archive")
async def archive_event(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    event.lifecycle_state = EventState.ARCHIVED
    event.evaluation_state = WindowState.LOCKED
    audit(db, user, "EVENT_ARCHIVED", "event", str(event.id), event.id)
    await db.commit()
    return {"lifecycle_state": event.lifecycle_state.value}


@app.get("/api/v1/events/{event_id}/teams")
async def list_teams(event_id: uuid.UUID, q: str | None = None, limit: int = 50, offset: int = 0, user: User = Depends(authenticated), db: AsyncSession = Depends(get_db)):
    if not 1 <= limit <= 200 or offset < 0:
        raise HTTPException(422, "Invalid pagination")
    await event_member(event_id, user, db)
    query = select(Team).where(Team.event_id == event_id, Team.status == "ACTIVE")
    if q:
        term = f"%{q[:100]}%"
        query = query.where(or_(Team.team_code.ilike(term), Team.name.ilike(term), Team.project_title.ilike(term)))
    teams = (await db.execute(query.order_by(Team.team_code).offset(offset).limit(limit))).scalars().all()
    return [{"id": str(t.id), "team_code": t.team_code, "name": t.name, "project_title": t.project_title, "project_description": t.project_description} for t in teams]


@app.get("/api/v1/events/{event_id}/teams/{team_id}")
async def get_team(event_id: uuid.UUID, team_id: uuid.UUID, user: User = Depends(authenticated), db: AsyncSession = Depends(get_db)):
    await event_member(event_id, user, db)
    team = await db.get(Team, team_id)
    if not team or team.event_id != event_id:
        raise HTTPException(404, "Team not found")
    members = (await db.execute(select(TeamMember).where(TeamMember.team_id == team_id).order_by(TeamMember.sort_order))).scalars().all()
    own = None
    if user.role == Role.EVALUATOR:
        own = (await db.execute(select(Evaluation).where(Evaluation.event_id == event_id, Evaluation.team_id == team_id, Evaluation.evaluator_id == user.id))).scalar_one_or_none()
    return {"id": str(team.id), "team_code": team.team_code, "name": team.name, "project_title": team.project_title, "project_description": team.project_description, "members": [m.name for m in members], "my_evaluation_state": own.state.value if own else None}


@app.post("/api/v1/admin/events/{event_id}/teams", status_code=201)
async def create_team(event_id: uuid.UUID, payload: TeamIn, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    if not await db.get(Event, event_id):
        raise HTTPException(404, "Event not found")
    team = Team(event_id=event_id, team_code=payload.team_code, name=payload.name, project_title=payload.project_title, project_description=payload.project_description)
    db.add(team)
    await db.flush()
    for idx, name in enumerate(payload.members):
        db.add(TeamMember(team_id=team.id, name=name[:160], sort_order=idx))
    audit(db, user, "TEAM_CREATED", "team", str(team.id), event_id, after={"team_code": team.team_code, "name": team.name})
    try:
        await db.commit()
    except Exception as exc:
        await db.rollback()
        if "UniqueViolation" in type(exc).__name__ or "unique" in str(exc).lower():
            raise HTTPException(409, "Team code already exists in this event") from exc
        raise
    return {"id": str(team.id), "team_code": team.team_code, "name": team.name}


@app.patch("/api/v1/admin/events/{event_id}/teams/{team_id}")
async def patch_team(event_id: uuid.UUID, team_id: uuid.UUID, payload: TeamPatch, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    team = await db.get(Team, team_id, with_for_update=True)
    if not team or team.event_id != event_id:
        raise HTTPException(404, "Team not found")
    values = payload.model_dump(exclude_unset=True)
    for field, value in values.items():
        setattr(team, field, value)
    audit(db, user, "TEAM_UPDATED", "team", str(team.id), event_id, after=values)
    await db.commit()
    return {"id": str(team.id), "team_code": team.team_code, "name": team.name}


@app.post("/api/v1/admin/events/{event_id}/teams/{team_id}/archive")
async def archive_team(event_id: uuid.UUID, team_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    team = await db.get(Team, team_id, with_for_update=True)
    if not team or team.event_id != event_id:
        raise HTTPException(404, "Team not found")
    team.status = "ARCHIVED"
    audit(db, user, "TEAM_ARCHIVED", "team", str(team.id), event_id)
    await db.commit()
    return {"status": "ARCHIVED"}


@app.post("/api/v1/admin/events/{event_id}/teams/import")
async def import_teams(event_id: uuid.UUID, file: UploadFile = File(...), user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    from io import BytesIO
    from openpyxl import load_workbook
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(415, "Upload an .xlsx workbook")
    content = await file.read(cfg.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > cfg.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Workbook exceeds upload limit")
    if not await db.get(Event, event_id):
        raise HTTPException(404, "Event not found")
    try:
        sheet = load_workbook(BytesIO(content), read_only=True, data_only=True).active
        rows = list(sheet.iter_rows(values_only=True))
    except Exception as exc:
        raise HTTPException(422, "Workbook could not be parsed") from exc
    if not rows or len(rows) > 2001:
        raise HTTPException(422, "Workbook must contain a header and no more than 2,000 teams")
    headers = [str(x or "").strip().casefold() for x in rows[0]]
    if not {"team_code", "name"}.issubset(headers):
        raise HTTPException(422, "Required columns: team_code, name")
    indices = {name: headers.index(name) for name in headers if name}
    parsed, seen, errors = [], set(), []
    for line, row in enumerate(rows[1:], 2):
        if not any(v is not None for v in row):
            continue
        data = {key: (row[pos] if pos < len(row) else None) for key, pos in indices.items()}
        code, name = str(data.get("team_code") or "").strip(), str(data.get("name") or "").strip()
        if not code or not name or len(code) > 64 or len(name) > 180:
            errors.append({"row": line, "error": "team_code and name are required and must fit limits"})
        elif code.casefold() in seen:
            errors.append({"row": line, "error": "duplicate team_code in workbook"})
        else:
            seen.add(code.casefold())
            parsed.append({"team_code": code, "name": name, "project_title": str(data.get("project_title") or "")[:240], "project_description": str(data.get("project_description") or "")[:10000]})
    if errors:
        return {"created": 0, "errors": errors}
    for record in parsed:
        db.add(Team(event_id=event_id, **record))
    audit(db, user, "TEAMS_IMPORTED", "event", str(event_id), event_id, after={"count": len(parsed), "filename": (file.filename or "")[:180]})
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(409, "Import conflicts with existing event teams; no rows were imported")
    return {"created": len(parsed), "errors": []}


@app.post("/api/v1/admin/evaluators", status_code=201)
async def create_evaluator(payload: EvaluatorIn, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    display_name = " ".join(payload.display_name.split())
    if (await db.execute(select(User.id).where(func.lower(User.display_name) == display_name.casefold()))).scalar_one_or_none():
        raise HTTPException(409, "An account with this name already exists; use a unique name")
    email = str(payload.email).strip().lower() if payload.email else f"{uuid.uuid4().hex}@accounts.evalu8.invalid"
    if (await db.execute(select(User.id).where(func.lower(User.email) == email))).scalar_one_or_none():
        raise HTTPException(409, "Evaluator already exists")
    password = payload.password or new_temporary_passphrase()
    evaluator = User(role=Role.EVALUATOR, email=email, display_name=display_name, password_hash=hash_password(password), must_change_password=payload.password is None, credential_expires_at=credential_expiry() if payload.password is None else None)
    db.add(evaluator)
    await db.flush()
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    code = "EV-" + "".join(secrets.choice(alphabet) for _ in range(8))
    db.add(EvaluatorProfile(user_id=evaluator.id, evaluator_code=code, created_by=user.id))
    for event_id in set(payload.event_ids):
        if not await db.get(Event, event_id):
            raise HTTPException(422, f"Unknown event: {event_id}")
        db.add(EventMembership(event_id=event_id, evaluator_id=evaluator.id, status="ACTIVE", granted_by=user.id))
    audit(db, user, "EVALUATOR_CREATED", "user", str(evaluator.id), after={"evaluator_code": code, "event_ids": [str(x) for x in payload.event_ids]})
    await db.commit()
    if payload.password is not None:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=201, content={"id": str(evaluator.id), "evaluator_code": code, "username": display_name, "password_set_by_admin": True}, headers={"Cache-Control": "no-store"})
    return ResponseCredential(code, password, str(evaluator.id))


def ResponseCredential(code: str, password: str, evaluator_id: str):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=201, content={"id": evaluator_id, "evaluator_code": code, "temporary_passphrase": password, "shown_once": True}, headers={"Cache-Control": "no-store"})


@app.post("/api/v1/admin/evaluators/{evaluator_id}/reset-credential")
async def reset_credential(evaluator_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    evaluator = await db.get(User, evaluator_id, with_for_update=True)
    if not evaluator or evaluator.role != Role.EVALUATOR:
        raise HTTPException(404, "Evaluator not found")
    password = new_temporary_passphrase()
    evaluator.password_hash = hash_password(password)
    evaluator.must_change_password = True
    evaluator.credential_expires_at = credential_expiry()
    await db.execute(update(LoginSession).where(LoginSession.user_id == evaluator.id, LoginSession.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC)))
    audit(db, user, "CREDENTIAL_RESET", "user", str(evaluator.id))
    await db.commit()
    from fastapi.responses import JSONResponse
    return JSONResponse({"temporary_passphrase": password, "shown_once": True}, headers={"Cache-Control": "no-store"})


@app.post("/api/v1/admin/events/{event_id}/members")
async def add_membership(event_id: uuid.UUID, payload: MembershipIn, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    evaluator = await db.get(User, payload.evaluator_id)
    if not evaluator or evaluator.role != Role.EVALUATOR or not await db.get(Event, event_id):
        raise HTTPException(404, "Event or evaluator not found")
    row = await db.get(EventMembership, (event_id, payload.evaluator_id))
    if row:
        row.status, row.revoked_at, row.granted_by = "ACTIVE", None, user.id
    else:
        row = EventMembership(event_id=event_id, evaluator_id=payload.evaluator_id, status="ACTIVE", granted_by=user.id)
        db.add(row)
    audit(db, user, "MEMBERSHIP_GRANTED", "membership", str(payload.evaluator_id), event_id)
    await db.commit()
    return {"event_id": str(event_id), "evaluator_id": str(payload.evaluator_id), "status": row.status}


@app.delete("/api/v1/admin/events/{event_id}/members/{evaluator_id}", status_code=204)
async def revoke_membership(event_id: uuid.UUID, evaluator_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    row = await db.get(EventMembership, (event_id, evaluator_id), with_for_update=True)
    if not row:
        raise HTTPException(404, "Membership not found")
    row.status, row.revoked_at = "REVOKED", datetime.now(UTC)
    audit(db, user, "MEMBERSHIP_REVOKED", "membership", str(evaluator_id), event_id)
    await db.commit()


@app.get("/api/v1/admin/evaluators")
async def list_evaluators(limit: int = 100, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    users = (await db.execute(select(User, EvaluatorProfile).join(EvaluatorProfile).where(User.role == Role.EVALUATOR).order_by(User.display_name).limit(min(max(limit, 1), 200)))).all()
    return [{"id": str(u.id), "evaluator_code": p.evaluator_code, "username": u.display_name, "display_name": u.display_name, "is_active": u.is_active, "must_change_password": u.must_change_password} for u, p in users]


@app.post("/api/v1/admin/evaluators/{evaluator_id}/deactivate")
async def deactivate_evaluator(evaluator_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    evaluator = await db.get(User, evaluator_id, with_for_update=True)
    if not evaluator or evaluator.role != Role.EVALUATOR:
        raise HTTPException(404, "Evaluator not found")
    evaluator.is_active = False
    await db.execute(update(LoginSession).where(LoginSession.user_id == evaluator.id, LoginSession.revoked_at.is_(None)).values(revoked_at=datetime.now(UTC)))
    audit(db, user, "EVALUATOR_DEACTIVATED", "user", str(evaluator.id))
    await db.commit()
    return {"is_active": False}


@app.post("/api/v1/admin/evaluators/{evaluator_id}/reactivate")
async def reactivate_evaluator(evaluator_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    evaluator = await db.get(User, evaluator_id, with_for_update=True)
    if not evaluator or evaluator.role != Role.EVALUATOR:
        raise HTTPException(404, "Evaluator not found")
    evaluator.is_active = True
    audit(db, user, "EVALUATOR_REACTIVATED", "user", str(evaluator.id))
    await db.commit()
    return {"is_active": True}


@app.post("/api/v1/admin/events/{event_id}/criteria-versions", status_code=201)
async def create_criteria_version(event_id: uuid.UUID, payload: CriteriaVersionIn, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    if event.lifecycle_state == EventState.ARCHIVED:
        raise HTTPException(409, "Archived events are read-only")
    if len({c.key.casefold() for c in payload.criteria}) != len(payload.criteria):
        raise HTTPException(422, "Criterion keys must be unique")
    latest = (await db.execute(select(func.max(CriteriaVersion.version)).where(CriteriaVersion.event_id == event_id))).scalar_one() or 0
    version = CriteriaVersion(event_id=event_id, version=latest + 1, state="DRAFT", created_by=user.id)
    db.add(version)
    await db.flush()
    for criterion in payload.criteria:
        db.add(Criterion(event_id=event_id, criteria_version_id=version.id, **criterion.model_dump()))
    audit(db, user, "CRITERIA_VERSION_CREATED", "criteria_version", str(version.id), event_id, after={"version": version.version})
    await db.commit()
    return {"id": str(version.id), "version": version.version, "state": version.state}


@app.post("/api/v1/admin/events/{event_id}/criteria-versions/{version_id}/publish")
async def publish_criteria(event_id: uuid.UUID, version_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    event = await lock_event(db, event_id)
    version = await db.get(CriteriaVersion, version_id, with_for_update=True)
    if not version or version.event_id != event_id or version.state != "DRAFT":
        raise HTTPException(404, "Draft criteria version not found")
    existing = (await db.execute(select(func.count()).select_from(Evaluation).where(Evaluation.event_id == event_id))).scalar_one()
    if existing and event.active_criteria_version_id != version_id:
        raise HTTPException(409, "Criteria are frozen after the first evaluation record; create a new event for a different rubric")
    criteria = (await db.execute(select(Criterion).where(Criterion.criteria_version_id == version_id, Criterion.enabled.is_(True)))).scalars().all()
    if not criteria or any(c.max_score <= 0 for c in criteria) or sum((c.max_score for c in criteria), Decimal(0)) > Decimal("10000"):
        raise HTTPException(422, "At least one enabled criterion with positive maximum is required")
    if event.active_criteria_version_id:
        previous = await db.get(CriteriaVersion, event.active_criteria_version_id, with_for_update=True)
        if previous:
            previous.state = "RETIRED"
    version.state = "ACTIVE"
    version.published_at = datetime.now(UTC)
    event.active_criteria_version_id = version.id
    audit(db, user, "CRITERIA_VERSION_PUBLISHED", "criteria_version", str(version.id), event_id, after={"version": version.version})
    await db.commit()
    return {"id": str(version.id), "version": version.version, "state": version.state}


@app.get("/api/v1/events/{event_id}/criteria")
async def get_criteria(event_id: uuid.UUID, user: User = Depends(authenticated), db: AsyncSession = Depends(get_db)):
    await event_member(event_id, user, db)
    event = await db.get(Event, event_id)
    if not event or not event.active_criteria_version_id:
        raise HTTPException(404, "Criteria not found")
    values = (await db.execute(select(Criterion).where(Criterion.criteria_version_id == event.active_criteria_version_id, Criterion.enabled.is_(True)).order_by(Criterion.display_order))).scalars().all()
    return [{"id": str(c.id), "key": c.key, "name": c.name, "description": c.description, "max_score": str(c.max_score), "decimal_places": c.decimal_places, "required": c.required, "display_order": c.display_order} for c in values]


def eval_result(row: Evaluation, scores: list[EvaluationScore]):
    return {"id": str(row.id), "team_id": str(row.team_id), "state": row.state.value, "revision": row.revision, "submitted_at": row.submitted_at, "total": str(sum((x.score for x in scores), Decimal(0))), "scores": [{"criterion_id": str(s.criterion_id), "score": str(s.score), "comment": s.comment} for s in scores]}


async def evaluator_evaluation(event_id: uuid.UUID, team_id: uuid.UUID, payload: EvaluationIn, submit: bool, key: str, expected_revision: int | None, request: Request, user: User, db: AsyncSession):
    if payload.team_id != team_id:
        raise HTTPException(422, "Body team_id must match the requested team")
    if not key or len(key) > 200:
        raise HTTPException(400, "A valid Idempotency-Key header is required")
    event = await lock_event(db, event_id)
    if event.evaluation_state != WindowState.OPEN or event.lifecycle_state != EventState.ACTIVE:
        raise HTTPException(409, "Evaluations are not open")
    membership = await db.get(EventMembership, (event_id, user.id))
    team = await db.get(Team, team_id)
    if not membership or membership.status != "ACTIVE" or not team or team.event_id != event_id or team.status != "ACTIVE":
        raise HTTPException(404, "Team not found")
    if event.active_criteria_version_id is None:
        raise HTTPException(409, "Criteria are not configured")
    canonical = json.dumps({"event_id": str(event_id), "team_id": str(team_id), "submit": submit, "payload": payload.model_dump(mode="json"), "expected_revision": expected_revision}, sort_keys=True, separators=(",", ":"))
    request_hash = hashlib.sha256(canonical.encode()).digest()
    scope = f"evaluation:{event_id}:{team_id}:{'submit' if submit else 'save'}"
    key_hash = keyed_hash(key)
    existing_key = (await db.execute(select(IdempotencyRecord).where(IdempotencyRecord.actor_id == user.id, IdempotencyRecord.scope == scope, IdempotencyRecord.key_hash == key_hash))).scalar_one_or_none()
    existing_eval = (await db.execute(select(Evaluation).where(Evaluation.event_id == event_id, Evaluation.evaluator_id == user.id, Evaluation.team_id == team_id).with_for_update())).scalar_one_or_none()
    if existing_eval and existing_eval.state == RecordState.INVALIDATED:
        raise HTTPException(409, "This evaluation was invalidated by an administrator")
    if existing_key:
        if existing_key.request_hash != request_hash:
            raise HTTPException(409, "Idempotency key was already used with a different request")
        if existing_eval:
            saved = (await db.execute(select(EvaluationScore).where(EvaluationScore.evaluation_id == existing_eval.id))).scalars().all()
            return eval_result(existing_eval, saved)
    if existing_eval and expected_revision is None:
        raise HTTPException(428, "expected_revision is required when editing an existing evaluation")
    if existing_eval and existing_eval.revision != expected_revision:
        raise HTTPException(409, "Evaluation changed in another session; refresh before editing")
    criteria = (await db.execute(select(Criterion).where(Criterion.criteria_version_id == event.active_criteria_version_id, Criterion.enabled.is_(True)))).scalars().all()
    by_id = {c.id: c for c in criteria}
    seen = set()
    normalized = []
    for item in payload.scores:
        criterion = by_id.get(item.criterion_id)
        if not criterion or item.criterion_id in seen:
            raise HTTPException(422, "Unknown or duplicate criterion")
        if item.score > criterion.max_score or item.score.quantize(Decimal(1).scaleb(-criterion.decimal_places)) != item.score:
            raise HTTPException(422, f"Invalid score for criterion {criterion.name}")
        seen.add(item.criterion_id)
        normalized.append((criterion, item))
    if submit and any(c.required and c.id not in seen for c in criteria):
        raise HTTPException(422, "Every required criterion must have a score before submission")
    if existing_eval and existing_eval.state == RecordState.SUBMITTED and not submit and existing_eval.submitted_at:
        # Submitted edits are allowed until lock; replacement still uses optimistic revision.
        pass
    evaluation = existing_eval
    if not evaluation:
        evaluation = Evaluation(event_id=event_id, evaluator_id=user.id, team_id=team_id, criteria_version_id=event.active_criteria_version_id, state=RecordState.DRAFT, revision=1)
        db.add(evaluation)
        await db.flush()
    elif evaluation.criteria_version_id != event.active_criteria_version_id:
        raise HTTPException(409, "This evaluation uses a retired criteria version")
    before = (evaluation.revision - 1) if existing_eval is None else evaluation.revision
    await db.execute(delete(EvaluationScore).where(EvaluationScore.evaluation_id == evaluation.id))
    for criterion, item in normalized:
        db.add(EvaluationScore(evaluation_id=evaluation.id, event_id=event_id, criteria_version_id=evaluation.criteria_version_id, criterion_id=criterion.id, score=item.score, comment=item.comment))
    evaluation.revision = before + 1
    evaluation.updated_at = datetime.now(UTC)
    if submit:
        evaluation.state = RecordState.SUBMITTED
        evaluation.submitted_at = datetime.now(UTC)
    total = sum((item.score for _, item in normalized), Decimal(0))
    snapshot = [{"criterion_id": str(c.id), "score": str(item.score), "comment": item.comment} for c, item in normalized]
    db.add(EvaluationRevision(evaluation_id=evaluation.id, revision=evaluation.revision, actor_id=user.id, change_kind="SUBMIT" if submit else ("EDIT" if before else "DRAFT_SAVE"), criteria_version_id=evaluation.criteria_version_id, scores_snapshot=snapshot, total_snapshot=total))
    db.add(IdempotencyRecord(actor_id=user.id, scope=scope, key_hash=key_hash, request_hash=request_hash, resource_id=evaluation.id))
    audit(db, user, "EVALUATION_SUBMITTED" if submit else "EVALUATION_SAVED", "evaluation", str(evaluation.id), event_id, after={"revision": evaluation.revision, "state": evaluation.state.value, "total": str(total) if submit else None}, request_id=request.headers.get("X-Request-ID"))
    await db.commit()
    return eval_result(evaluation, [EvaluationScore(criterion_id=c.id, score=item.score, comment=item.comment) for c, item in normalized])


@app.put("/api/v1/events/{event_id}/teams/{team_id}/my-evaluation")
async def save_evaluation(event_id: uuid.UUID, team_id: uuid.UUID, payload: EvaluationIn, request: Request, key: str | None = Header(default=None, alias="Idempotency-Key"), user: User = Depends(evaluator_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    await event_member(event_id, user, db)
    return await evaluator_evaluation(event_id, team_id, payload, False, key or "", payload.expected_revision, request, user, db)


@app.post("/api/v1/events/{event_id}/teams/{team_id}/submit")
async def submit_evaluation(event_id: uuid.UUID, team_id: uuid.UUID, payload: EvaluationIn, request: Request, key: str | None = Header(default=None, alias="Idempotency-Key"), user: User = Depends(evaluator_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    await event_member(event_id, user, db)
    expected = payload.expected_revision
    result = await evaluator_evaluation(event_id, team_id, payload, True, key or "", expected, request, user, db)
    result["state"] = "SUBMITTED"
    return result


@app.get("/api/v1/events/{event_id}/my-evaluations")
async def my_evaluations(event_id: uuid.UUID, user: User = Depends(evaluator_user), _: User = Depends(current_session), db: AsyncSession = Depends(get_db)):
    await event_member(event_id, user, db)
    rows = (await db.execute(select(Evaluation).where(Evaluation.event_id == event_id, Evaluation.evaluator_id == user.id).order_by(Evaluation.updated_at.desc()).limit(200))).scalars().all()
    if not rows:
        return []
    scores = (await db.execute(
        select(EvaluationScore)
        .where(EvaluationScore.evaluation_id.in_([row.id for row in rows]))
        .order_by(EvaluationScore.criterion_id)
    )).scalars().all()
    scores_by_evaluation: dict[uuid.UUID, list[EvaluationScore]] = {}
    for score in scores:
        scores_by_evaluation.setdefault(score.evaluation_id, []).append(score)
    return [eval_result(row, scores_by_evaluation.get(row.id, [])) for row in rows]


@app.get("/api/v1/evaluator/dashboard")
async def evaluator_dashboard(user: User = Depends(evaluator_user), db: AsyncSession = Depends(get_db)):
    memberships = (await db.execute(select(EventMembership, Event).join(Event, Event.id == EventMembership.event_id).where(EventMembership.evaluator_id == user.id, EventMembership.status == "ACTIVE").order_by(Event.created_at.desc()))).all()
    counts = (await db.execute(select(Evaluation.state, func.count()).where(Evaluation.evaluator_id == user.id).group_by(Evaluation.state))).all()
    totals = {state.value: count for state, count in counts}
    recent = (await db.execute(select(Evaluation, Team.name).join(Team, Team.id == Evaluation.team_id).where(Evaluation.evaluator_id == user.id).order_by(Evaluation.updated_at.desc()).limit(5))).all()
    return {"display_name": user.display_name, "events": [{"id": str(e.id), "name": e.name, "evaluation_state": e.evaluation_state.value} for _, e in memberships], "submitted": totals.get("SUBMITTED", 0), "drafts": totals.get("DRAFT", 0), "recent": [{"evaluation_id": str(ev.id), "team_name": name, "state": ev.state.value, "updated_at": ev.updated_at.isoformat()} for ev, name in recent]}


@app.get("/api/v1/admin/events/{event_id}/leaderboard")
async def leaderboard(event_id: uuid.UUID, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    event = await db.get(Event, event_id)
    if not event:
        raise HTTPException(404, "Event not found")
    evaluation_totals = (
        select(
            Evaluation.id.label("evaluation_id"),
            Evaluation.team_id.label("team_id"),
            func.coalesce(func.sum(EvaluationScore.score), Decimal(0)).label("total_score"),
        )
        .outerjoin(EvaluationScore, EvaluationScore.evaluation_id == Evaluation.id)
        .where(Evaluation.event_id == event_id, Evaluation.state == RecordState.SUBMITTED)
        .group_by(Evaluation.id, Evaluation.team_id)
        .subquery()
    )
    aggregate_rows = (await db.execute(
        select(
            Team.id,
            Team.team_code,
            Team.name,
            func.count(evaluation_totals.c.evaluation_id),
            func.avg(evaluation_totals.c.total_score),
        )
        .outerjoin(evaluation_totals, evaluation_totals.c.team_id == Team.id)
        .where(Team.event_id == event_id, Team.status == "ACTIVE")
        .group_by(Team.id, Team.team_code, Team.name)
        .order_by(Team.team_code)
    )).all()
    rows = [
        {
            "team_id": str(team_id),
            "team_code": team_code,
            "team_name": team_name,
            "evaluation_count": count,
            "average_score": str(Decimal(average).quantize(Decimal("0.0001"))) if average is not None else None,
        }
        for team_id, team_code, team_name, count, average in aggregate_rows
    ]
    rows.sort(key=lambda item: Decimal(item["average_score"]) if item["average_score"] is not None else Decimal(-1), reverse=True)
    rank, previous = 0, None
    for index, row in enumerate(rows, 1):
        value = row["average_score"]
        if value != previous:
            rank = index
        row["rank"] = rank
        previous = value
    return {"event_id": str(event_id), "updated_at": datetime.now(UTC).isoformat(), "items": rows}


@app.get("/api/v1/admin/events/{event_id}/results")
async def results(event_id: uuid.UUID, user: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    base = await leaderboard(event_id, user, db)
    items = base["items"]
    if not items:
        return base
    team_ids = [uuid.UUID(item["team_id"]) for item in items]
    submitted_rows = (await db.execute(
        select(Evaluation, User.display_name)
        .join(User, User.id == Evaluation.evaluator_id)
        .where(
            Evaluation.event_id == event_id,
            Evaluation.team_id.in_(team_ids),
            Evaluation.state == RecordState.SUBMITTED,
        )
        .order_by(Evaluation.team_id, Evaluation.created_at, Evaluation.id)
    )).all()
    evaluation_ids = [evaluation.id for evaluation, _ in submitted_rows]
    score_rows = []
    if evaluation_ids:
        score_rows = (await db.execute(
            select(Evaluation.team_id, EvaluationScore, Criterion.name)
            .join(EvaluationScore, EvaluationScore.evaluation_id == Evaluation.id)
            .join(Criterion, Criterion.id == EvaluationScore.criterion_id)
            .where(Evaluation.id.in_(evaluation_ids))
            .order_by(Evaluation.team_id, Evaluation.id, Criterion.display_order)
        )).all()
    scores_by_evaluation: dict[uuid.UUID, list[dict]] = {}
    criterion_totals: dict[tuple[uuid.UUID, uuid.UUID], tuple[Decimal, int, str]] = {}
    for team_id, score, criterion_name in score_rows:
        scores_by_evaluation.setdefault(score.evaluation_id, []).append({
            "criterion_id": str(score.criterion_id),
            "criterion_name": criterion_name,
            "score": str(score.score),
            "comment": score.comment,
        })
        key = (team_id, score.criterion_id)
        total, count, _ = criterion_totals.get(key, (Decimal(0), 0, criterion_name))
        criterion_totals[key] = (total + score.score, count + 1, criterion_name)
    details_by_team: dict[uuid.UUID, list[dict]] = {}
    for evaluation, evaluator_name in submitted_rows:
        details_by_team.setdefault(evaluation.team_id, []).append({
            "evaluator_id": str(evaluation.evaluator_id),
            "evaluator_name": evaluator_name,
            "evaluation_id": str(evaluation.id),
            "revision": evaluation.revision,
            "scores": scores_by_evaluation.get(evaluation.id, []),
        })
    averages_by_team: dict[uuid.UUID, list[dict]] = {}
    for (team_id, criterion_id), (total, count, criterion_name) in criterion_totals.items():
        average = (total / count).quantize(Decimal("0.0001"))
        averages_by_team.setdefault(team_id, []).append({
            "criterion_id": str(criterion_id),
            "criterion_name": criterion_name,
            "average_score": str(average),
            "score_count": count,
        })
    for item in items:
        team_id = uuid.UUID(item["team_id"])
        item["evaluations"] = details_by_team.get(team_id, [])
        item["criterion_averages"] = averages_by_team.get(team_id, [])
    return base


@app.get("/api/v1/admin/events/{event_id}/audit-logs")
async def audit_logs(event_id: uuid.UUID, limit: int = 100, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(AuditLog).where(AuditLog.event_id == event_id).order_by(AuditLog.occurred_at.desc()).limit(min(max(limit, 1), 200)))).scalars().all()
    return [{"actor_id": str(x.actor_id) if x.actor_id else None, "actor_role": x.actor_role, "action": x.action, "target_type": x.target_type, "target_id": x.target_id, "before": x.before_data, "after": x.after_data, "occurred_at": x.occurred_at} for x in rows]


@app.get("/api/v1/admin/events/{event_id}/evaluators/{evaluator_id}/pending")
async def evaluator_pending(event_id: uuid.UUID, evaluator_id: uuid.UUID, _: User = Depends(admin_user), db: AsyncSession = Depends(get_db)):
    membership = await db.get(EventMembership, (event_id, evaluator_id))
    evaluator = await db.get(User, evaluator_id)
    if not membership or not evaluator or evaluator.role != Role.EVALUATOR:
        raise HTTPException(404, "Evaluator membership not found")
    query = select(Team, Evaluation).outerjoin(Evaluation, and_(
        Evaluation.event_id == event_id, Evaluation.team_id == Team.id, Evaluation.evaluator_id == evaluator_id,
    )).where(Team.event_id == event_id, Team.status == "ACTIVE").order_by(Team.team_code)
    rows = (await db.execute(query)).all()
    return [{"team_id": str(team.id), "team_code": team.team_code, "team_name": team.name, "evaluation_state": evaluation.state.value if evaluation else None, "revision": evaluation.revision if evaluation else None} for team, evaluation in rows if not evaluation or evaluation.state != RecordState.SUBMITTED]


@app.post("/api/v1/admin/evaluations/{evaluation_id}/invalidate")
async def invalidate_evaluation(evaluation_id: uuid.UUID, payload: InvalidationIn, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    initial = await db.get(Evaluation, evaluation_id)
    if not initial:
        raise HTTPException(404, "Evaluation not found")
    event_id = initial.event_id
    await lock_event(db, event_id)
    evaluation = (await db.execute(select(Evaluation).where(Evaluation.id == evaluation_id).with_for_update())).scalar_one_or_none()
    if not evaluation or evaluation.state != RecordState.SUBMITTED:
        raise HTTPException(409, "Only submitted evaluations can be invalidated")
    scores = (await db.execute(select(EvaluationScore).where(EvaluationScore.evaluation_id == evaluation.id).order_by(EvaluationScore.criterion_id))).scalars().all()
    snapshot = [{"criterion_id": str(x.criterion_id), "score": str(x.score), "comment": x.comment} for x in scores]
    total = sum((x.score for x in scores), Decimal(0))
    old_revision = evaluation.revision
    evaluation.state = RecordState.INVALIDATED
    evaluation.revision += 1
    db.add(EvaluationRevision(evaluation_id=evaluation.id, revision=evaluation.revision, actor_id=user.id, change_kind="INVALIDATE", criteria_version_id=evaluation.criteria_version_id, scores_snapshot=snapshot, total_snapshot=total))
    audit(db, user, "EVALUATION_INVALIDATED", "evaluation", str(evaluation.id), event_id, before={"state": "SUBMITTED", "revision": old_revision}, after={"state": "INVALIDATED", "revision": evaluation.revision, "reason": payload.reason})
    await db.commit()
    return {"id": str(evaluation.id), "state": evaluation.state.value, "revision": evaluation.revision}


def safe_cell(value):
    text = "" if value is None else str(value)
    stripped = text.lstrip()
    if stripped.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


@app.post("/api/v1/admin/events/{event_id}/export")
async def export_results(event_id: uuid.UUID, user: User = Depends(admin_user), _: User = Depends(require_csrf), db: AsyncSession = Depends(get_db)):
    from io import BytesIO
    from openpyxl import Workbook
    data = await results(event_id, user, db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Leaderboard"
    ws.append(["Rank", "Team ID", "Team", "Evaluations", "Average score"])
    for row in data["items"]:
        ws.append([row["rank"], safe_cell(row["team_code"]), safe_cell(row["team_name"]), row["evaluation_count"], row["average_score"]])
    detail = wb.create_sheet("Evaluator scores")
    detail.append(["Team", "Evaluator", "Criterion", "Score", "Comment"])
    for row in data["items"]:
        for evaluation in row.get("evaluations", []):
            for score in evaluation["scores"]:
                detail.append([safe_cell(row["team_name"]), safe_cell(evaluation["evaluator_name"]), safe_cell(score["criterion_name"]), score["score"], safe_cell(score["comment"])])
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    audit(db, user, "RESULTS_EXPORTED", "event", str(event_id), event_id)
    await db.commit()
    filename = f"event-{event_id}-results.xlsx"
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})
