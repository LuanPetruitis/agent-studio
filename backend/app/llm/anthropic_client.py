"""The only module that knows the Anthropic SDK."""

import logging
from collections.abc import AsyncGenerator
from decimal import Decimal

from anthropic import (
    APIConnectionError,
    APIStatusError,
    AsyncAnthropic,
    EnforcedSpendLimitReachedError,
    omit,
)
from anthropic.types.beta import BetaMessageParam, BetaUsage

from app.llm.base import (
    ChatMessage,
    LLMEvent,
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    LLMUnavailableError,
    LLMUnreachableError,
    Outcome,
    TextDelta,
)
from app.llm.pricing import token_cost

logger = logging.getLogger(__name__)

# Longest silence accepted between two pieces of the response, not the total time
READ_TIMEOUT_SECONDS = 60.0

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# After a refusal, the API itself retries on another model. Haiku does not support it.
MODELS_WITH_FALLBACK = {"claude-opus-5-6", "claude-sonnet-5-6"}

OUTCOMES: dict[str | None, Outcome] = {
    "refusal": "refused",
    "max_tokens": "truncated",
    "model_context_window_exceeded": "truncated",
}

# Repeating the same request would fail again
PERMANENT_STATUS = {400, 401, 402, 403, 404, 413, 422}


def to_param(message: ChatMessage) -> BetaMessageParam:
    # two branches because the SDK has one type per role
    if message.role == "user":
        return {"role": "user", "content": message.text}
    return {"role": "assistant", "content": message.text}


def describe_causes(error: BaseException) -> str:
    """List the chain of errors: the SDK says only "Connection error", the reason is below it."""
    causes: list[str] = []
    current: BaseException | None = error
    while current is not None and len(causes) < 6:
        causes.append(f"{type(current).__name__}({current})")
        current = current.__cause__ or current.__context__
    return " <- ".join(causes)


def total_cost(model: str, usage: BetaUsage) -> Decimal | None:
    """Add up every attempt, each at the price of its own model.

    The main numbers of `usage` describe only the attempt that produced the answer. Some
    refused attempts are free, so the result may be a little above the bill, never below.
    """
    attempts = [
        (attempt.model or model, attempt.input_tokens, attempt.output_tokens)
        for attempt in usage.iterations or []
        if attempt.type in ("message", "fallback_message")
    ]
    costs = [
        token_cost(*attempt)
        for attempt in attempts or [(model, usage.input_tokens, usage.output_tokens)]
    ]
    known = [cost for cost in costs if cost is not None]
    return sum(known, Decimal(0)) if len(known) == len(costs) else None


class AnthropicLLM:
    def __init__(self, client: AsyncAnthropic) -> None:
        self._client = client

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        has_fallback = request.model in MODELS_WITH_FALLBACK
        try:
            async with self._client.beta.messages.stream(
                model=request.model,
                system=request.system,
                messages=[to_param(message) for message in request.messages],
                max_tokens=request.max_tokens,
                output_config={"effort": request.effort},
                fallbacks="default" if has_fallback else omit,
                betas=[FALLBACK_BETA] if has_fallback else omit,
            ) as stream:
                async for event in stream:
                    if event.type == "message_start":
                        usage = event.message.usage
                        yield LLMStarted(event.message.model, usage.input_tokens)
                    elif event.type == "content_block_start":
                        if event.content_block.type == "fallback":
                            usage = stream.current_message_snapshot.usage
                            yield LLMStarted(event.content_block.to.model, usage.input_tokens)
                    elif event.type == "text":
                        # Only the answer: the reasoning arrives in other events
                        yield TextDelta(event.text)
                message = await stream.get_final_message()
        except APIStatusError as exc:
            # Message content is never logged, only what is needed to investigate
            logger.error(
                "LLM request failed: status=%s request_id=%s error=%s",
                exc.status_code,
                exc.request_id,
                exc.message,
            )
            if exc.status_code in PERMANENT_STATUS or isinstance(
                exc, EnforcedSpendLimitReachedError
            ):
                raise LLMRejectedError from exc
            raise LLMUnavailableError from exc
        except APIConnectionError as exc:
            # Also covers a connection that drops in the middle of the response
            logger.warning("LLM connection failed: %s", describe_causes(exc))
            raise LLMUnreachableError from exc

        if message.stop_reason is None:
            # The connection was closed politely, but before the end of the answer
            logger.warning("LLM stream ended without a stop reason")
            raise LLMUnavailableError

        outcome = OUTCOMES.get(message.stop_reason, "complete")
        # The content also has reasoning blocks: keep only the text meant for the user.
        # A refusal may leave half a sentence behind, which must not be shown.
        text = "".join(block.text for block in message.content if block.type == "text")
        yield LLMResponse(
            text="" if outcome == "refused" else text,
            outcome=outcome,
            model=message.model,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            cost_usd=total_cost(message.model, message.usage),
        )


def create_anthropic_client(api_key: str) -> AsyncAnthropic:
    # The SDK already retries temporary failures twice, with increasing waits
    return AsyncAnthropic(api_key=api_key, timeout=READ_TIMEOUT_SECONDS)
