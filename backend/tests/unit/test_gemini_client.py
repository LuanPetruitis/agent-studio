"""The real SDK runs here; only the network is replaced."""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any

import httpx2
import pytest
from google import genai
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
    TextDelta,
    ToolAnswer,
    ToolCall,
    ToolRound,
)
from app.llm.gemini_client import GeminiLLM, create_gemini_client
from app.schemas.tool import ToolDefinition

Handler = Callable[[httpx2.Request], httpx2.Response]

REQUEST = LLMRequest(
    model="gemini-helium",
    system="You are Bia.",
    messages=[
        ChatMessage("user", "Hi"),
        ChatMessage("assistant", "Yes?"),
        ChatMessage("user", "Bye"),
    ],
    effort="low",
    max_tokens=64_000,
)


def build_llm(handler: Handler) -> GeminiLLM:
    options = HttpOptions(
        httpx_async_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
        retry_options=HttpRetryOptions(attempts=1),
    )
    return GeminiLLM(genai.Client(api_key="fake", http_options=options))


def answering(*events: dict[str, Any]) -> GeminiLLM:
    return build_llm(lambda _: stream_response(sse(*events)))


async def read_events(llm: GeminiLLM, request: LLMRequest = REQUEST) -> list[LLMEvent]:
    return [event async for event in llm.stream(request)]


async def read_answer(llm: GeminiLLM, request: LLMRequest = REQUEST) -> LLMResponse:
    answer = (await read_events(llm, request))[-1]
    assert isinstance(answer, LLMResponse)
    return answer


def sse(*events: dict[str, Any]) -> bytes:
    return "".join(f"event: {e['event_type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def stream_response(body: bytes) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)


def interaction(status: str, **fields: Any) -> dict[str, Any]:
    return {"id": "v1", "object": "interaction", "model": "gemini-helium", "status": status} | (
        fields
    )


def delta(text: str) -> dict[str, Any]:
    return {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": text}}


def usage(input_tokens: int = 11, cached: int = 0) -> dict[str, Any]:
    return {
        "total_input_tokens": input_tokens, "total_cached_tokens": cached,
        "total_output_tokens": 90, "total_thought_tokens": 245,
    }  # fmt: skip


def finished(status: str = "completed", **fields: Any) -> dict[str, Any]:
    body = interaction(status, **{"usage": usage(), "service_tier": "standard", **fields})
    return {"event_type": "interaction.completed", "interaction": body}


def error_event(code: str | None) -> dict[str, Any]:
    return {"event_type": "error", "error": {"code": code, "message": "details"}}


CREATED = {"event_type": "interaction.created", "interaction": interaction("in_progress")}
THOUGHT = [
    {"event_type": "step.start", "index": 0, "step": {"type": "thought"}},
    {
        "event_type": "step.delta", "index": 0,
        "delta": {
            "type": "thought_summary",
            "content": {"type": "text", "text": "private reasoning"},
        },
    },
    {"event_type": "step.stop", "index": 0},
    {"event_type": "step.start", "index": 1, "step": {"type": "model_output"}},
]  # fmt: skip


async def test_the_text_arrives_in_pieces_without_the_reasoning() -> None:
    events = await read_events(
        answering(CREATED, *THOUGHT, delta("Good"), delta("bye"), finished())
    )

    assert events == [
        LLMStarted("gemini-helium", None),  # the input is counted only at the end
        TextDelta("Good"),
        TextDelta("bye"),
        LLMResponse(
            text="Goodbye",
            outcome="complete",
            model="gemini-helium",
            input_tokens=11,
            output_tokens=335,  # 90 of text + 245 of reasoning
            cost_usd=Decimal("0.002529"),  # 11 x $1.50 + 335 x $7.50, per million
        ),
    ]


async def test_new_kinds_of_event_are_ignored() -> None:
    new = {"event_type": "something.new", "field": 1}

    response = await read_answer(answering(CREATED, new, delta("Goodbye"), finished()))

    assert response.text == "Goodbye"


async def test_request_sent_to_the_provider() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return stream_response(sse(CREATED, finished()))

    await read_answer(build_llm(handler))

    # the key goes in a header, never in the address
    assert str(sent[0].url) == "https://generativelanguage.googleapis.com/v1/interactions"
    assert sent[0].headers["x-goog-api-key"] == "fake"
    assert json.loads(sent[0].content) == {
        "model": "gemini-helium",
        "system_instruction": "You are Bia.",
        "input": [
            {"type": "user_input", "content": [{"type": "text", "text": "Hi"}]},
            {"type": "model_output", "content": [{"type": "text", "text": "Yes?"}]},
            {"type": "user_input", "content": [{"type": "text", "text": "Bye"}]},
        ],
        "generation_config": {"thinking_level": "low", "max_output_tokens": 64_000},
        "store": False,  # Google must not keep the conversation
        "stream": True,
    }


@pytest.mark.parametrize(
    ("model", "effort", "level"),
    [
        ("gemini-helium", "medium", "medium"),
        ("gemini-helium", "xhigh", "xhigh"),
        ("gemini-helium", "max", "xhigh"),
        ("gemini-4-carbon", "high", "high"),
        ("gemini-4-carbon", "xhigh", "high"),
        ("gemini-4-carbon", "max", "high"),
    ],
)
async def test_effort_uses_the_closest_level_of_the_model(
    model: str, effort: Any, level: str
) -> None:
    sent: list[Any] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return stream_response(sse(CREATED, finished()))

    await read_answer(build_llm(handler), replace(REQUEST, model=model, effort=effort))

    assert sent[0]["generation_config"]["thinking_level"] == level


async def test_cached_input_has_a_discount() -> None:
    llm = answering(CREATED, finished(usage=usage(10_000, cached=8_000)))

    response = await read_answer(llm)

    assert response.input_tokens == 10_000
    # 2000 x $1.50 + 8000 x $0.075 + 335 x $7.50, per million
    assert response.cost_usd == Decimal("0.0061125")


@pytest.mark.parametrize("fields", [{"service_tier": "priority"}, {"model": "gemini-future"}])
async def test_cost_is_unknown_when_the_price_is_another(fields: dict[str, Any]) -> None:
    response = await read_answer(answering(CREATED, delta("Bye"), finished(**fields)))

    assert (response.text, response.cost_usd) == ("Bye", None)


async def test_cut_answer_is_marked_as_truncated() -> None:
    response = await read_answer(answering(CREATED, delta("Goodb"), finished("incomplete")))

    assert (response.outcome, response.text) == ("truncated", "Goodb")


@pytest.mark.parametrize("status", ["failed", "cancelled", "a_new_status"])
async def test_other_endings_are_failures(status: str) -> None:
    with pytest.raises(LLMUnavailableError):
        await read_answer(answering(CREATED, delta("Good"), finished(status)))


REFUSED = LLMResponse(
    text="",
    outcome="refused",
    model="gemini-helium",
    input_tokens=None,
    output_tokens=None,
    cost_usd=None,
)


@pytest.mark.parametrize("code", ["safety", "prohibited_content", "recitation"])
async def test_a_blocked_message_is_a_refusal_and_not_a_failure(code: str) -> None:
    body = {"error": {"code": code, "message": "Input blocked"}}

    at_once = build_llm(lambda _: httpx2.Response(400, json=body))
    in_the_middle = answering(CREATED, delta("Sure, "), error_event(code))

    assert await read_answer(at_once) == REFUSED
    assert await read_answer(in_the_middle) == REFUSED


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "invalid_request", LLMRejectedError),
        (401, "authentication", LLMRejectedError),
        (402, "payment_required", LLMRejectedError),
        (403, "permission_denied", LLMRejectedError),
        (404, "model_not_found", LLMRejectedError),
        (429, "rate_limit_exceeded", LLMUnavailableError),
        (429, "quota_exceeded", LLMRejectedError),  # it only comes back the next day
        (500, "api_error", LLMUnavailableError),
        (503, "service_unavailable", LLMUnavailableError),
    ],
)
async def test_http_errors(status: int, code: str, expected: type[LLMError]) -> None:
    body = {"error": {"code": code, "message": "details"}}

    with pytest.raises(LLMError) as raised:
        await read_answer(build_llm(lambda _: httpx2.Response(status, json=body)))

    assert type(raised.value) is expected


async def test_unknown_key_comes_in_the_old_format(caplog: pytest.LogCaptureFixture) -> None:
    # copied from a real answer
    error = {
        "code": 400,
        "message": "API key not valid.",
        "status": "INVALID_ARGUMENT",
        "details": [{"reason": "API_KEY_INVALID", "domain": "googleapis.com"}],
    }

    with pytest.raises(LLMRejectedError) as raised:
        await read_answer(build_llm(lambda _: httpx2.Response(400, json=[{"error": error}])))

    assert "code=API_KEY_INVALID" in caplog.text
    # The original error carries the whole request, so it is not shown together with ours
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}, "code=RESOURCE_EXHAUSTED"),
        ({"error": "text"}, "code=None"),
        ([], "code=None"),
    ],
)
async def test_unexpected_error_formats(
    body: Any, expected: str, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(LLMUnavailableError):
        await read_answer(build_llm(lambda _: httpx2.Response(429, json=body)))

    assert expected in caplog.text


async def test_the_message_of_the_provider_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    body = {"error": {"code": "invalid_request", "message": "Bad value: my secret"}}

    with pytest.raises(LLMRejectedError):
        await read_answer(build_llm(lambda _: httpx2.Response(400, json=body)))

    assert "invalid_request" in caplog.text
    assert "my secret" not in caplog.text


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("service_unavailable", LLMUnavailableError),
        ("gateway_timeout", LLMUnavailableError),
        (None, LLMUnavailableError),
        ("quota_exceeded", LLMRejectedError),
        ("invalid_request", LLMRejectedError),
    ],
)
async def test_failure_in_the_middle_of_the_answer(
    code: str | None, expected: type[LLMError]
) -> None:
    with pytest.raises(LLMError) as raised:
        await read_events(answering(CREATED, delta("Good"), error_event(code)))

    assert type(raised.value) is expected


async def test_network_failure(caplog: pytest.LogCaptureFixture) -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no network")

    with pytest.raises(LLMUnreachableError):
        await read_answer(build_llm(handler))

    assert "ConnectError(no network)" in caplog.text


async def test_connection_dropped_in_the_middle_of_the_answer() -> None:
    class Dropped(httpx2.AsyncByteStream):
        async def __aiter__(self):  # type: ignore[no-untyped-def]
            yield sse(CREATED)
            raise httpx2.ReadError("dropped")

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Dropped())

    with pytest.raises(LLMUnreachableError):
        await read_answer(build_llm(handler))


async def test_an_answer_without_an_end_is_a_failure() -> None:
    with pytest.raises(LLMUnavailableError):
        await read_answer(answering(CREATED, delta("Good")))


async def test_closing_the_generator_closes_the_connection() -> None:
    class Endless(httpx2.AsyncByteStream):
        closed = False

        async def __aiter__(self):  # type: ignore[no-untyped-def]
            yield sse(CREATED)
            await asyncio.sleep(60)

        async def aclose(self) -> None:
            self.closed = True

    body = Endless()
    events = build_llm(
        lambda _: httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=body)
    ).stream(REQUEST)
    await anext(events)

    await events.aclose()

    assert body.closed


async def test_the_client_is_patient_but_not_forever(monkeypatch: pytest.MonkeyPatch) -> None:
    timeouts: list[Any] = []

    async def overloaded(_: Any, request: httpx2.Request) -> httpx2.Response:
        timeouts.append(request.extensions["timeout"])
        return httpx2.Response(503, headers={"retry-after": "0"}, json={}, request=request)

    async def no_wait(_: float) -> None:
        pass

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", overloaded)
    monkeypatch.setattr("google.genai._gaos.utils.retries.asyncio.sleep", no_wait)

    client = create_gemini_client("fake")
    with pytest.raises(LLMUnavailableError):
        await read_events(GeminiLLM(client))
    await client.aio.aclose()

    assert len(timeouts) == 3
    assert (timeouts[0]["connect"], timeouts[0]["read"]) == (10, 300)


SCHEMA = {"type": "object", "properties": {"day": {"type": "string"}}, "required": []}
WITH_TOOLS = replace(
    REQUEST,
    tools=[ToolDefinition(name="rooms", description="Lists the rooms.", input_schema=SCHEMA)],
)


def step(index: int, start: dict[str, Any], *deltas: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"event_type": "step.start", "index": index, "step": start},
        *({"event_type": "step.delta", "index": index, "delta": item} for item in deltas),
        {"event_type": "step.stop", "index": index},
    ]


def call(index: int, call_id: str, *pieces: str, **fields: Any) -> list[dict[str, Any]]:
    start = {"type": "function_call", "id": call_id, "name": "rooms", "arguments": {}, **fields}
    return step(index, start, *({"type": "arguments_delta", "arguments": p} for p in pieces))


async def body_sent(request: LLMRequest) -> dict[str, Any]:
    bodies: list[dict[str, Any]] = []

    def handler(received: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(received.content))
        return stream_response(sse(CREATED, finished()))

    await read_answer(build_llm(handler), request)
    return bodies[0]


async def test_a_turn_with_calls_is_rebuilt_and_goes_back_whole() -> None:
    summary = {"type": "text", "text": "private"}
    text = [{"type": "text", "text": piece} for piece in ("Let me ", "see.")]
    llm = answering(
        CREATED,
        *step(0, {"type": "thought", "signature": ""},
              {"type": "thought_summary", "content": summary},
              {"type": "thought_signature", "signature": "encrypted"}),
        *step(1, {"type": "model_output"}, *text),
        # The signature of a call is not in the documentation, only in an example
        *call(2, "a", '{"day": "20', '27-01-10"}', signature="of the call"),
        *call(3, "b"),
        finished("requires_action"),
    )  # fmt: skip

    response = await read_answer(llm, WITH_TOOLS)

    assert (response.outcome, response.text) == ("complete", "Let me see.")
    assert response.calls == [
        ToolCall("a", "rooms", {"day": "2027-01-10"}),
        ToolCall("b", "rooms", {}),
    ]

    answers = [ToolAnswer("a", "Two rooms", failed=False), ToolAnswer("b", "Which?", failed=True)]
    sent = await body_sent(replace(WITH_TOOLS, rounds=[ToolRound(response.turn, answers)]))
    before = await body_sent(WITH_TOOLS)
    assert sent["tools"] == [
        {
            "type": "function", "name": "rooms", "description": "Lists the rooms.",
            "parameters": SCHEMA,
        }
    ]  # fmt: skip
    assert "tool_choice" not in sent["generation_config"]
    assert sent["input"] == [
        *before["input"],
        {"type": "thought", "signature": "encrypted", "summary": [summary]},
        {"type": "model_output", "content": [{"type": "text", "text": "Let me see."}]},
        {"type": "function_call", "id": "a", "name": "rooms",
         "arguments": {"day": "2027-01-10"}, "signature": "of the call"},
        {"type": "function_call", "id": "b", "name": "rooms", "arguments": {}},
        {"type": "function_result", "call_id": "a", "name": "rooms", "is_error": False,
         "result": [{"type": "text", "text": "Two rooms"}]},
        {"type": "function_result", "call_id": "b", "name": "rooms", "is_error": True,
         "result": [{"type": "text", "text": "Which?"}]},
    ]  # fmt: skip


async def test_the_arguments_may_come_ready() -> None:
    llm = answering(CREATED, *call(0, "a", arguments={"day": "x"}), finished("requires_action"))

    assert (await read_answer(llm, WITH_TOOLS)).calls == [ToolCall("a", "rooms", {"day": "x"})]


async def test_arguments_that_are_not_json_do_not_break_the_answer() -> None:
    llm = answering(CREATED, *call(0, "a", '{"day": '), finished("requires_action"))

    response = await read_answer(llm, WITH_TOOLS)

    assert response.calls == [ToolCall("a", "rooms", {"not_a_json_object": '{"day": '})]
    assert response.turn[0]["arguments"] == response.calls[0].arguments


async def test_the_last_request_keeps_the_tools_but_forbids_calling() -> None:
    sent = await body_sent(replace(WITH_TOOLS, may_call_tools=False))

    assert (sent["generation_config"]["tool_choice"], len(sent["tools"])) == ("none", 1)
    without = await body_sent(replace(REQUEST, may_call_tools=False))
    assert "tools" not in without
    assert "tool_choice" not in without["generation_config"]


async def test_a_call_that_may_be_incomplete_is_not_made() -> None:
    llm = answering(CREATED, *call(0, "a", '{"day": "2027'), finished("incomplete"))

    response = await read_answer(llm, WITH_TOOLS)

    assert (response.outcome, response.calls) == ("truncated", [])


async def test_waiting_for_nothing_is_a_failure() -> None:
    with pytest.raises(LLMUnavailableError):
        await read_answer(answering(CREATED, finished("requires_action")), WITH_TOOLS)
