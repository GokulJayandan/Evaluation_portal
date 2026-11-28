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
    db.add(LoginSession(user_id=user.id, secret_hash=keyed_hash(token), c