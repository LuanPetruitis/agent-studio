from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

ModelId = Literal["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]
Effort = Literal["low", "medium", "high", "xhigh", "max"]


def reject_null_character(value: str) -> str:
    """Postgres cannot store it: answer 422 here instead of failing with 500 there."""
    if "\x00" in value:
        raise ValueError("must not contain null characters")
    return value


SafeText = Annotated[str, AfterValidator(reject_null_character)]
# Order matters: strip first, measure after. Otherwise "   " would count as three characters.
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    AfterValidator(reject_null_character),
]


class AgentConfig(BaseModel):
    """Everything that changes the agent's behavior. Each change creates a version."""

    # forbid: a misspelled field must be an error, not a silently ignored change
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    goal: SafeText = Field(max_length=2_000)
    tone: SafeText = Field(max_length=500)
    language: SafeText = Field(min_length=2, max_length=35)
    welcome_message: SafeText = Field(max_length=1_000)
    # \S: at least one visible character
    system_prompt: SafeText = Field(pattern=r"\S", max_length=50_000)
    model: ModelId
    effort: Effort
    # The model's reasoning also counts towards this limit
    max_tokens: int = Field(ge=1_024, le=64_000)


class NewAgentConfig(AgentConfig):
    """Same fields, with defaults. Only for creation: see AgentUpdate."""

    goal: SafeText = Field(default="", max_length=2_000)
    tone: SafeText = Field(default="", max_length=500)
    language: SafeText = Field(default="pt-BR", min_length=2, max_length=35)
    welcome_message: SafeText = Field(default="", max_length=1_000)
    model: ModelId = "claude-opus-5-6"
    effort: Effort = "medium"
    max_tokens: int = Field(default=16_000, ge=1_024, le=64_000)


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    config: NewAgentConfig


class AgentUpdate(BaseModel):
    """Full replacement. With defaults here, a forgotten field would be silently reset."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    config: AgentConfig
    # Version the user was looking at when they started editing
    base_version: int = Field(ge=1)


class AgentVersionResponse(BaseModel):
    id: UUID
    number: int
    created_at: datetime
    config: AgentConfig


class AgentResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    created_at: datetime
    archived_at: datetime | None
    current_version: AgentVersionResponse


class AgentSummary(BaseModel):
    """List item: no prompt, which can be long and is not shown there."""

    id: UUID
    name: str
    slug: str
    created_at: datetime
    archived_at: datetime | None
    model: str
    version: int
