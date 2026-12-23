from datetime import datetime

from pydantic import BaseModel, ConfigDict, SecretStr

from app.models.provider_key import Provider


class ProviderKeySave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: SecretStr


class ProviderKeyResponse(BaseModel):
    """There is no field for the key: once saved, it never leaves the backend."""

    model_config = ConfigDict(from_attributes=True)

    provider: Provider
    last_four: str
    saved_at: datetime
