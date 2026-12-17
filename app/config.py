"""Application configuration for Island Trails AI."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Load application settings from environment variables."""

    app_name: str = "Island Trails AI"

    app_version: str = "0.1.0"

    search_top_k: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    groq_api_key: str = ""

    groq_model: str = "openai/gpt-oss-20b"

    # Local developer telemetry. Can be disabled in .env or the process environment.
    observability_enabled: bool = True
    observability_port: int = Field(default=9464, ge=1, le=65535)

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache the application settings."""

    return Settings()