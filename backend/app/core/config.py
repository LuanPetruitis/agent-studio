from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the repository root
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings, read from environment variables and the root .env file."""

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        # .env is shared with docker compose and the frontend
        extra="ignore",
        # keep secrets such as the database password out of error messages
        hide_input_in_errors=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    # required on purpose: there is no safe default for a connection string
    database_url: PostgresDsn = Field(repr=False)


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded and validated only once per process."""
    return Settings()
