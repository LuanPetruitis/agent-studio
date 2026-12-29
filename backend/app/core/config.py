import base64
import binascii
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import Field, PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> parents[3] is the repository root
ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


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
    # Encrypts the users' API keys: 32 bytes in base64. To replace it, put the new one first and
    # keep the old one after a comma, so what is already saved can still be read
    vault_keys: SecretStr | None = None

    # The fictional inn of demo-apis/. Inside docker compose it has another address
    demo_api_url: str = "http://localhost:8200"

    # Where "today" is, for the agents. One for the whole installation, for now
    timezone: ZoneInfo = ZoneInfo("America/Sao_Paulo")

    # Where scripts/download_model.py saved the files
    embedding_model_dir: Path = BACKEND_DIR / ".models" / "bge-m3"

    @property
    def demo_api_origin(self) -> str | None:
        """The only address inside our own network that agents may call, and never in production."""
        return self.demo_api_url.rstrip("/") if self.environment == "development" else None

    @property
    def master_keys(self) -> list[bytes]:
        """The decoded VAULT_KEYS. The first one encrypts; all of them decrypt."""
        text = self.vault_keys.get_secret_value() if self.vault_keys else ""
        return [base64.b64decode(key, validate=True) for key in text.split(",") if key]

    @field_validator("vault_keys", mode="after")
    @classmethod
    def check_vault_keys(cls, value: SecretStr | None) -> SecretStr | None:
        """Fail when the app starts, not when the first user saves a key."""
        if value is None or not value.get_secret_value().strip():
            return None
        keys = [key.strip() for key in value.get_secret_value().split(",")]
        for key in keys:
            try:
                size = len(base64.b64decode(key, validate=True))
            except binascii.Error:
                size = 0
            if size != 32:
                raise ValueError("each key must be 32 random bytes in base64")
        return SecretStr(",".join(keys))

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
