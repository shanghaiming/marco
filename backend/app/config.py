"""Application settings loaded from environment."""
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings come from environment variables (or .env file)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(..., description="SQLAlchemy database URL")

    # Redis
    redis_url: str = Field(..., description="Redis URL for Celery broker")

    # Auth
    jwt_secret: str = Field(..., min_length=32, description="JWT signing secret")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30  # short-lived access tokens; use refresh token to renew
    jwt_refresh_expire_days: int = 30
    admin_username: str = Field(..., description="Admin username")
    admin_password: str = Field(..., description="Admin password (plaintext; compared via compare_digest)")

    # Rate limiting (per-IP login brute-force protection)
    login_rate_limit: str = Field(
        default="10/minute",
        description="Per-IP rate limit on POST /api/auth/login, e.g. '10/minute'",
    )
    refresh_rate_limit: str = Field(
        default="30/minute",
        description="Per-IP rate limit on POST /api/auth/refresh, e.g. '30/minute'",
    )
    trusted_proxies: str = Field(
        default="127.0.0.1,::1",
        description=(
            "Comma-separated list of trusted reverse-proxy IPs allowed to "
            "set X-Forwarded-For. Empty means XFF is never trusted."
        ),
    )

    @property
    def trusted_proxies_list(self) -> frozenset[str]:
        return frozenset(o.strip() for o in self.trusted_proxies.split(",") if o.strip())

    # Source API keys
    fred_api_key: str = Field(default="", description="FRED API key (optional)")

    # Ingestion
    default_history_years: int = Field(default=10, ge=1, le=100)

    # Email reports (SMTP). All fields optional — reports disabled when smtp_host
    # or report_recipients are unset.
    smtp_host: str = Field(default="", description="SMTP server hostname")
    smtp_port: int = Field(default=587, description="SMTP server port (587 for STARTTLS, 465 for SSL)")
    smtp_user: str = Field(default="", description="SMTP username")
    smtp_password: str = Field(default="", description="SMTP password")
    smtp_from: str = Field(default="", description="From: address for outgoing reports")
    smtp_use_tls: bool = Field(default=True, description="Use STARTTLS")
    report_recipients: str = Field(
        default="",
        description="Comma-separated recipient email addresses for daily/weekly reports",
    )
    report_base_url: str = Field(
        default="",
        description="Base URL of the frontend for links inside reports (e.g. http://localhost:5180)",
    )

    @property
    def report_recipients_list(self) -> list[str]:
        return [r.strip() for r in self.report_recipients.split(",") if r.strip()]

    @property
    def reports_enabled(self) -> bool:
        """Reports can be sent only when SMTP host and recipients are both configured."""
        return bool(self.smtp_host and self.report_recipients_list)

    # CORS (comma-separated)
    cors_origins: str = Field(
        default="http://localhost:5180,http://localhost:3000",
        description="Comma-separated CORS allowed origins",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @field_validator("admin_password")
    @classmethod
    def _nonempty_password(cls, v: str) -> str:
        if not v:
            raise ValueError("admin_password must not be empty")
        return v


_settings_cache: Settings | None = None


def get_settings() -> Settings:
    """Cached factory (singleton per process)."""
    global _settings_cache
    if _settings_cache is None:
        _settings_cache = Settings()
    return _settings_cache


def reset_settings_cache() -> None:
    """Test helper to force re-read of env vars."""
    global _settings_cache
    _settings_cache = None
