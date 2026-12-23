from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(str.lower)]


def reject_broken_text(value: SecretStr) -> SecretStr:
    """JSON can carry half of a character, which cannot become bytes to be hashed."""
    try:
        value.get_secret_value().encode()
    except UnicodeEncodeError:
        # from None: the original error carries the password
        raise ValueError("must be valid text") from None
    return value


Password = Annotated[SecretStr, AfterValidator(reject_broken_text)]


class SignUp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    # Length protects more than mandatory symbols. The maximum keeps the hash cheap to refuse.
    password: Password = Field(min_length=12, max_length=128)


class Login(BaseModel):
    """No minimum here: the rule may change, and old passwords must still work."""

    model_config = ConfigDict(extra="forbid")

    email: Email
    password: Password = Field(max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    created_at: datetime
