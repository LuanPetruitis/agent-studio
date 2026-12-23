import json
from collections.abc import AsyncGenerator
from decimal import Decimal
from typing import Any

from httpx import AsyncClient, Response

from app.llm.base import LLMEvent, LLMRequest, LLMResponse, LLMStarted, TextDelta


class FakeLLM:
    """Stands in for the provider: instant, free and always the same answer."""

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []
        self.pieces = ["Hel", "lo!"]
        self.result: LLMResponse | Exception = LLMResponse(
            text="Hello!",
            outcome="complete",
            model="claude-opus-5-6",
            input_tokens=100,
            output_tokens=20,
            cost_usd=Decimal("0.0008"),
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        self.requests.append(request)
        yield LLMStarted(model="claude-opus-5-6", input_tokens=100)
        for piece in self.pieces:
            yield TextDelta(piece)
        if isinstance(self.result, Exception):
            raise self.result
        yield self.result


async def create_agent(
    client: AsyncClient, name: str = "Support", **config: object
) -> dict[str, Any]:
    body = {"name": name, "config": {"system_prompt": "You are a support agent.", **config}}
    response = await client.post("/agents", json=body)
    assert response.status_code == 201, response.text
    agent: dict[str, Any] = response.json()
    return agent


def parse_events(response: Response) -> list[tuple[str, dict[str, Any]]]:
    """Read a finished event stream as (event name, data) pairs."""
    assert response.status_code == 200, response.text
    events = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((fields["event"], json.loads(fields["data"])))
    return events
