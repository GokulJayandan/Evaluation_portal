"""One-time, environment-driven bootstrap for the first administrator."""

import logging

from sqlalchemy import select, text

from .config import get_settings
from .db import SessionLocal
from .models import Role, User
from .security import hash_password

logger = logging.getLogger("hackathon.bootstrap")
_BOOTSTRAP_LOCK_ID = 684_209_177


async def bootstrap_first_admin() -> bool:
    """Create the first admin once; return whether an account was created.

    A transaction-scoped advisory lock prevents concurrent instances from both
    creating an administrator. The password is never written to logs, and an
    existing administrator is never modified.
    """
    settings = get_settings()
    email = settings.bootstrap_admin_email
    name = settings.bootstrap_admin_name
    password = settings.bootstrap_admin_password
    if not email or not name or password is None:
        return False

    async with SessionLocal() as db:
        async with db.begin():
            await db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": _BOOTSTRAP_LOCK_ID})
            existing = (await db.execute(select(User.id).where(User.role == Role.ADMIN).limit(1))).scalar_one_or_none()
            if existing is not None:
                logger.info("bootstrap_admin_skipped", extra={"reason": "admin_exists"})
                return False

            db.add(User(
                role=Role.ADMIN,
                email=email.strip().lower(),
                display_name=" ".join(name.split()),
                password_hash=hash_password(password.get_secret_value()),
            ))

    logger.info("bootstrap_admin_created")
    return True
