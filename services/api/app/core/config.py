from functools import lru_cache
from uuid import UUID

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-based application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "kureator-api"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/kureator"
    storage_root: str = "./storage"
    max_upload_size_bytes: int = 524_288_000  # 500 MiB default

    ffprobe_path: str = "ffprobe"
    ffprobe_timeout_seconds: int = 30

    # Temporary development-only identity (disabled by default; never valid outside development)
    allow_dev_identity: bool = False
    dev_workspace_id: UUID | None = None
    dev_user_id: UUID | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("dev_workspace_id", "dev_user_id", mode="before")
    @classmethod
    def empty_str_to_none(cls, value: str | UUID | None) -> str | UUID | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
