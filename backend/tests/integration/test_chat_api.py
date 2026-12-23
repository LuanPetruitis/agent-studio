from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.workspace import get_workspace_id
from app.llm.base import (
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMUnavailableError,
    get_llm,
)
from tests.helpers import FakeLLM, create_agent

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app"),
]


@pytest.fixture
def llm(app: FastAPI) -> FakeLLM:
    fake = FakeLLM()
    app.dependency_overrides[get_llm] = lambda: fake
    return fake


async def test_reply_uses_the_agent_configuration(client: AsyncClient, llm: FakeLLM) -> None:
    agent = await create_agent(
        client, name="Bia", tone="Formal", model="claude-haiku-5-5", effort="low", max_tokens=2_000
    )

    response = await client.post(f"/agents/{agent['id']}/reply", json={"message": "Hi"})

    assert response.status_code == 200
    assert response.json() == {
        "text": "Hello!",
        "outcome": "complete",
        "model": "claude-opus-5-6",
        "agent_version": 1,
        "input_tokens": 100,
        "output_tokens": 20,
    }
    [request] = llm.requests
    assert (request.model, request.effort, request.max_tokens) == ("claude-haiku-5-5", "low", 2_000)
    assert "You are Bia" in request.system
    assert "Formal" in request.system
    assert [(m.role, m.text) for m in request.messages] == [("user", "Hi")]


async def test_no_database_connection_is_held_while_the_model_answers(
    app: FastAPI, client: AsyncClient
) -> None:
    pool = app.state.session_factory.kw["bind"].pool
    in_use: list[int] = []

    class WatchingLLM(FakeLLM):
        async def complete(self, request: LLMRequest) -> LLMResponse:
            in_use.append(pool.checkedout())
            return await super().complete(request)

    app.dependency_overrides[get_llm] = WatchingLLM
    agent = await create_agent(client)

    await client.post(f"/agents/{agent['id']}/reply", json={"message": "Hi"})

    assert in_use == [0]


@pytest.mark.parametrize(
    ("error", "status"), [(LLMUnavailableError(), 503), (LLMRejectedError(), 502)]
)
async def test_provider_errors(
    client: AsyncClient, llm: FakeLLM, error: Exception, status: int
) -> None:
    agent = await create_agent(client)
    llm.result = error

    response = await client.post(f"/agents/{agent['id']}/reply", json={"message": "Hi"})

    assert response.status_code == status


async def test_without_a_key_only_the_chat_is_unavailable(client: AsyncClient) -> None:
    agent = await create_agent(client)

    response = await client.post(f"/agents/{agent['id']}/reply", json={"message": "Hi"})

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


async def test_the_model_is_not_called_when_the_request_is_invalid(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    agent = await create_agent(client)
    url = f"/agents/{agent['id']}"

    empty = await client.post(f"{url}/reply", json={"message": "  "})
    too_long = await client.post(f"{url}/reply", json={"message": "x" * 10_001})
    unknown = await client.post(f"/agents/{uuid4()}/reply", json={"message": "Hi"})
    await client.post(f"{url}/archive")
    archived = await client.post(f"{url}/reply", json={"message": "Hi"})
    app.dependency_overrides[get_workspace_id] = lambda: uuid4()
    other_workspace = await client.post(f"{url}/reply", json={"message": "Hi"})

    responses = [empty, too_long, unknown, archived, other_workspace]
    assert [r.status_code for r in responses] == [422, 422, 404, 409, 404]
    assert llm.requests == []
