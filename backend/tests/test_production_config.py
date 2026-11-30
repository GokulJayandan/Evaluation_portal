import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings


def production_settings(**overrides):
    values = {
        "environment": "production",
        "database_url": "postgresql+asyncpg://runtime:db-password@db.internal:5432/evalu8",
        "session_secret": SecretStr("session-secret-" + "s" * 32),
        "mfa_encryption_secret": SecretStr("mfa-secret-" + "m" * 32),
        "cookie_secure": True,
        "require_admin_mfa": True,
        "cors_origins": ["https://judging.example.org"],
    }
    values.update(overrides)
    return Settings(**values)


def test_production_config_accepts_hosted_database_and_exact_https_origin():
    settings = production_settings()

    assert settings.environment == "production"
    assert settings.cookie_secure is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"cookie_secure": False},
        {"require_admin_mfa": False},
        {"database_url": "postgresql+asyncpg://app:password@localhost:5432/evalu8"},
        {"session_secret": SecretStr("short")},
        {"mfa_encryption_secret": SecretStr("session-secret-" + "s" * 32)},
        {"cors_origins": ["*"]},
        {"cors_origins": ["http://judging.example.org"]},
        {"cors_origins": ["https://judging.example.org/"]},
    ],
)
def test_production_config_rejects_unsafe_values(overrides):
    with pytest.raises(ValidationError):
        production_settings(**overrides)
