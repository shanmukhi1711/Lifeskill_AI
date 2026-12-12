"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for LIFESKILL AI."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LIFESKILL AI"
    app_version: str = "0.3.0"
    environment: str = Field(default="development")
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default="sqlite+aiosqlite:///./lifeskill_dev.db"
    )
    database_admin_url: str = Field(
        default="postgresql+asyncpg://postgres:lifeskill_dev_super@localhost:5432/lifeskill_ai"
    )

    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32chars"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120

    cors_origins: list[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    gemini_api_key: str | None = Field(default=None)
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
