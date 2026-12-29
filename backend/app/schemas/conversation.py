from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.schemas.agent import SafeText
from app.schemas.tool import ToolOutcome

# Travels as text, because a JavaScript number would lose precision. Always eight digits:
# the default would write very small costs as 5.6E-7.
Money = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.8f}", return_type=str)]


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: SafeText = Field(pattern=r"\S", max_length=10_000)


class SourceResponse(BaseModel):
    """An excerpt that the answer cites. The text has its number between double brackets."""

    number: int
    # The document may not exist anymore
    document_id: UUID
    document_name: str
    text: str
    headings: list[str]
    first_page: int | None
    last_page: int | None


class ToolCallResponse(BaseModel):
    """A call that the agent made before answering. The address and the token are not here."""

    # The tool may not exist anymore
    name: str
    arguments: dict[str, Any]
    outcome: ToolOutcome
    status: int | None
    # Only the beginning of what the model read
    text: str
    duration_ms: int


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Literal["user", "assistant"]
    text: str
    created_at: datetime
    # Only in the agent's messages
    outcome: Literal["complete", "truncated", "refused", "stopped"] | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Money | None
    latency_ms: int | None
    first_text_ms: int | None
    sources: list[SourceResponse]
    tool_calls: list[ToolCallResponse]


class TextEvent(BaseModel):
    text: str


class ToolEvent(BaseModel):
    name: str


class ErrorEvent(BaseModel):
    # The screen chooses its own words from the code; detail is for whoever reads the API
    code: Literal["unreachable", "unavailable", "rejected"]
    detail: str


class ConversationSummary(BaseModel):
    """List item: enough to recognize the conversation, without its messages."""

    id: UUID
    agent_id: UUID
    agent_name: str
    agent_version: int
    # Start of the first question
    title: str
    message_count: int
    last_message_at: datetime


class ConversationResponse(BaseModel):
    id: UUID
    agent_id: UUID
    agent_version: int
    # Of that version: tells the screen which key this conversation needs
    model: str
    welcome_message: str
    created_at: datetime
    messages: list[MessageResponse]
