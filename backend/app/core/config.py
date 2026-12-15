"""Application settings, loaded from environment variables (see .env.example)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://civicpulse:civicpulse@localhost:5433/civicpulse"
    redis_url: str | None = "redis://localhost:6380/0"

    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # Management endpoints (ingestion triggers, uploads) require an API key.
    # A bootstrap admin token may be supplied via env; keys created with the CLI
    # are stored hashed in the api_keys table.
    admin_token: str | None = None

    # Public rate limit (requests per minute per client IP). 0 disables.
    rate_limit_per_minute: int = 240

    # Public site and search engines. SITE_URL is the canonical origin used in canonical links, sitemaps and JSON-LD.
    site_url: str = "https://indiq.co.in"
    # Built index.html, filled with per-page metadata by /api/v1/seo/render (inside Docker: the web container).
    seo_shell_url: str = "http://web/index.html"
    # Optional: Google Analytics 4 measurement id (G-XXXXXXX) and search-console verification tokens. Unset = disabled.
    ga4_measurement_id: str | None = None
    # Optional: Microsoft Clarity project id (heatmaps and session recordings). Unset = disabled. Never loaded on /admin or /settings.
    clarity_project_id: str | None = None
    google_site_verification: str | None = None
    bing_site_verification: str | None = None
    # Optional: OpenAI (ChatGPT) business profile verification token, emitted as <meta name="business-profile-verification">.
    business_profile_verification: str | None = None

    # Optional credentials for sources that need registration.
    data_gov_in_api_key: str | None = None

    # --- INDIQ Intelligence (AI analyst) and Report Studio ---
    # The Gemini key stays on the server; the browser never sees it. Without a key the AI endpoints answer 503
    # "ai_not_configured" and Report Studio builds data-only reports (no AI narrative).
    gemini_api_key: str | None = None
    # Any current Gemini model with function calling and structured output (see docs/ai.md). Overridable per deployment.
    gemini_model: str = "gemini-3.8-flash"
    gemini_timeout_seconds: float = 60.0
    gemini_max_retries: int = 3
    # Optional separate connection for AI tool queries, ideally a read-only Postgres role (see docs/ai.md).
    # Tool queries always run in READ ONLY transactions with a statement timeout, with or without this.
    ai_database_url: str | None = None
    ai_statement_timeout_ms: int = 8000
    ai_max_tool_steps: int = 8
    # Abuse and cost limits per browser (client id) and per IP address.
    ai_messages_per_hour: int = 30
    reports_per_day: int = 10
    # Generated PDFs: where they are written and how long they are kept.
    reports_dir: Path = BACKEND_DIR / "data" / "reports"
    report_retention_days: int = 30
    # Article images uploaded in the admin area (re-encoded to WebP), served at /api/v1/media/<name>.
    media_dir: Path = BACKEND_DIR / "data" / "media"

    # Ingestion settings
    data_cache_dir: Path = BACKEND_DIR / "data" / "cache"
    rainfall_years: str = "2015-2025"
    upload_max_bytes: int = 10 * 1024 * 1024
    http_timeout_seconds: float = 60.0
    scheduler_enabled: bool = True
    bootstrap_on_start: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_model)

    @property
    def rainfall_year_range(self) -> list[int]:
        start, _, end = self.rainfall_years.partition("-")
        first, last = int(start), int(end or start)
        if first > last or first < 1901:
            raise ValueError("RAINFALL_YEARS must look like 2015-2025 (from 1901 onward)")
        return list(range(first, last + 1))


@lru_cache
def get_settings() -> Settings:
    return Settings()
