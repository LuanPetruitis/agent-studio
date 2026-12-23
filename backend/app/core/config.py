from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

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
    # only this machine by default; the container sets 0.0.0.0 to accept outside traffic
    backend_host: str = "127.0.0.1"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    # NoDecode: lists are read as JSON by default, but we use a comma-separated value
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # required on purpose: there is no safe default for a connection string
    database_url: PostgresDsn = Field(repr=False)
    # optional: without it everything works except talking to an agent
    anthropic_api_key: SecretStr | None = None

    @field_validator("anthropic_api_key", mode="after")
    @classmethod
    def empty_key_means_no_key(cls, value: SecretStr | None) -> SecretStr | None:
        """Docker compose passes an empty string when the variable is not in .env."""
        return value if value and value.get_secret_value().strip() else None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Turn "http://a, http://b/" into a list. Browsers send origins without a final slash."""
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded and validated only once per process."""
    return Settings()
