from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_async_database_url(url: str) -> str:
    """Convert provider-standard PostgreSQL URLs to SQLAlchemy's asyncpg form."""
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


def migration_database_url(runtime_url: str, migration_url: str | None = None) -> str:
    """Use the dedicated migration credential when supplied, otherwise runtime."""
    return normalize_async_database_url(migration_url or runtime_url)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="APP_", extra="ignore", env_ignore_empty=True)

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
    bootstrap_admin_email: str | None = None
    bootstrap_admin_name: str | None = None
    bootstrap_admin_password: SecretStr | None = None

    @model_validator(mode="after")
    def production_requirements(self):
        bootstrap = (self.bootstrap_admin_email, self.bootstrap_admin_name, self.bootstrap_admin_password)
        if any(value is not None for value in bootstrap) and not all(value is not None for value in bootstrap):
            raise ValueError("Initial admin bootstrap requires APP_BOOTSTRAP_ADMIN_EMAIL, APP_BOOTSTRAP_ADMIN_NAME, and APP_BOOTSTRAP_ADMIN_PASSWORD together")
        if all(value is not None for value in bootstrap):
            password = self.bootstrap_admin_password.get_secret_value()
            if (
                len(password) < 16
                or not any(c.islower() for c in password)
                or not any(c.isupper() for c in password)
                or not any(c.isdigit() for c in password)
                or not any(not c.isalnum() for c in password)
            ):
                raise ValueError("Initial admin bootstrap password must be 16+ characters with uppercase, lowercase, a digit, and a symbol")
            if not self.bootstrap_admin_email.strip() or not self.bootstrap_admin_name.strip():
                raise ValueError("Initial admin bootstrap email and name cannot be blank")
        if self.environment.casefold() == "production":
            if not self.cookie_secure or not self.require_admin_mfa:
                raise ValueError("Production requires secure cookies and APP_REQUIRE_ADMIN_MFA=true")
            session_secret = self.session_secret.get_secret_value()
            mfa_secret = self.mfa_encryption_secret.get_secret_value()
            if len(session_secret.encode("utf-8")) < 32 or len(mfa_secret.encode("utf-8")) < 32:
                raise ValueError("Production session and MFA encryption secrets must each contain at least 32 bytes")
            if session_secret == mfa_secret:
                raise ValueError("Production session and MFA encryption secrets must be different")
            default_markers = ("change-this", "change-before", "local-development-secret", "local-mfa-key")
            if any(
                marker in session_secret.casefold() or marker in mfa_secret.casefold()
                for marker in default_markers
            ):
                raise ValueError("Production session and MFA encryption secrets must be generated secrets, not defaults")

            try:
                database = urlsplit(normalize_async_database_url(self.database_url))
                _ = database.port
            except ValueError as exc:
                raise ValueError("Production APP_DATABASE_URL must be a valid PostgreSQL URL") from exc
            if (
                database.scheme != "postgresql+asyncpg"
                or not database.hostname
                or database.hostname.casefold() in {"localhost", "127.0.0.1"}
                or not database.path.strip("/")
                or not database.username
                or not database.password
            ):
                raise ValueError("Production APP_DATABASE_URL must use a remote PostgreSQL host, database, and restricted runtime credentials")

            if not self.cors_origins:
                raise ValueError("Production APP_CORS_ORIGINS must list the exact HTTPS frontend origin")
            for origin in self.cors_origins:
                try:
                    parsed_origin = urlsplit(origin)
                    _ = parsed_origin.port
                except ValueError as exc:
                    raise ValueError("Production APP_CORS_ORIGINS contains an invalid origin") from exc
                if (
                    parsed_origin.scheme != "https"
                    or not parsed_origin.hostname
                    or parsed_origin.username
                    or parsed_origin.password
                    or parsed_origin.path
                    or parsed_origin.query
                    or parsed_origin.fragment
                    or "*" in origin
                ):
                    raise ValueError("Production APP_CORS_ORIGINS must contain exact HTTPS origins without wildcards or paths")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
