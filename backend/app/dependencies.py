import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_db
from .models import EventMembership, Role, Session, User
from .security import keyed_hash


async def current_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
    token: str | None = Cookie(default=None, alias=get_settings().session_cookie),
) -> tuple[User, Session]:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    row = (await db.execute(select(Session, User).join(User).where(Session.secret_hash == keyed_hash(token)))).first()
    if not row:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    session, user = row
    now = datetime.now(UTC)
    if session.revoked_at or not user.is_active or session.idle_expires_at <= now or session.absolute_expires_at <= now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    if user.credential_expires_at and user.credential_expires_at <= now:
        user.must_change_password = True
    session.last_seen_at = now
    session.idle_expires_at = min(now + timedelta(minutes=get_settings().session_idle_minutes), session.absolute_expires_at)
    request.state.user_id = user.id
    await db.commit()
    return user, session


async def authenticated(ctx=Depends(current_session)) -> User:
    user = ctx[0]
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Change the temporary password before continuing")
    return user


async def admin_user(user: User = Depends(authenticated)) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


async def evaluator_user(user: User = Depends(authenticated)) -> User:
    if user.role != Role.EVALUATOR:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Evaluator access required")
    return user


async def require_csrf(
    request: Request,
    ctx=Depends(current_session),
    token: str | None = Header(default=None, alias=get_settings().csrf_header),
) -> User:
    user, session = ctx
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return user
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in {x.rstrip("/") for x in get_settings().cors_origins}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid request origin")
    if not token or not secrets.compare_digest(keyed_hash(token), session.csrf_hash):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF validation failed")
    return user


async def event_member(event_id: UUID, user: User, db: AsyncSession) -> None:
    if user.role == Role.ADMIN:
        return
    result = await db.execute(select(EventMembership).where(
        EventMembership.event_id == event_id,
        EventMembership.evaluator_id == user.id,
        EventMembership.status == "ACTIVE",
    ))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
