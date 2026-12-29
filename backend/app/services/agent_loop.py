"""The loop that makes an agent: the model asks for tools, we run them, and it continues.

The model never runs anything. It only writes what it wants, and this code decides what happens.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import aclosing
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from app.llm.base import (
    LLMClient,
    LLMEvent,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    TextDelta,
    ToolAnswer,
    ToolCall,
    ToolRound,
)
from app.schemas.tool import ToolResult

# Each round is one more paid request, with everything that came before it
MAX_ROUNDS = 5
MAX_CALLS_PER_ROUND = 5
LAST_ROUND = "\n\n[No more calls are allowed for this question. Answer with what you have.]"

RunTool = Callable[[str, dict[str, Any]], Awaitable[ToolResult]]


@dataclass(frozen=True)
class ToolStarted:
    name: str


@dataclass(frozen=True)
class ToolFinished:
    name: str
    arguments: dict[str, Any]
    result: ToolResult


AgentEvent = LLMEvent | ToolStarted | ToolFinished


def _add(total: int | None, more: int | None) -> int | None:
    """None is unknown. Only a refusal ends without numbers, and what came before it counts."""
    return None if total is None and more is None else (total or 0) + (more or 0)


def _add_cost(total: Decimal | None, more: Decimal | None) -> Decimal | None:
    """Here one unknown part makes the total unknown: a lower number would be a lie."""
    return None if total is None or more is None else total + more


def describe(result: ToolResult) -> str:
    """The result as the model reads it."""
    text = result.text or "[The API answered with nothing.]"
    if result.outcome == "api_error":
        text = f"The API answered with the error {result.status}:\n{text}"
    if result.truncated:
        text += "\n\n[The rest was cut: it was too long.]"
    return text


async def _run_all(run: RunTool, calls: list[ToolCall]) -> list[ToolResult]:
    """All at the same time: they do not depend on each other, or it would ask one by one."""

    async def one(position: int, call: ToolCall) -> ToolResult:
        if position >= MAX_CALLS_PER_ROUND:
            text = f"The call was not made. Ask for at most {MAX_CALLS_PER_ROUND} at a time."
            return ToolResult(outcome="invalid_arguments", status=None, text=text)
        return await run(call.name, call.arguments)

    return await asyncio.gather(*(one(*item) for item in enumerate(calls)))


async def run_agent(
    llm: LLMClient, request: LLMRequest, run: RunTool
) -> AsyncGenerator[AgentEvent]:
    """Like the stream of one request, but it may make several. The numbers are always totals."""
    texts: list[str] = []
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: Decimal | None = Decimal(0)

    while True:
        last = len(request.rounds) >= MAX_ROUNDS
        # The tools stay in the request: taking them out would invalidate what the model thought
        request = replace(request, may_call_tools=not last)
        response: LLMResponse | None = None
        wrote = False
        # aclosing: when the person leaves, the provider must stop writing at once
        async with aclosing(llm.stream(request)) as stream:
            async for event in stream:
                match event:
                    case LLMStarted(model, tokens):
                        # Some providers only tell at the end. A part is not the total
                        yield LLMStarted(
                            model, None if tokens is None else (input_tokens or 0) + tokens
                        )
                    case TextDelta():
                        if texts and not wrote:
                            yield TextDelta("\n\n")
                        wrote = True
                        yield event
                    case LLMResponse():
                        response = event
                        if event.text:
                            texts.append(event.text)
                        input_tokens = _add(input_tokens, event.input_tokens)
                        output_tokens = _add(output_tokens, event.output_tokens)
                        cost = _add_cost(cost, event.cost_usd)
                        if last or not event.calls:
                            # At once: if the person leaves while the connection closes, a complete
                            # answer must not be saved as a stopped one
                            yield replace(
                                event,
                                text="" if event.outcome == "refused" else "\n\n".join(texts),
                                input_tokens=input_tokens,
                                output_tokens=output_tokens,
                                cost_usd=cost,
                                calls=[],
                            )
        assert response is not None
        if last or not response.calls:
            return

        for call in response.calls:
            yield ToolStarted(call.name)
        results = await _run_all(run, response.calls)
        for call, result in zip(response.calls, results, strict=True):
            yield ToolFinished(call.name, call.arguments, result)

        answers = [
            ToolAnswer(call.id, describe(result), failed=result.outcome != "ok")
            for call, result in zip(response.calls, results, strict=True)
        ]
        if len(request.rounds) + 1 == MAX_ROUNDS:
            # Inside a result: a text after the results makes the model end without answering
            answers[-1] = replace(answers[-1], text=answers[-1].text + LAST_ROUND)
        # Only adding at the end, never changing what was already sent
        request = replace(
            request, rounds=[*request.rounds, ToolRound(turn=response.turn, answers=answers)]
        )
