from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]


class SignUp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    # Length protects more than mandatory symbols. The maximum keeps the hash cheap to refuse.
    password: SecretStr = Field(min_length=12, max_length=128)


class Login(BaseModel):
    """No minimum here: the rule may change, and old passwords must still work."""

    model_config = ConfigDict(extra="forbid")

    email: Email
    password: SecretStr = Field(max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    created_at: datetime
