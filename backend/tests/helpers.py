from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.llm.base import LLMRequest, LLMResponse


class FakeLLM:
    """Stands in for the provider: instant, free and always the same answer."""

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []
        self.result: LLMResponse | Exception = LLMResponse(
            text="Hello!",
            outcome="complete",
            model="claude-opus-5-6",
            input_tokens=100,
            output_tokens=20,
            cost_usd=Decimal("0.0008"),
        )

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


async def create_agent(
    client: AsyncClient, name: str = "Support", **config: object
) -> dict[str, Any]:
    body = {"name": name, "config": {"system_prompt": "You are a support agent.", **config}}
    response = await client.post("/agents", json=body)
    assert response.status_code == 201, response.text
    agent: dict[str, Any] = response.json()
    return agent
