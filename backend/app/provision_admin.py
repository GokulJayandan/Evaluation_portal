import asyncio
import getpass

from sqlalchemy import select

from .db import SessionLocal
from .models import Role, User
from .security import hash_password


def strong(password: str) -> bool:
    return len(password) >= 16 and any(c.islower() for c in password) and any(c.isupper() for c in password) and any(c.isdigit() for c in password) and any(not c.isalnum() for c in password)


async def main():
    email = input("Initial admin email: ").strip().lower()
    name = input("Admin display name: ").strip()
    password = getpass.getpass("Admin password (16+ chars with upper/lower/digit/symbol): ")
    confirmation = getpass.getpass("Confirm password: ")
    if not strong(password) or password != confirmation:
        raise SystemExit("Password did not meet policy or confirmation failed")
    async with SessionLocal() as db:
        exists = (await db.execute(select(User.id).where(User.role == Role.ADMIN))).first()
        if exists:
            raise SystemExit("An administrator already exists; this command only provisions the initial admin")
        db.add(User(role=Role.ADMIN, email=email, display_name=name, password_hash=hash_password(password)))
        await db.commit()
    print("Initial admin created. Sign in and enroll TOTP MFA before enabling production admin access.")


if __name__ == "__main__":
    asyncio.run(main())
