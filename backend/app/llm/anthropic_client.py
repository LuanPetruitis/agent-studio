"""The only module that knows the Anthropic SDK."""

import logging

from anthropic import (
    APIConnectionError,
    APIStatusError,
    AsyncAnthropic,
    EnforcedSpendLimitReachedError,
    omit,
)
from anthropic.types.beta import BetaMessageParam

from app.llm.base import (
    ChatMessage,
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMUnavailableError,
    Outcome,
)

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


class AnthropicLLM:
    def __init__(self, client: AsyncAnthropic) -> None:
        self._client = client

    async def complete(self, request: LLMRequest) -> LLMResponse:
        has_fallback = request.model in MODELS_WITH_FALLBACK
        try:
            # Streaming even though we want the whole text: the SDK refuses long
            # responses without it, because an idle connection may be dropped
            async with self._client.beta.messages.stream(
                model=request.model,
                system=request.system,
                messages=[to_param(message) for message in request.messages],
                max_tokens=request.max_tokens,
                output_config={"effort": request.effort},
                fallbacks="default" if has_fallback else omit,
                betas=[FALLBACK_BETA] if has_fallback else omit,
            ) as stream:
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
            logger.warning("LLM connection failed: %s", type(exc).__name__)
            raise LLMUnavailableError from exc

        outcome = OUTCOMES.get(message.stop_reason, "complete")
        # The content also has reasoning blocks: keep only the text meant for the user.
        # A refusal may leave half a sentence behind, which must not be shown.
        text = "".join(block.text for block in message.content if block.type == "text")
        return LLMResponse(
            text="" if outcome == "refused" else text,
            outcome=outcome,
            model=message.model,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )


def create_anthropic_client(api_key: str) -> AsyncAnthropic:
    # The SDK already retries temporary failures twice, with increasing waits
    return AsyncAnthropic(api_key=api_key, timeout=READ_TIMEOUT_SECONDS)
