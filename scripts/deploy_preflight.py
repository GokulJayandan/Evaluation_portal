"""Check deployment settings without printing credential values.

Run from the repository root:
  python scripts/deploy_preflight.py api
  python scripts/deploy_preflight.py migration
  $env:API_PROXY_TARGET = 'https://your-api-host'; python scripts/deploy_preflight.py vercel
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.parse import urlsplit

PLACEHOLDERS = (
    "replace-", "replace_", "change-this", "change-before", "change-me",
    "local-development-secret", "local-mfa-key", ".invalid", "example.com",
)


def is_placeholder(value: str) -> bool:
    return any(marker in value.casefold() for marker in PLACEHOLDERS)


def normalize_db_url(value: str) -> str:
    if value.startswith("postgres://"):
        return "postgresql+asyncpg://" + value[len("postgres://"):]
    if value.startswith("postgresql://"):
        return "postgresql+asyncpg://" + value[len("postgresql://"):]
    return value


def valid_db(name: str, value: str, production: bool) -> tuple[list[str], object]:
    errors: list[str] = []
    try:
        parsed = urlsplit(normalize_db_url(value.strip()))
        _ = parsed.port
    except ValueError:
        parsed = urlsplit("")
        errors.append(f"{name}: must be a valid PostgreSQL connection URL")
    if parsed.scheme != "postgresql+asyncpg" or not parsed.hostname or not parsed.path.strip("/"):
        errors.append(f"{name}: must include a PostgreSQL host and database")
    if not parsed.username or not parsed.password:
        errors.append(f"{name}: must include the role's credentials")
    if production and parsed.hostname and parsed.hostname.casefold() in {"localhost", "127.0.0.1"}:
        errors.append(f"{name}: production must use the hosted database")
    if is_placeholder(value):
        errors.append(f"{name}: still contains a template placeholder")
    return errors, parsed


def check_origin(name: str, value: str) -> str | None:
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError:
        return f"{name}: must be a valid HTTPS origin"
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
        or "*" in value
    ):
        return f"{name}: must be an exact HTTPS origin without credentials, path, query, or wildcard"
    if is_placeholder(value):
        return f"{name}: still contains a template placeholder"
    return None


def check_api() -> list[str]:
    errors: list[str] = []
    if os.getenv("APP_ENVIRONMENT", "").casefold() != "production":
        errors.append("APP_ENVIRONMENT: set to production for hosted deployment")

    db_errors, _ = valid_db("APP_DATABASE_URL", os.getenv("APP_DATABASE_URL", ""), True)
    errors.extend(db_errors)
    secrets = {name: os.getenv(name, "") for name in ("APP_SESSION_SECRET", "APP_MFA_ENCRYPTION_SECRET")}
    for name, value in secrets.items():
        if len(value.encode("utf-8")) < 32:
            errors.append(f"{name}: must contain at least 32 bytes")
        if is_placeholder(value):
            errors.append(f"{name}: still contains a template placeholder")
    if secrets["APP_SESSION_SECRET"] == secrets["APP_MFA_ENCRYPTION_SECRET"]:
        errors.append("APP_SESSION_SECRET and APP_MFA_ENCRYPTION_SECRET: use different values")
    for name in ("APP_COOKIE_SECURE", "APP_REQUIRE_ADMIN_MFA"):
        if os.getenv(name, "").casefold() != "true":
            errors.append(f"{name}: must be true in production")

    try:
        origins = json.loads(os.getenv("APP_CORS_ORIGINS", ""))
    except json.JSONDecodeError:
        origins = None
    if not isinstance(origins, list) or not origins or not all(isinstance(item, str) for item in origins):
        errors.append("APP_CORS_ORIGINS: must be a JSON array of exact HTTPS origins")
    else:
        for index, origin in enumerate(origins):
            issue = check_origin(f"APP_CORS_ORIGINS[{index}]", origin)
            if issue:
                errors.append(issue)

    names = ("APP_BOOTSTRAP_ADMIN_EMAIL", "APP_BOOTSTRAP_ADMIN_NAME", "APP_BOOTSTRAP_ADMIN_PASSWORD")
    supplied = [bool(os.getenv(name, "").strip()) for name in names]
    if any(supplied) and not all(supplied):
        errors.append("APP_BOOTSTRAP_ADMIN_*: set all three values or leave all three empty")
    if all(supplied):
        password = os.getenv("APP_BOOTSTRAP_ADMIN_PASSWORD", "")
        if (
            len(password) < 16
            or not any(c.islower() for c in password)
            or not any(c.isupper() for c in password)
            or not any(c.isdigit() for c in password)
            or not any(not c.isalnum() for c in password)
        ):
            errors.append("APP_BOOTSTRAP_ADMIN_PASSWORD: does not meet the 16+ character password policy")
        elif is_placeholder(password):
            errors.append("APP_BOOTSTRAP_ADMIN_PASSWORD: still contains a template placeholder")
    return errors


def check_migration() -> list[str]:
    value = os.getenv("MIGRATION_DATABASE_URL", "").strip()
    errors, migration = valid_db("MIGRATION_DATABASE_URL", value, False)
    if not value:
        errors.append("MIGRATION_DATABASE_URL: required for a schema release job")
    runtime_url = os.getenv("APP_DATABASE_URL", "").strip()
    if runtime_url:
        _, runtime = valid_db("APP_DATABASE_URL", runtime_url, False)
        if migration.username and runtime.username and migration.username == runtime.username:
            errors.append("MIGRATION_DATABASE_URL: use a different database role from APP_DATABASE_URL")
    return errors


def check_vercel() -> list[str]:
    errors: list[str] = []
    value = os.getenv("API_PROXY_TARGET", "").strip()
    if not value:
        errors.append("API_PROXY_TARGET: set the actual Render API origin")
    else:
        issue = check_origin("API_PROXY_TARGET", value)
        if issue:
            errors.append(issue)
    if os.getenv("NEXT_PUBLIC_API_URL", "").strip():
        errors.append("NEXT_PUBLIC_API_URL: remove it when using API_PROXY_TARGET; the proxy is same-origin")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("api", "migration", "vercel"))
    target = parser.parse_args().target
    check = {"api": check_api, "migration": check_migration, "vercel": check_vercel}[target]
    errors = check()
    if errors:
        print(f"Deployment preflight: FAIL ({target})")
        print("\n".join(f"- {item}" for item in errors))
        print("Credential values are never displayed.")
        return 1
    print(f"Deployment preflight: PASS ({target})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
