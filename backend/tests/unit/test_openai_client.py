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
from openai import AsyncOpenAI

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
from app.llm.openai_client import OpenAILLM, create_openai_client
from app.schemas.tool import ToolDefinition

Handler = Callable[[httpx2.Request], httpx2.Response]

REQUEST = LLMRequest(
    model="gpt-6.2-sol",
    system="You are Bia.",
    messages=[
        ChatMessage("user", "Hi"),
        ChatMessage("assistant", "Yes?"),
        ChatMessage("user", "Bye"),
    ],
    effort="low",
    max_tokens=64_000,
)


def build_llm(handler: Handler) -> OpenAILLM:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return OpenAILLM(AsyncOpenAI(api_key="fake", max_retries=0, http_client=http_client))


def answering(*events: dict[str, Any]) -> OpenAILLM:
    return build_llm(lambda _: stream_response(sse(*events)))


async def read_events(llm: OpenAILLM, request: LLMRequest = REQUEST) -> list[LLMEvent]:
    return [event async for event in llm.stream(request)]


async def read_answer(llm: OpenAILLM, request: LLMRequest = REQUEST) -> LLMResponse:
    answer = (await read_events(llm, request))[-1]
    assert isinstance(answer, LLMResponse)
    return answer


def sse(*events: dict[str, Any]) -> bytes:
    return "".join(
        f"event: {e['type']}\ndata: {json.dumps({'sequence_number': n, **e})}\n\n"
        for n, e in enumerate(events)
    ).encode()


def stream_response(body: bytes) -> httpx2.Response:
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)


def response_body(status: str, **fields: Any) -> dict[str, Any]:
    return {
        "id": "resp_1", "object": "response", "created_at": 0, "model": "gpt-6.2-sol",
        "status": status, "output": [], "tools": [], "tool_choice": "auto",
        "parallel_tool_calls": True, "service_tier": "default", **fields,
    }  # fmt: skip


def usage(input_tokens: int = 12, cached: int = 0, written: int = 0) -> dict[str, Any]:
    return {
        "input_tokens": input_tokens, "output_tokens": 34, "total_tokens": input_tokens + 34,
        "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": written},
        "output_tokens_details": {"reasoning_tokens": 20},
    }  # fmt: skip


def message(*parts: dict[str, Any], item_id: str = "msg_1", phase: str | None = None) -> Any:
    return {
        "id": item_id, "type": "message", "role": "assistant", "status": "completed",
        "phase": phase, "content": list(parts),
    }  # fmt: skip


def text_part(text: str) -> dict[str, Any]:
    return {"type": "output_text", "text": text, "annotations": []}


def delta(text: str, item_id: str = "msg_1") -> dict[str, Any]:
    return {
        "type": "response.output_text.delta", "item_id": item_id, "output_index": 1,
        "content_index": 0, "delta": text, "logprobs": [],
    }  # fmt: skip


REASONING = {
    "id": "rs_1",
    "type": "reasoning",
    "summary": [{"type": "summary_text", "text": "private reasoning"}],
}
REASONING_DELTA = {
    "type": "response.reasoning_summary_text.delta", "item_id": "rs_1", "output_index": 0,
    "summary_index": 0, "delta": "private reasoning",
}  # fmt: skip
CREATED = {"type": "response.created", "response": response_body("in_progress")}


def finished(status: str = "completed", **fields: Any) -> dict[str, Any]:
    body = {"output": [REASONING, message(text_part("Goodbye"))], "usage": usage(), **fields}
    return {"type": f"response.{status}", "response": response_body(status, **body)}


async def test_the_text_arrives_in_pieces_without_the_reasoning() -> None:
    llm = answering(CREATED, REASONING_DELTA, delta("Good"), delta("bye"), finished())

    events = await read_events(llm)

    assert events == [
        LLMStarted("gpt-6.2-sol", None),  # the input is counted only at the end
        TextDelta("Good"),
        TextDelta("bye"),
        LLMResponse(
            text="Goodbye",
            outcome="complete",
            model="gpt-6.2-sol",
            input_tokens=12,
            output_tokens=34,
            cost_usd=Decimal("0.000364"),  # 12 x $2 + 34 x $10, per million
        ),
    ]


async def test_progress_notes_are_not_part_of_the_answer() -> None:
    note = message(text_part("Let me think"), item_id="msg_0", phase="commentary")
    llm = answering(
        CREATED,
        {"type": "response.output_item.added", "output_index": 0, "item": note},
        delta("Let me think", item_id="msg_0"),
        delta("Goodbye"),
        finished(output=[note, message(text_part("Goodbye"), phase="final_answer")]),
    )

    _, *pieces, answer = await read_events(llm)

    assert pieces == [TextDelta("Goodbye")]
    assert isinstance(answer, LLMResponse)
    assert answer.text == "Goodbye"


async def test_request_sent_to_the_provider() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return stream_response(sse(CREATED, finished()))

    await read_answer(build_llm(handler))

    assert str(sent[0].url) == "https://api.openai.com/v1/responses"
    assert json.loads(sent[0].content) == {
        "model": "gpt-6.2-sol",
        "input": [
            {"type": "message", "role": "developer", "content": "You are Bia."},
            {"type": "message", "role": "user", "content": "Hi"},
            {
                "type": "message",
                "role": "assistant",
                "content": "Yes?",
                "phase": "final_answer",
            },
            {"type": "message", "role": "user", "content": "Bye"},
        ],
        "reasoning": {"effort": "low"},
        "max_output_tokens": 64_000,
        "store": False,  # OpenAI must not keep the conversation
        "stream": True,
    }


async def test_cost_uses_the_three_prices_of_the_input() -> None:
    llm = answering(CREATED, finished(usage=usage(10_000, cached=6_000, written=3_000)))

    response = await read_answer(llm)

    assert response.input_tokens == 10_000
    # 1000 x $2 + 6000 x $0.10 + 3000 x $2.50 + 34 x $10, per million
    assert response.cost_usd == Decimal("0.01044")


@pytest.mark.parametrize(
    "fields", [{"service_tier": "priority"}, {"model": "gpt-future"}], ids=["faster line", "model"]
)
async def test_cost_is_unknown_when_the_price_is_another(fields: dict[str, Any]) -> None:
    response = await read_answer(answering(CREATED, finished(**fields)))

    assert (response.text, response.cost_usd) == ("Goodbye", None)


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("max_output_tokens", ("truncated", "Goodbye")),
        ("content_filter", ("refused", "")),
    ],
)
async def test_incomplete_answer(reason: str, expected: tuple[str, str]) -> None:
    llm = answering(CREATED, finished("incomplete", incomplete_details={"reason": reason}))

    response = await read_answer(llm)

    assert (response.outcome, response.text) == expected


async def test_reasoning_can_use_the_whole_limit_before_the_first_word() -> None:
    details = {"reason": "max_output_tokens"}
    llm = answering(CREATED, finished("incomplete", incomplete_details=details, output=[REASONING]))

    response = await read_answer(llm)

    assert (response.outcome, response.text) == ("truncated", "")


async def test_refusal_discards_the_partial_text() -> None:
    refusal = {"type": "refusal", "refusal": "I can't help with that."}
    llm = answering(CREATED, finished(output=[message(text_part("Sure, "), refusal)]))

    response = await read_answer(llm)

    assert (response.outcome, response.text) == ("refused", "")
    assert response.cost_usd == Decimal("0.000364")  # a refusal is charged too


@pytest.mark.parametrize(
    ("status", "error", "expected"),
    [
        (400, {"type": "invalid_request_error"}, LLMRejectedError),
        (401, {"code": "invalid_api_key"}, LLMRejectedError),
        (403, {"code": "unsupported_country_region_territory"}, LLMRejectedError),
        (404, {"code": "model_not_found"}, LLMRejectedError),
        (429, {"code": "rate_limit_exceeded"}, LLMUnavailableError),
        (429, {"code": "credit_balance_exhausted"}, LLMRejectedError),
        (429, {"code": "project_spend_limit_exceeded"}, LLMRejectedError),
        (429, {"type": "insufficient_quota", "code": "a_new_code"}, LLMRejectedError),
        (500, {"type": "server_error"}, LLMUnavailableError),
        (503, {"code": "server_is_overloaded"}, LLMUnavailableError),
    ],
)
async def test_http_errors(status: int, error: dict[str, Any], expected: type[LLMError]) -> None:
    body = {"error": {"message": "details", **error}}

    with pytest.raises(LLMError) as raised:
        await read_answer(build_llm(lambda _: httpx2.Response(status, json=body)))

    assert type(raised.value) is expected


async def test_part_of_the_key_never_reaches_the_log(caplog: pytest.LogCaptureFixture) -> None:
    body = {"error": {"message": "Incorrect API key: sk-p***1234", "code": "invalid_api_key"}}
    caplog.set_level(logging.INFO)

    with pytest.raises(LLMRejectedError) as raised:
        await read_answer(build_llm(lambda _: httpx2.Response(401, json=body)))

    assert "invalid_api_key" in caplog.text
    assert "1234" not in caplog.text
    # The original error is not shown together with ours if someone logs it
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__


def failed(code: str) -> dict[str, Any]:
    error = {"code": code, "message": "details"}
    return {"type": "response.failed", "response": response_body("failed", error=error)}


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (failed("server_error"), LLMUnavailableError),
        (failed("rate_limit_exceeded"), LLMUnavailableError),
        (failed("invalid_prompt"), LLMRejectedError),
        ({"type": "error", "code": "server_error", "message": "x"}, LLMUnavailableError),
        ({"type": "error", "code": None, "message": "x"}, LLMUnavailableError),
        ({"type": "error", "code": "invalid_prompt", "message": "x"}, LLMRejectedError),
        # the SDK raises this other format by itself
        ({"type": "error", "error": {"code": "slow_down", "message": "x"}}, LLMUnavailableError),
        (
            {"type": "error", "error": {"code": "insufficient_quota", "message": "x"}},
            LLMRejectedError,
        ),
    ],
)
async def test_failure_in_the_middle_of_the_answer(
    event: dict[str, Any], expected: type[LLMError]
) -> None:
    with pytest.raises(LLMError) as raised:
        await read_events(answering(CREATED, delta("Good"), event))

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


async def test_the_client_waits_for_a_long_reasoning() -> None:
    async with create_openai_client("fake") as client:
        assert isinstance(client.timeout, httpx2.Timeout)
        assert client.timeout.read == 300


SCHEMA = {"type": "object", "properties": {"day": {"type": "string"}}, "required": []}
WITH_TOOLS = replace(
    REQUEST,
    tools=[ToolDefinition(name="rooms", description="Lists the rooms.", input_schema=SCHEMA)],
)
ENCRYPTED = {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "encrypted"}
NOTE = message(text_part("Let me see"), item_id="msg_0", phase="commentary")


def function_call(call_id: str, arguments: str = "{}") -> dict[str, Any]:
    return {
        "id": f"fc_{call_id}", "type": "function_call", "status": "completed",
        "call_id": call_id, "name": "rooms", "arguments": arguments,
    }  # fmt: skip


def turn(*items: dict[str, Any], status: str = "completed", **fields: Any) -> list[dict[str, Any]]:
    done = [
        {"type": "response.output_item.done", "output_index": index, "item": item}
        for index, item in enumerate(items)
    ]
    # The final event may bring the reasoning without its encrypted part
    output = [{**item, "encrypted_content": None} if item is ENCRYPTED else item for item in items]
    return [CREATED, *done, finished(status, output=output, **fields)]


async def body_sent(request: LLMRequest) -> dict[str, Any]:
    bodies: list[dict[str, Any]] = []

    def handler(received: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(received.content))
        return stream_response(sse(CREATED, finished()))

    await read_answer(build_llm(handler), request)
    return bodies[0]


async def test_a_turn_with_calls_goes_back_whole() -> None:
    items = [ENCRYPTED, NOTE, function_call("a", '{"day": "2027-01-10"}'), function_call("b")]
    response = await read_answer(answering(*turn(*items)), WITH_TOOLS)

    assert (response.outcome, response.text) == ("complete", "")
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
            "parameters": SCHEMA, "strict": False,
        }
    ]  # fmt: skip
    assert "tool_choice" not in sent
    assert sent["input"] == [
        *before["input"],
        *items,
        {"type": "function_call_output", "call_id": "a", "output": "Two rooms"},
        {"type": "function_call_output", "call_id": "b", "output": "[The call failed.]\nWhich?"},
    ]


async def test_the_items_go_back_in_order_even_if_they_end_out_of_it() -> None:
    created, *done, last = turn(ENCRYPTED, function_call("a"), function_call("b"))

    response = await read_answer(answering(created, *reversed(done), last), WITH_TOOLS)

    assert [call.id for call in response.calls] == ["a", "b"]
    assert [item.type for item in response.turn] == ["reasoning", "function_call", "function_call"]


async def test_the_last_request_keeps_the_tools_but_forbids_calling() -> None:
    sent = await body_sent(replace(WITH_TOOLS, may_call_tools=False))

    assert (sent["tool_choice"], len(sent["tools"])) == ("none", 1)
    assert (
        not {"tools", "tool_choice"}
        & (await body_sent(replace(REQUEST, may_call_tools=False))).keys()
    )


@pytest.mark.parametrize("reason", ["max_output_tokens", "content_filter"])
async def test_a_call_that_may_be_incomplete_is_not_made(reason: str) -> None:
    events = turn(
        function_call("a", '{"day": "2027'),
        status="incomplete",
        incomplete_details={"reason": reason},
    )

    assert (await read_answer(answering(*events), WITH_TOOLS)).calls == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", {}),
        ('{"day": 1}', {"day": 1}),
        *(
            (text, {"not_a_json_object": text})
            for text in (
                '{"day": ',
                "[1]",
                "null",
                '{"n": NaN}',
                '{"n": 1e999}',
                '{"s": "\\ud83d"}',
            )
        ),
        ("[" * 100_000, {"not_a_json_object": "[" * 200}),
    ],
)
async def test_what_the_model_writes_may_not_be_an_object(
    text: str, expected: dict[str, Any]
) -> None:
    response = await read_answer(answering(*turn(function_call("a", text))), WITH_TOOLS)

    assert response.calls == [ToolCall("a", "rooms", expected)]
