import asyncio
from collections.abc import AsyncGenerator
from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.llm.base import (
    ChatMessage,
    LLMEvent,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    TextDelta,
    ToolAnswer,
)
from app.schemas.tool import ToolDefinition, ToolResult
from app.services.agent_loop import (
    LAST_ROUND,
    MAX_CALLS_PER_ROUND,
    MAX_ROUNDS,
    AgentEvent,
    ToolFinished,
    ToolStarted,
    describe,
    run_agent,
)
from tests.helpers import FakeLLM, asks_for

ROOMS = ToolDefinition(name="rooms", description="Lists the rooms.", input_schema={})
OK = ToolResult(outcome="ok", status=200, text="Two rooms")


def build_request() -> LLMRequest:
    return LLMRequest(
        model="claude-opus-5-6",
        system="You are Bia.",
        messages=[ChatMessage("user", "Any room?")],
        effort="low",
        max_tokens=1000,
        tools=[ROOMS],
    )


class Tools:
    def __init__(self, result: ToolResult = OK) -> None:
        self.result = result
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def __call__(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        self.calls.append((name, arguments))
        return self.result


async def run(llm: FakeLLM, tools: Tools) -> list[AgentEvent]:
    return [event async for event in run_agent(llm, build_request(), tools)]


async def test_without_calls_it_is_a_normal_answer() -> None:
    llm, tools = FakeLLM(), Tools()

    events = await run(llm, tools)

    assert events == [
        LLMStarted("claude-opus-5-6", 100),
        TextDelta("Hel"),
        TextDelta("lo!"),
        llm.result,
    ]
    assert tools.calls == []


async def test_runs_the_tool_and_gives_the_result_back() -> None:
    llm, tools = FakeLLM(), Tools()
    llm.script = [asks_for(("rooms", {"day": 1}), text="Let me see.")]

    events = await run(llm, tools)

    assert tools.calls == [("rooms", {"day": 1})]
    assert events == [
        LLMStarted("claude-opus-5-6", 100),
        TextDelta("Let me see."),
        ToolStarted("rooms"),
        ToolFinished("rooms", {"day": 1}, OK),
        # Totals of the two requests
        LLMStarted("claude-opus-5-6", 200),
        TextDelta("\n\n"),
        TextDelta("Hel"),
        TextDelta("lo!"),
        LLMResponse(
            text="Let me see.\n\nHello!",
            outcome="complete",
            model="claude-opus-5-6",
            input_tokens=200,
            output_tokens=40,
            cost_usd=Decimal("0.0016"),
        ),
    ]
    first, second = llm.requests
    assert (first.rounds, len(second.rounds)) == ([], 1)
    # What the model wrote goes back exactly as it came
    assert second.rounds[0].turn == ["opaque", ("rooms", {"day": 1})]
    assert second.rounds[0].answers == [ToolAnswer("call_0", "Two rooms", failed=False)]
    # Everything else is the same: only the end may change
    assert replace(second, rounds=[]) == first


async def test_stops_after_the_last_round() -> None:
    llm, tools = FakeLLM(), Tools()
    llm.script = [asks_for(("rooms", {}))] * (MAX_ROUNDS + 3)

    *_, last = await run(llm, tools)

    assert isinstance(last, LLMResponse)
    assert last.calls == []
    assert len(tools.calls) == MAX_ROUNDS
    assert [request.may_call_tools for request in llm.requests] == [True] * MAX_ROUNDS + [False]
    assert all(request.tools == [ROOMS] for request in llm.requests)
    told = [LAST_ROUND in item.answers[-1].text for item in llm.requests[-1].rounds]
    assert told == [False] * (MAX_ROUNDS - 1) + [True]


async def test_calls_of_the_same_round_run_together_and_keep_the_order() -> None:
    both = asyncio.Barrier(2)

    async def wait_for_the_other(name: str, _: dict[str, Any]) -> ToolResult:
        async with asyncio.timeout(3):
            await both.wait()
        if name == "a":  # finishes after the other one
            await asyncio.sleep(0.02)
        return replace_text(name)

    llm = FakeLLM()
    llm.script = [asks_for(("a", {}), ("b", {}))]
    async for _ in run_agent(llm, build_request(), wait_for_the_other):
        pass

    answers = llm.requests[1].rounds[0].answers
    assert [(item.call_id, item.text) for item in answers] == [("call_0", "a"), ("call_1", "b")]


def replace_text(text: str) -> ToolResult:
    return OK.model_copy(update={"text": text})


async def test_too_many_calls_at_once() -> None:
    llm, tools = FakeLLM(), Tools()
    llm.script = [asks_for(*[("rooms", {"n": n}) for n in range(MAX_CALLS_PER_ROUND + 2)])]

    await run(llm, tools)

    assert len(tools.calls) == MAX_CALLS_PER_ROUND
    answers = llm.requests[1].rounds[0].answers  # each call needs an answer, even these
    assert [item.failed for item in answers] == [False] * MAX_CALLS_PER_ROUND + [True] * 2


async def test_a_failure_goes_to_the_model_as_a_failure() -> None:
    llm = FakeLLM()
    llm.script = [asks_for(("rooms", {}))]

    await run(llm, Tools(ToolResult(outcome="api_error", status=404, text="No such booking")))

    assert llm.requests[1].rounds[0].answers == [
        ToolAnswer("call_0", "The API answered with the error 404:\nNo such booking", failed=True)
    ]


def test_the_model_knows_when_the_result_is_empty_or_cut() -> None:
    assert describe(replace_text("")) == "[The API answered with nothing.]"
    cut = describe(OK.model_copy(update={"truncated": True}))
    assert cut.startswith("Two rooms\n\n[The rest was cut")


async def test_a_refusal_discards_the_text_of_every_round() -> None:
    llm = FakeLLM()
    llm.script = [asks_for(("rooms", {}), text="Let me see.")]
    llm.result = LLMResponse("", "refused", "claude-opus-5-6", None, None, None)

    *_, last = await run(llm, Tools())

    assert isinstance(last, LLMResponse)
    assert (last.text, last.outcome) == ("", "refused")
    assert (last.input_tokens, last.output_tokens, last.cost_usd) == (100, 20, None)


async def test_a_refusal_without_numbers_stays_without_them() -> None:
    llm = FakeLLM()
    llm.result = LLMResponse("", "refused", "claude-opus-5-6", None, None, None)

    *_, last = await run(llm, Tools())

    assert last == llm.result


async def test_leaving_closes_the_provider_at_once() -> None:
    closed = False

    class Endless(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            nonlocal closed
            try:
                while True:
                    yield TextDelta("a")
            finally:
                closed = True

    events = run_agent(Endless(), build_request(), Tools())
    await anext(events)

    await events.aclose()

    assert closed


async def test_a_part_of_the_tokens_is_not_shown_as_the_total() -> None:
    class CountsAtTheEnd(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            async for event in super().stream(request):
                yield replace(event, input_tokens=None) if isinstance(event, LLMStarted) else event

    llm = CountsAtTheEnd()
    llm.script = [asks_for(("rooms", {}))]

    events = await run(llm, Tools())

    assert [e.input_tokens for e in events if isinstance(e, LLMStarted)] == [None, None]
    assert isinstance(events[-1], LLMResponse)
    assert events[-1].input_tokens == 200
