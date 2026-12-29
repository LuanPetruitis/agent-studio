"""What the rest of the app knows about an LLM. No provider SDK is imported here."""

import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

from app.schemas.tool import ToolDefinition


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class ToolCall:
    """What the model asks us to run. The id links it to its answer."""

    id: str
    name: str
    arguments: dict[str, Any]


def parse_arguments(text: str) -> dict[str, Any]:
    """Read the arguments that a model wrote as JSON text. It never fails: the model may."""
    if not text.strip():
        return {}  # a tool without parameters
    try:
        value = json.loads(text)
        # Python reads more than it can send: infinity, or half of an emoji
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError):
        value = None
    # No tool has this parameter, so the call is refused and the model is told why
    return value if isinstance(value, dict) else {"not_a_json_object": text[:200]}


@dataclass(frozen=True)
class ToolAnswer:
    call_id: str
    text: str
    failed: bool


@dataclass(frozen=True)
class ToolRound:
    """One turn of the model that asked for tools, and what we answered."""

    # In the format of the provider, with encrypted reasoning: only its adapter may open it
    turn: Any
    answers: list[ToolAnswer]


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    messages: list[ChatMessage]
    effort: Literal["low", "medium", "high", "xhigh", "max"]
    max_tokens: int
    tools: list[ToolDefinition] = field(default_factory=list)
    # What already happened in this answer, after the last message
    rounds: list[ToolRound] = field(default_factory=list)
    may_call_tools: bool = True


@dataclass(frozen=True)
class LLMStarted:
    """The model began to work. Sent again if another model takes over after a refusal."""

    model: str
    # None when the provider counts them only at the end
    input_tokens: int | None


@dataclass(frozen=True)
class TextDelta:
    """The next piece of the answer."""

    text: str


Outcome = Literal["complete", "truncated", "refused"]


@dataclass(frozen=True)
class LLMResponse:
    """The finished answer. Its text replaces the pieces: a refusal discards them."""

    text: str
    outcome: Outcome
    # May differ from the requested one, when another model answered after a refusal
    model: str
    # None only in a refusal: some providers block the message without counting anything
    input_tokens: int | None
    output_tokens: int | None
    # Every attempt, in dollars. None when the price of some model is unknown.
    cost_usd: Decimal | None
    # Not empty: the answer is not finished, the model is waiting for these
    calls: list[ToolCall] = field(default_factory=list)
    # To send back in a ToolRound
    turn: Any = field(default=None, compare=False, repr=False)


LLMEvent = LLMStarted | TextDelta | LLMResponse


class LLMClient(Protocol):
    def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        """Yield the answer while it is written. LLMResponse is always the last event.

        Closing the generator closes the connection to the provider.
        """
        ...


class LLMError(Exception):
    """Base of every failure to get an answer. A refusal is an answer, not an error."""


class LLMUnavailableError(LLMError):
    """Temporary: overload or rate limit. Trying again later can work."""


class LLMUnreachableError(LLMUnavailableError):
    """The network failed, on our side or on the way. The provider may be fine."""


class LLMRejectedError(LLMError):
    """Permanent until someone fixes it: invalid key, no credits or invalid request."""


def describe_causes(error: BaseException) -> str:
    """List the chain of errors: SDKs say only "Connection error", the reason is below it."""
    causes: list[str] = []
    current: BaseException | None = error
    while current is not None and len(causes) < 6:
        causes.append(f"{type(current).__name__}({current})")
        current = current.__cause__ or current.__context__
    return " <- ".join(causes)
