import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings, migration_database_url, normalize_async_database_url


def test_bootstrap_settings_are_all_or_none():
    with pytest.raises(ValidationError, match="requires APP_BOOTSTRAP_ADMIN_EMAIL"):
        Settings(bootstrap_admin_email="admin@example.com")


def test_bootstrap_requires_a_strong_password():
    with pytest.raises(ValidationError, match=r"16\+ characters"):
        Settings(
            bootstrap_admin_email="admin@example.com",
            bootstrap_admin_name="Admin",
            bootstrap_admin_password=SecretStr("weak"),
        )


def test_bootstrap_accepts_complete_strong_credentials():
    settings = Settings(
        bootstrap_admin_email="admin@example.com",
        bootstrap_admin_name="Admin",
        bootstrap_admin_password=SecretStr("Strong-Admin-Password-2026!"),
    )
    assert settings.bootstrap_admin_email == "admin@example.com"
    assert settings.bootstrap_admin_name == "Admin"
    assert settings.bootstrap_admin_password.get_secret_value() == "Strong-Admin-Password-2026!"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgres://user:pass@host/db", "postgresql+asyncpg://user:pass@host/db"),
        ("postgresql://user:pass@host/db", "postgresql+asyncpg://user:pass@host/db"),
        ("postgresql+asyncpg://user:pass@host/db", "postgresql+asyncpg://user:pass@host/db"),
    ],
)
def test_postgres_url_is_normalized_for_asyncpg(url, expected):
    assert normalize_async_database_url(url) == expected


def test_migration_url_prefers_dedicated_migration_credential():
    assert migration_database_url(
        "postgresql+asyncpg://app:runtime@db/app",
        "postgres://migrator:migrate@db/app",
    ) == "postgresql+asyncpg://migrator:migrate@db/app"


def test_migration_url_falls_back_to_runtime_credential():
    assert migration_database_url("postgres://app:runtime@db/app") == (
        "postgresql+asyncpg://app:runtime@db/app"
    )
