from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="APP_", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+asyncpg://app:change-me@localhost:5432/hackathon"
    redis_url: str | None = None
    session_secret: SecretStr = SecretStr("local-development-secret-change-this-32-bytes")
    mfa_encryption_secret: SecretStr = SecretStr("local-mfa-key-change-before-deployment-32")
    session_cookie: str = "hackathon_session"
    cookie_domain: str | None = None
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    session_idle_minutes: int = Field(default=30, ge=5, le=1440)
    session_absolute_hours: int = Field(default=12, ge=1, le=168)
    temporary_credential_hours: int = Field(default=24, ge=1, le=168)
    cors_origins: list[str] = ["http://localhost:3000"]
    csrf_header: str = "X-CSRF-Token"
    login_rate_limit: int = 10
    max_upload_mb: int = 10
    require_admin_mfa: bool = False

    @model_validator(mode="after")
    def production_requirements(self):
        if self.environment == "production":
            if not self.cookie_secure or not self.require_admin_mfa:
                raise ValueError("Production requires secure cookies and APP_REQUIRE_ADMIN_MFA=true")
            if "change-this" in self.session_secret.get_secret_value() or "change-before" in self.mfa_encryption_secret.get_secret_value():
                raise ValueError("Production session and MFA encryption secrets must be replaced")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
