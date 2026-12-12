"""Application configuration (environment-driven, no committed secrets)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://imove:imove@localhost:5432/imove"
    # Optional Unix socket host for Cloud SQL (e.g. /cloudsql/PROJECT:REGION:INSTANCE).
    # When set, it overrides the host in database_url (Cloud Run + Cloud SQL pattern).
    db_host: str = ""

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        """Accept `postgres://` / `postgresql://` from managed providers (Neon,
        Render, Railway, Cloud SQL) and rewrite to the asyncpg driver scheme."""
        if isinstance(value, str) and "://" in value:
            scheme, rest = value.split("://", 1)
            if scheme in ("postgres", "postgresql"):
                return f"postgresql+asyncpg://{rest}"
        return value

    # Object storage
    object_store_endpoint: str = "http://localhost:9000"
    object_store_access_key: str = "imove"
    object_store_secret_key: str = "imove-secret"
    object_store_bucket: str = "imove"
    object_store_region: str = "us-east-1"

    # Sessions
    session_ttl_seconds: int = 86400

    # Desktop bridge shared secret (empty = desktop control disabled)
    desktop_bridge_token: str = ""

    # Agent runtime
    llm_provider: str = ""
    llm_model: str = ""
    llm_api_key: str = ""

    # Budget (minor units)
    default_mission_budget_minor: int = 500

    # Worker
    worker_lease_seconds: int = 60

    # CORS
    cors_origins: str = "http://localhost:5173"

    # Backend
    backend_port: int = 8000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
