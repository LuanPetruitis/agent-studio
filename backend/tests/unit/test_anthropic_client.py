"""The real SDK runs here; only the network is replaced."""

import asyncio
import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic

from app.llm.anthropic_client import AnthropicLLM
from app.llm.base import (
    ChatMessage,
    LLMEvent,
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    LLMUnavailableError,
    LLMUnreachableError,
    TextDelta,
)

Handler = Callable[[httpx2.Request], httpx2.Response]


def build_llm(handler: Handler) -> AnthropicLLM:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return AnthropicLLM(AsyncAnthropic(api_key="fake", max_retries=0, http_client=http_client))


def build_request(model: str = "claude-opus-5-6", max_tokens: int = 64_000) -> LLMRequest:
    return LLMRequest(
        model=model,
        system="You are Bia.",
        messages=[
            ChatMessage("user", "Hi"),
            ChatMessage("assistant", "Yes?"),
            ChatMessage("user", "Bye"),
        ],
        effort="low",
        max_tokens=max_tokens,
    )


async def read_events(llm: AnthropicLLM, request: LLMRequest | None = None) -> list[LLMEvent]:
    return [event async for event in llm.stream(request or build_request())]


async def read_answer(llm: AnthropicLLM, request: LLMRequest | None = None) -> LLMResponse:
    answer = (await read_events(llm, request))[-1]
    assert isinstance(answer, LLMResponse)
    return answer


def sse(*events: dict[str, Any]) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


START = {
    "type": "message_start",
    "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 1},
    },
}  # fmt: skip


def answer(stop_reason: str = "end_turn", iterations: list[dict[str, Any]] | None = None) -> bytes:
    """A reasoning block followed by a text that arrives in two pieces."""
    return sse(
        START,
        {"type": "content_block_start", "index": 0,
         "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
        {"type": "content_block_delta", "index": 0,
         "delta": {"type": "thinking_delta", "thinking": "private reasoning"}},
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Good"}},  # noqa: E501
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "bye"}},
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None},
         "usage": {"output_tokens": 34, "iterations": iterations}},
        {"type": "message_stop"},
    )  # fmt: skip


def stream_response(body: bytes) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)


async def test_joins_the_text_and_hides_the_reasoning() -> None:
    response = await read_answer(build_llm(lambda _: stream_response(answer())))

    assert response.text == "Goodbye"
    assert response.outcome == "complete"
    assert response.model == "claude-opus-5-6"
    assert (response.input_tokens, response.output_tokens) == (12, 34)
    assert response.cost_usd == Decimal("0.000728")  # 12 x $4 + 34 x $20, per million


def attempt(kind: str, model: str, input_tokens: int, output_tokens: int) -> dict[str, Any]:
    return {
        "type": kind, "model": model, "input_tokens": input_tokens,
        "output_tokens": output_tokens, "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }  # fmt: skip


async def test_cost_includes_the_attempt_that_was_refused() -> None:
    body = answer(
        iterations=[
            attempt("message", "claude-opus-5-6", 1_000, 100),
            attempt("fallback_message", "claude-opus-4-8", 12, 34),
        ]
    )

    response = await read_answer(build_llm(lambda _: stream_response(body)))

    # 1000 x $4 + 100 x $20 of the first model, plus 12 x $5 + 34 x $25 of the second
    assert response.cost_usd == Decimal("0.00691")


async def test_cost_is_unknown_when_one_attempt_has_no_price() -> None:
    body = answer(
        iterations=[
            attempt("message", "claude-opus-5-6", 1_000, 100),
            attempt("fallback_message", "claude-future", 12, 34),
        ]
    )

    response = await read_answer(build_llm(lambda _: stream_response(body)))

    assert response.cost_usd is None


@pytest.mark.parametrize(
    ("model", "fallback"),
    [("claude-opus-5-6", "default"), ("claude-sonnet-5-6", "default"), ("claude-haiku-5-5", None)],
)
async def test_request_sent_to_the_provider(model: str, fallback: str | None) -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return stream_response(answer())

    await read_answer(build_llm(handler), build_request(model=model))

    body = json.loads(sent[0].content)
    assert body["model"] == model
    assert body["system"] == "You are Bia."
    assert body["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Yes?"},
        {"role": "user", "content": "Bye"},
    ]
    assert body["output_config"] == {"effort": "low"}
    assert body["max_tokens"] == 64_000
    assert body.get("fallbacks") == fallback
    assert ("server-side-fallback" in sent[0].headers.get("anthropic-beta", "")) == bool(fallback)


@pytest.mark.parametrize("stop_reason", ["max_tokens", "model_context_window_exceeded"])
async def test_cut_answer_is_marked_as_truncated(stop_reason: str) -> None:
    llm = build_llm(lambda _: stream_response(answer(stop_reason)))

    response = await read_answer(llm)

    assert (response.outcome, response.text) == ("truncated", "Goodbye")


async def test_refusal_discards_the_partial_text() -> None:
    response = await read_answer(build_llm(lambda _: stream_response(answer("refusal"))))

    assert (response.outcome, response.text) == ("refused", "")


def error_body(kind: str, code: str | None = None) -> dict[str, Any]:
    details = {"details": {"error_code": code}} if code else {}
    return {"type": "error", "error": {"type": kind, "message": "details", **details}}


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (400, error_body("invalid_request_error"), LLMRejectedError),
        (401, error_body("authentication_error"), LLMRejectedError),
        (402, error_body("billing_error"), LLMRejectedError),
        (429, error_body("rate_limit_error"), LLMUnavailableError),
        (429, error_body("rate_limit_error", "enforced_spend_limit_reached"), LLMRejectedError),
        (500, error_body("api_error"), LLMUnavailableError),
        (529, error_body("overloaded_error"), LLMUnavailableError),
    ],
)
async def test_http_errors(status: int, body: dict[str, Any], expected: type[Exception]) -> None:
    with pytest.raises(expected):
        await read_answer(build_llm(lambda _: httpx2.Response(status, json=body)))


async def test_error_in_the_middle_of_the_answer() -> None:
    body = sse(START, error_body("overloaded_error"))

    with pytest.raises(LLMUnavailableError):
        await read_answer(build_llm(lambda _: stream_response(body)))


async def test_network_failure(caplog: pytest.LogCaptureFixture) -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no network")

    with pytest.raises(LLMUnreachableError):
        await read_answer(build_llm(handler))

    assert "ConnectError(no network)" in caplog.text  # the reason, not only "Connection error"


async def test_connection_dropped_in_the_middle_of_the_answer() -> None:
    class Dropped(httpx2.AsyncByteStream):
        async def __aiter__(self):  # type: ignore[no-untyped-def]
            yield sse(START)
            raise httpx2.ReadError("dropped")

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Dropped())

    with pytest.raises(LLMUnreachableError):
        await read_answer(build_llm(handler))


async def test_the_text_arrives_in_pieces_without_the_reasoning() -> None:
    *pieces, answer_ = await read_events(build_llm(lambda _: stream_response(answer())))

    assert pieces == [LLMStarted("claude-opus-5-6", 12), TextDelta("Good"), TextDelta("bye")]
    assert isinstance(answer_, LLMResponse)


async def test_another_model_takes_over_in_the_middle() -> None:
    body = sse(
        START,
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Good"}},  # noqa: E501
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1,
         "content_block": {"type": "fallback", "from": {"model": "claude-opus-5-6"},
                           "to": {"model": "claude-opus-4-8"},
                           "trigger": {"type": "refusal", "category": "cyber"}}},
        {"type": "content_block_stop", "index": 1},
        {"type": "content_block_start", "index": 2, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 2, "delta": {"type": "text_delta", "text": "bye"}},
        {"type": "content_block_stop", "index": 2},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
         "usage": {"output_tokens": 34}},
        {"type": "message_stop"},
    )  # fmt: skip

    events = await read_events(build_llm(lambda _: stream_response(body)))

    assert [e.model for e in events if isinstance(e, LLMStarted)] == [
        "claude-opus-5-6",
        "claude-opus-4-8",
    ]
    last = events[-1]
    assert isinstance(last, LLMResponse)
    assert (last.model, last.text) == ("claude-opus-4-8", "Goodbye")


async def test_an_answer_without_an_end_is_a_failure() -> None:
    with pytest.raises(LLMUnavailableError):
        await read_answer(build_llm(lambda _: stream_response(sse(START))))


async def test_closing_the_generator_closes_the_connection() -> None:
    class Endless(httpx2.AsyncByteStream):
        closed = False

        async def __aiter__(self):  # type: ignore[no-untyped-def]
            yield sse(START)
            await asyncio.sleep(60)

        async def aclose(self) -> None:
            self.closed = True

    body = Endless()
    events = build_llm(
        lambda _: httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=body)
    ).stream(build_request())
    await anext(events)

    await events.aclose()

    assert body.closed
