"""What the rest of the app knows about an LLM. No provider SDK is imported here."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal, Protocol

from fastapi import Depends, Request


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    messages: list[ChatMessage]
    effort: Literal["low", "medium", "high", "xhigh", "max"]
    max_tokens: int


@dataclass(frozen=True)
class LLMStarted:
    """The model began to work. Sent again if another model takes over after a refusal."""

    model: str
    input_tokens: int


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
    input_tokens: int
    output_tokens: int
    # Every attempt, in dollars. None when the price of some model is unknown.
    cost_usd: Decimal | None


LLMEvent = LLMStarted | TextDelta | LLMResponse


class LLMClient(Protocol):
    def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        """Yield the answer while it is written. LLMResponse is always the last event.

        Closing the generator closes the connection to the provider.
        """
        ...


class LLMError(Exception):
    """Base of every failure to get an answer. A refusal is an answer, not an error."""


class LLMNotConfiguredError(LLMError):
    """There is no API key."""


class LLMUnavailableError(LLMError):
    """Temporary: overload or rate limit. Trying again later can work."""


class LLMUnreachableError(LLMUnavailableError):
    """The network failed, on our side or on the way. The provider may be fine."""


class LLMRejectedError(LLMError):
    """Permanent until someone fixes it: invalid key, no credits or invalid request."""


class UnconfiguredLLM:
    """Used when there is no API key, so everything else in the app still works."""

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        raise LLMNotConfiguredError
        yield  # makes this function a generator, like the real one


def get_llm(request: Request) -> LLMClient:
    llm: LLMClient = request.app.state.llm
    return llm


LLMDep = Annotated[LLMClient, Depends(get_llm)]
