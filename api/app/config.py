from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_version: str = "0.1.0"
    public_base_url: str = "http://localhost:8080"
    cors_allowed_origins: str = "http://localhost:8080"

    # Server-side Supabase & Auth secrets (never returned to clients)
    supabase_url: str = "http://supabase-kong:8000"
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_storage_bucket_assets: str = "job-assets"
    supabase_storage_bucket_outputs: str = "job-outputs"
    signed_url_ttl_seconds: int = Field(default=300, ge=30, le=900)
    storage_backend: str = "supabase"  # "supabase" | "local" (tests/dev)
    local_storage_dir: str = "/tmp/edxso-storage"

    # Database
    database_url: str = "postgresql+asyncpg://app_api:changeme@postgres:5432/postgres"
    database_sync_url: str = ""

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"

    # Server-side job simulation & credit policy
    job_credit_cost: int = Field(default=10, ge=1)
    job_sim_min_seconds: float = Field(default=30.0, ge=0.0)
    job_sim_max_seconds: float = Field(default=90.0, ge=0.0)
    job_sim_failure_rate: float = Field(default=0.15, ge=0.0, le=1.0)
    job_stale_queued_seconds: int = Field(default=120, ge=1)
    job_stale_running_seconds: int = Field(default=180, ge=1)
    job_max_retries: int = Field(default=2, ge=0, le=5)
    job_soft_time_limit_seconds: int = Field(default=120, ge=5)
    job_hard_time_limit_seconds: int = Field(default=150, ge=10)
    worker_heartbeat_ttl_seconds: int = Field(default=45, ge=5)
    outbox_poll_interval_seconds: int = Field(default=5, ge=1)
    reconciler_interval_seconds: int = Field(default=30, ge=5)

    # Upload limits
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)

    # Rate limits
    rate_limit_generate_per_min_user: int = Field(default=5, ge=1)
    rate_limit_generate_per_min_ip: int = Field(default=15, ge=1)
    rate_limit_api_per_min_ip: int = Field(default=120, ge=1)
    rate_limit_demo_catalog_per_min_ip: int = Field(default=30, ge=1)

    # Cloudflare Turnstile
    turnstile_enabled: bool = False
    turnstile_secret_key: str = ""
    turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

    # SSE polling interval inside stream generator
    sse_poll_interval_seconds: float = Field(default=1.0, ge=0.05)
    sse_max_duration_seconds: float = Field(default=180.0, ge=1.0)

    # Internal metrics protection (never publicly proxied)
    metrics_enabled: bool = True

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def resolved_sync_database_url(self) -> str:
        if self.database_sync_url:
            return self.database_sync_url
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
