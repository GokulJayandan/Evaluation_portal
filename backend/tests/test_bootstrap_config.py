import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings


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
