"""What the rest of the app knows about an LLM. No provider SDK is imported here."""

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


Outcome = Literal["complete", "truncated", "refused"]


@dataclass(frozen=True)
class LLMResponse:
    text: str
    outcome: Outcome
    # May differ from the requested one, when another model answered after a refusal
    model: str
    input_tokens: int
    output_tokens: int
    # Every attempt, in dollars. None when the price of some model is unknown.
    cost_usd: Decimal | None


class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


class LLMError(Exception):
    """Base of every failure to get an answer. A refusal is an answer, not an error."""


class LLMNotConfiguredError(LLMError):
    """There is no API key."""


class LLMUnavailableError(LLMError):
    """Temporary: overload, rate limit or network. Trying again later can work."""


class LLMRejectedError(LLMError):
    """Permanent until someone fixes it: invalid key, no credits or invalid request."""


class UnconfiguredLLM:
    """Used when there is no API key, so everything else in the app still works."""

    async def complete(self, request: LLMRequest) -> LLMResponse:
        raise LLMNotConfiguredError


def get_llm(request: Request) -> LLMClient:
    llm: LLMClient = request.app.state.llm
    return llm


LLMDep = Annotated[LLMClient, Depends(get_llm)]
