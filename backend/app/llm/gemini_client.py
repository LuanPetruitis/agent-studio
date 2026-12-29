"""The only module that knows the Google SDK."""

import logging
from collections.abc import AsyncGenerator
from decimal import Decimal
from typing import Any, Literal

import httpx2
from google import genai

# The SDK has no public place for these errors yet
from google.genai._interactions import APIConnectionError, APIError
from google.genai.interactions import (
    GenerationConfigParam,
    Interaction,
    InteractionSseEventInteraction,
    StepParam,
)
from google.genai.types import HttpOptions, HttpRetryOptions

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
    ToolCall,
    describe_causes,
    parse_arguments,
)
from app.llm.pricing import token_cost

logger = logging.getLogger(__name__)

# Longest silence accepted: nothing arrives while the model thinks
TIMEOUT = httpx2.Timeout(300.0, connect=10.0)

# Repeating the same request would fail again
PERMANENT_STATUS = {400, 401, 402, 403, 404, 413, 422}

# The filters of Google answer with an error, but for us it is a refusal
BLOCKED_CODES = {
    "safety",
    "jailbreak",
    "prohibited_content",
    "blocklist",
    "recitation",
    "language",
    "spii",
    "content_blocked",
}

# Failures reported inside the stream have a code instead of a status
TEMPORARY_CODES = {
    "api_error",
    "service_unavailable",
    "deadline_exceeded",
    "gateway_timeout",
    "rate_limit_exceeded",
    "too_many_requests",
    "aborted",
}

# Same status of "too fast" (429), but it only comes back the next day
DAILY_QUOTA_CODE = "quota_exceeded"

OUTCOMES: dict[str, Outcome] = {
    "completed": "complete",
    "requires_action": "complete",  # it waits for the tools
    "incomplete": "truncated",
}

Level = Literal["low", "medium", "high", "xhigh"]


def thinking_level(request: LLMRequest) -> Level:
    """Our scale has more levels than Google's: use the closest one the model accepts."""
    if request.effort in ("xhigh", "max"):
        return "high" if request.model == "gemini-4-carbon" else "xhigh"
    return request.effort


def generation_config(request: LLMRequest) -> GenerationConfigParam:
    config: GenerationConfigParam = {
        "thinking_level": thinking_level(request),
        "max_output_tokens": request.max_tokens,
    }
    if request.tools and not request.may_call_tools:
        config["tool_choice"] = "none"
    return config


def to_param(message: ChatMessage) -> StepParam:
    # two branches because the SDK has one type per kind of step
    if message.role == "user":
        return {"type": "user_input", "content": [{"type": "text", "text": message.text}]}
    return {"type": "model_output", "content": [{"type": "text", "text": message.text}]}


def build_input(request: LLMRequest) -> list[StepParam]:
    steps = [to_param(message) for message in request.messages]
    for tool_round in request.rounds:
        steps.extend(tool_round.turn)
        names = {step["id"]: step["name"] for step in tool_round.turn if is_call(step)}
        for answer in tool_round.answers:
            steps.append(
                {
                    "type": "function_result",
                    "call_id": answer.call_id,
                    "name": names[answer.call_id],
                    "result": [{"type": "text", "text": answer.text}],
                    "is_error": answer.failed,
                }
            )
    return steps


def is_call(step: dict[str, Any]) -> bool:
    return bool(step["type"] == "function_call")


class TurnBuilder:
    """Joins the pieces of the stream into the steps that Google wants back.

    A stream never brings the steps ready. They must return as they came, so what we do not know
    is kept too, like the signature that comes with a call and is not in the documentation.
    """

    def __init__(self) -> None:
        self._steps: dict[int, dict[str, Any]] = {}
        self._arguments: dict[int, str] = {}

    def start(self, index: int, step: Any) -> None:
        self._steps[index] = step.model_dump(mode="json", by_alias=True, exclude_unset=True)

    def add(self, index: int, delta: Any) -> None:
        step = self._steps.get(index)
        if step is None:
            return
        match delta.type:
            case "text":
                content = step.setdefault("content", [])
                if not content:
                    content.append({"type": "text", "text": ""})
                content[-1]["text"] += delta.text
            case "thought_signature":
                step["signature"] = delta.signature
            case "thought_summary" if delta.content is not None:
                summary = delta.content.model_dump(mode="json", by_alias=True, exclude_unset=True)
                step.setdefault("summary", []).append(summary)
            case "arguments_delta":
                self._arguments[index] = self._arguments.get(index, "") + (delta.arguments or "")

    def build(self) -> list[dict[str, Any]]:
        for index, text in self._arguments.items():
            self._steps[index]["arguments"] = parse_arguments(text)
        return list(self._steps.values())


def error_code(body: object) -> str | None:
    """Read the code from {"error": {"code": "..."}}.

    Some errors, like an unknown key, still come in the old format: a number in `code`, the name
    in `status` and, in a stream, everything inside a list.
    """
    match body:
        case [first, *_]:
            return error_code(first)
        case {"error": {"code": str(code)}}:
            return code
        case {"error": {"details": [{"reason": str(reason)}, *_]}}:
            return reason
        case {"error": {"status": str(status)}}:
            return status
    return None


def choose_error(status: int | None, code: str | None) -> LLMError:
    if code == DAILY_QUOTA_CODE:
        return LLMRejectedError()
    if status is None:
        # Without a code nothing says that the request is wrong, so it is worth another try
        temporary = code is None or code in TEMPORARY_CODES
    else:
        temporary = status not in PERMANENT_STATUS
    return LLMUnavailableError() if temporary else LLMRejectedError()


def refusal(model: str) -> LLMResponse:
    """A blocked message. The provider does not say how many tokens it had."""
    return LLMResponse(
        text="", outcome="refused", model=model, input_tokens=None, output_tokens=None,
        cost_usd=None,
    )  # fmt: skip


def to_response(
    final: InteractionSseEventInteraction, model: str, text: str, turn: list[dict[str, Any]]
) -> LLMResponse:
    outcome = OUTCOMES.get(final.status)
    usage = final.usage
    if outcome is None or usage is None or usage.total_input_tokens is None:
        logger.error("LLM answer ended with status %s", final.status)
        raise LLMUnavailableError
    calls = [
        ToolCall(step["id"], step["name"], step["arguments"]) for step in turn if is_call(step)
    ]
    if final.status == "requires_action" and not calls:
        logger.error("LLM answer waits for tools, but asked for none")
        raise LLMUnavailableError
    # Google counts the reasoning apart, but charges it as output, like the others
    output_tokens = (usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0)
    cost: Decimal | None = None
    # The account may use a faster or a cheaper line, which has other prices
    if final.service_tier in (None, "standard"):
        cost = token_cost(
            model,
            usage.total_input_tokens,
            output_tokens,
            cached_tokens=usage.total_cached_tokens or 0,
        )
    return LLMResponse(
        text=text,
        outcome=outcome,
        model=model,
        input_tokens=usage.total_input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost,
        # In an incomplete answer, the last call may be cut in the middle
        calls=calls if outcome == "complete" else [],
        turn=turn,
    )


class GeminiLLM:
    def __init__(self, client: genai.Client) -> None:
        self._client = client

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        model = request.model
        text = ""
        turn = TurnBuilder()
        final: InteractionSseEventInteraction | None = None
        try:
            stream = await self._client.aio.interactions.create(
                model=request.model,
                system_instruction=request.system,
                input=build_input(request),
                generation_config=generation_config(request),
                tools=[
                    {
                        "type": "function",
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema,
                    }
                    for tool in request.tools
                ]
                or None,
                # By default Google keeps the conversation. We send the whole history every
                # time, so it does not need to.
                store=False,
                stream=True,
            )
            assert not isinstance(stream, Interaction)  # that is the answer without streaming
            async with stream:
                async for event in stream:
                    if event.event_type == "interaction.created":
                        model = event.interaction.model or model
                        yield LLMStarted(model, input_tokens=None)
                    elif event.event_type == "step.start":
                        turn.start(event.index, event.step)
                    elif event.event_type == "step.delta":
                        turn.add(event.index, event.delta)
                        # Only the answer: the reasoning arrives in other kinds of delta
                        if event.delta.type == "text":
                            text += event.delta.text
                            yield TextDelta(event.delta.text)
                    elif event.event_type == "interaction.completed":
                        # It has the numbers but not the text, so we join the pieces ourselves
                        final = event.interaction
                        model = final.model or model
                    elif event.event_type == "error":
                        code = event.error.code if event.error else None
                        logger.error("LLM stream failed: code=%s", code)
                        if code not in BLOCKED_CODES:
                            raise choose_error(None, code)
                        yield refusal(model)
                        return
        except APIConnectionError as exc:
            # Also covers a connection that drops in the middle of the response
            logger.warning("LLM connection failed: %s", describe_causes(exc))
            raise LLMUnreachableError from exc
        except APIError as exc:
            code = error_code(exc.body)
            # The provider's message is never logged: it may repeat what the user wrote
            logger.error("LLM request failed: status=%s code=%s", exc.status_code, code)
            if code not in BLOCKED_CODES:
                raise choose_error(exc.status_code, code) from None
            yield refusal(model)
            return

        if final is None:
            # The connection was closed politely, but before the end of the answer
            logger.warning("LLM stream ended without a final event")
            raise LLMUnavailableError
        yield to_response(final, model, text, turn.build())


def create_gemini_client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=HttpOptions(
            # Not in `timeout`, which has a single limit for connecting and for reading
            async_client_args={"timeout": TIMEOUT},
            # The same three attempts of the other providers. Its own default is five.
            retry_options=HttpRetryOptions(attempts=3),
        ),
    )
