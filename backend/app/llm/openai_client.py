"""The only module that knows the OpenAI SDK."""

import logging
from collections.abc import AsyncGenerator
from decimal import Decimal

import httpx2
from openai import APIConnectionError, APIError, APIStatusError, AsyncOpenAI, omit
from openai.types.responses import (
    EasyInputMessageParam,
    Response,
    ResponseInputParam,
    ResponseOutputItem,
)

from app.llm.base import (
    ChatMessage,
    LLMError,
    LLMEvent,
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    LLMUnavailableError,
    LLMUnreachableError,
    Outcome,
    TextDelta,
    ToolAnswer,
    ToolCall,
    describe_causes,
    parse_arguments,
)
from app.llm.pricing import token_cost

logger = logging.getLogger(__name__)

# Longest silence accepted. Longer than for Claude, which sends a signal while it thinks:
# here nothing arrives between the start and the first word.
TIMEOUT = httpx2.Timeout(300.0, connect=10.0)

# Repeating the same request would fail again
PERMANENT_STATUS = {400, 401, 402, 403, 404, 413, 422}

# They come with status 429, the same of "too fast", but waiting does not bring money back
NO_CREDIT_CODES = {
    "insufficient_quota",
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
}

# Failures reported inside the stream have a code instead of a status
TEMPORARY_CODES = {
    "server_error",
    "rate_limit_exceeded",
    "slow_down",
    "server_is_overloaded",
}


def to_param(message: ChatMessage) -> EasyInputMessageParam:
    if message.role == "user":
        return {"type": "message", "role": "user", "content": message.text}
    # The phase tells the model that this was a finished answer, not a progress note
    return {
        "type": "message",
        "role": "assistant",
        "content": message.text,
        "phase": "final_answer",
    }


def build_input(request: LLMRequest) -> ResponseInputParam:
    """The system prompt goes first, as a developer message.

    The API also has an `instructions` field, but it never gets the discount of the cache.
    """
    system: EasyInputMessageParam = {
        "type": "message",
        "role": "developer",
        "content": request.system,
    }
    items: ResponseInputParam = [system, *(to_param(message) for message in request.messages)]
    for tool_round in request.rounds:
        # Everything that the model wrote, with the encrypted reasoning and the progress notes
        items.extend(tool_round.turn)
        for answer in tool_round.answers:
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": answer.call_id,
                    "output": describe_answer(answer),
                }
            )
    return items


def describe_answer(answer: ToolAnswer) -> str:
    """OpenAI has no field for a failure, so the text must say it."""
    return f"[The call failed.]\n{answer.text}" if answer.failed else answer.text


def request_error(exc: APIError) -> LLMError:
    """Choose our error. The provider's message is never logged: it repeats part of the key."""
    status = exc.status_code if isinstance(exc, APIStatusError) else None
    request_id = exc.request_id if isinstance(exc, APIStatusError) else None
    logger.error(
        "LLM request failed: status=%s request_id=%s type=%s code=%s",
        status,
        request_id,
        exc.type,
        exc.code,
    )
    if exc.code in NO_CREDIT_CODES or exc.type == "insufficient_quota":
        return LLMRejectedError()
    if status is None:
        return stream_error(exc.code)
    return LLMRejectedError() if status in PERMANENT_STATUS else LLMUnavailableError()


def stream_error(code: str | None) -> LLMError:
    # Without a code nothing says that the request is wrong, so it is worth another try
    return LLMUnavailableError() if code is None or code in TEMPORARY_CODES else LLMRejectedError()


def read_text(response: Response) -> tuple[str, bool]:
    """Join the text meant for the user, and tell if the model refused to answer."""
    text = ""
    refused = False
    for item in response.output:
        # The output also has the reasoning and progress notes
        if item.type != "message" or item.phase == "commentary":
            continue
        for part in item.content:
            if part.type == "refusal":
                refused = True
            else:
                text += part.text
    return text, refused


def total_cost(response: Response) -> Decimal | None:
    usage = response.usage
    # The account may be set to a faster or a cheaper line, which has other prices
    if usage is None or response.service_tier not in (None, "default"):
        return None
    return token_cost(
        response.model,
        usage.input_tokens,
        usage.output_tokens,
        cached_tokens=usage.input_tokens_details.cached_tokens,
        cache_write_tokens=usage.input_tokens_details.cache_write_tokens,
    )


def to_response(response: Response, turn: list[ResponseOutputItem]) -> LLMResponse:
    if response.usage is None:
        logger.warning("LLM answer without the number of tokens")
        raise LLMUnavailableError
    text, refused = read_text(response)
    outcome: Outcome = "complete"
    if response.status == "incomplete":
        reason = response.incomplete_details.reason if response.incomplete_details else None
        outcome = "refused" if reason == "content_filter" else "truncated"
    if refused:
        outcome = "refused"
    return LLMResponse(
        # A refusal may leave half a sentence behind, which must not be shown
        text="" if outcome == "refused" else text,
        outcome=outcome,
        model=response.model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cost_usd=total_cost(response),
        # In an incomplete answer, the last call may be cut in the middle
        calls=[
            ToolCall(item.call_id, item.name, parse_arguments(item.arguments))
            for item in turn
            if item.type == "function_call"
        ]
        if outcome == "complete"
        else [],
        turn=turn,
    )


class OpenAILLM:
    def __init__(self, client: AsyncOpenAI) -> None:
        self._client = client

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        final: Response | None = None
        notes: set[str] = set()
        turn: dict[int, ResponseOutputItem] = {}
        try:
            async with await self._client.responses.create(
                model=request.model,
                input=build_input(request),
                reasoning={"effort": request.effort},
                max_output_tokens=request.max_tokens,
                tools=[
                    {
                        "type": "function",
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                        # Strict mode demands every parameter, even the optional ones. We check
                        # the values anyway before each call
                        "strict": False,
                    }
                    for tool in request.tools
                ]
                or omit,
                tool_choice="none" if request.tools and not request.may_call_tools else omit,
                # By default OpenAI keeps the conversation for 30 days or more. We send the
                # whole history every time, so it does not need to.
                store=False,
                stream=True,
            ) as stream:
                async for event in stream:
                    match event.type:
                        case "response.created":
                            yield LLMStarted(event.response.model, input_tokens=None)
                        case "response.output_item.added":
                            if event.item.type == "message" and event.item.phase == "commentary":
                                notes.add(event.item.id)
                        case "response.output_item.done":
                            # Only here the encrypted reasoning is sure to be whole
                            turn[event.output_index] = event.item
                        case "response.output_text.delta":
                            if event.item_id not in notes:
                                yield TextDelta(event.delta)
                        case "response.completed" | "response.incomplete":
                            final = event.response
                        case "response.failed":
                            code = event.response.error.code if event.response.error else None
                            logger.error("LLM answer failed: code=%s", code)
                            raise stream_error(code)
                        case "error":
                            logger.error("LLM stream failed: code=%s", event.code)
                            raise stream_error(event.code)
        except APIConnectionError as exc:
            # Also covers a connection that drops in the middle of the response
            logger.warning("LLM connection failed: %s", describe_causes(exc))
            raise LLMUnreachableError from exc
        except APIError as exc:
            # from None: the original error carries the message with part of the key
            raise request_error(exc) from None

        if final is None:
            # The connection was closed politely, but before the end of the answer
            logger.warning("LLM stream ended without a final event")
            raise LLMUnavailableError
        yield to_response(final, [turn[index] for index in sorted(turn)])


def create_openai_client(api_key: str) -> AsyncOpenAI:
    # The SDK already retries temporary failures twice, with increasing waits
    return AsyncOpenAI(api_key=api_key, timeout=TIMEOUT)
