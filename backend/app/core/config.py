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
    google_site_verification: str | None = None
    bing_site_verification: str | None = None

    # Optional credentials for sources that need registration.
    data_gov_in_api_key: str | None = None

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
    def rainfall_year_range(self) -> list[int]:
        start, _, end = self.rainfall_years.partition("-")
        first, last = int(start), int(end or start)
        if first > last or first < 1901:
            raise ValueError("RAINFALL_YEARS must look like 2015-2025 (from 1901 onward)")
        return list(range(first, last + 1))


@lru_cache
def get_settings() -> Settings:
    return Settings()
