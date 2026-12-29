import re
from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

from app.models.tool import AuthKind
from app.schemas.agent import Name, reject_null_character

ParameterType = Literal["string", "integer", "number", "boolean", "date"]
ToolOutcome = Literal[
    "ok",
    "api_error",  # it answered, with a status of 400 or more
    "invalid_arguments",
    "blocked",
    "redirected",
    "not_text",
    "timeout",
    "unreachable",
]

# They decide where the request goes or where it ends: a token never belongs in them
FORBIDDEN_HEADERS = {"host", "connection", "content-length", "transfer-encoding"}

PLACE = re.compile(r"\{([^{}]*)\}")
# Segments of letters that need no encoding, or of places for parameters
PATH = r"^(/([A-Za-z0-9._~!$&'()*+,;=:@%-]|\{[A-Za-z0-9_.-]+\})*)+$"

Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(reject_null_character),
]


class IntegrationSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    base_url: str = Field(max_length=500)
    auth_kind: AuthKind
    auth_name: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,100}$")
    # When editing, without it the saved one stays
    token: SecretStr | None = None

    @model_validator(mode="after")
    def check_auth(self) -> Self:
        if (self.auth_kind in ("header", "query")) != (self.auth_name is not None):
            raise ValueError("auth_name is for the header and query kinds, which need it")
        if self.auth_kind == "header" and str(self.auth_name).lower() in FORBIDDEN_HEADERS:
            raise ValueError("this header cannot carry a token")
        if self.auth_kind == "none" and self.token is not None:
            raise ValueError("there is no use for a token without authentication")
        return self


class IntegrationResponse(BaseModel):
    """There is no field for the token: once saved, it never leaves the backend."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    base_url: str
    auth_kind: AuthKind
    auth_name: str | None
    token_last_four: str | None
    created_at: datetime


class ToolParameter(BaseModel):
    """A value that the model fills in."""

    model_config = ConfigDict(extra="forbid")

    # The rule of the AI providers for the name of a field
    name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,64}$")
    description: Description = Field(max_length=500)
    type: ParameterType
    location: Literal["path", "query"]
    required: bool
    # The only accepted values, if there is a list of them
    choices: list[Annotated[Description, Field(max_length=100)]] | None = Field(
        default=None, min_length=1, max_length=50
    )

    @model_validator(mode="after")
    def check_rules(self) -> Self:
        if self.location == "path" and not self.required:
            raise ValueError("a parameter in the path is always required")
        if self.choices is not None:
            if self.type != "string":
                raise ValueError("only a string can have choices")
            if len(set(self.choices)) != len(self.choices):
                raise ValueError("the choices are repeated")
        return self


class ToolSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    integration_id: UUID
    # Accepted by the three AI providers
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    description: Description = Field(max_length=2_000)
    # Only reading, until the agent can ask the person to confirm
    method: Literal["GET"] = "GET"
    path: str = Field(max_length=500, pattern=PATH)
    parameters: list[ToolParameter] = Field(max_length=20)
    enabled: bool = True

    @model_validator(mode="after")
    def check_places(self) -> Self:
        names = [parameter.name for parameter in self.parameters]
        if len(set(names)) != len(names):
            raise ValueError("two parameters have the same name")
        places = PLACE.findall(self.path)
        in_path = [item.name for item in self.parameters if item.location == "path"]
        if sorted(places) != sorted(in_path):
            raise ValueError("the places in the path do not match the parameters")
        if any(segment in (".", "..") for segment in self.path.split("/")):
            raise ValueError("the path cannot go back")
        return self


class ToolDefinition(BaseModel):
    """All that the model knows about a tool. The address and the token are not here."""

    name: str
    description: str
    input_schema: dict[str, Any]


class ToolResponse(BaseModel):
    id: UUID
    integration_id: UUID
    name: str
    description: str
    method: Literal["GET"]
    path: str
    parameters: list[ToolParameter]
    enabled: bool
    created_at: datetime
    definition: ToolDefinition


class ToolTest(BaseModel):
    """The values that the model would fill in."""

    model_config = ConfigDict(extra="forbid")

    arguments: dict[str, Any] = Field(default_factory=dict, max_length=50)


class ToolResult(BaseModel):
    """What came from a call. The text is for the model to read, also when it failed."""

    outcome: ToolOutcome
    # Of the API. None when it did not answer
    status: int | None
    text: str
    truncated: bool = False
    duration_ms: int = 0
