"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for FinPath API."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "dev"
    database_url: str = (
        "postgresql+asyncpg://finpath_app:finpath_app_dev_password@postgres:5432/finpath"
    )
    migration_database_url: str = (
        "postgresql+psycopg://finpath:finpath_dev_password@postgres:5432/finpath"
    )
    # RLS-bypassing owner connection used by batch jobs (Airflow snapshot builder,
    # dbt data-quality gate) that must read across every user's rows.
    batch_database_url: str = (
        "postgresql+asyncpg://finpath:finpath_dev_password@postgres:5432/finpath"
    )
    jwt_secret_key: str = "dev-only-change-me-before-production-minimum-32-bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Object storage (S3-compatible; RustFS locally). Tests default to in-memory storage.
    storage_backend: str = "auto"
    minio_endpoint: str = "http://objectstore:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "finpath"
    minio_region: str = "us-east-1"

    max_import_file_bytes: int = 10 * 1024 * 1024

    # Market data provider API keys (environment variables only — never in DB)
    alpha_vantage_api_key: str = ""
    coingecko_api_key: str | None = None
    exchange_rate_api_key: str | None = None
    twelve_data_api_key: str | None = None
    finnhub_api_key: str | None = None
    # AMFI publishes NAVs openly (no key); the feed is opt-in so refresh jobs
    # never download the full NAV file unless explicitly enabled.
    amfi_nav_enabled: bool = False

    # Market data refresh and retry settings
    market_data_refresh_interval_minutes: int = 60
    market_data_retry_max_attempts: int = 3
    market_data_retry_base_delay_seconds: float = 1.0
    market_data_request_timeout_seconds: float = 10.0
    market_data_stale_threshold_minutes: int = 240
    # Health checks must not consume a provider's limited free quota by default.
    market_data_provider_health_check_enabled: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
