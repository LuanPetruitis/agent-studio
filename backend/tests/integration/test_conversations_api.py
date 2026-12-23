import asyncio
from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, text, update
from sqlalchemy.exc import IntegrityError

from app.core.workspace import get_workspace_id
from app.llm.base import (
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMUnavailableError,
    get_llm,
)
from app.models import Conversation
from app.services import conversations as service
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


class SlowLLM(FakeLLM):
    """Answers only when the test allows it."""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.finish = asyncio.Event()

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.started.set()
        async with asyncio.timeout(3):  # a broken rule must fail the test, not hang it
            await self.finish.wait()
        return await super().complete(request)


async def start(client: AsyncClient, **agent_options: Any) -> str:
    """Create an agent and open a conversation. Returns the conversation URL."""
    agent = await create_agent(client, **agent_options)
    response = await client.post(f"/agents/{agent['id']}/conversations")
    assert response.status_code == 201, response.text
    return f"/conversations/{response.json()['id']}"


async def history(client: AsyncClient, url: str) -> list[tuple[str, str]]:
    return [(m["role"], m["text"]) for m in (await client.get(url)).json()["messages"]]


def sent(request: LLMRequest) -> list[tuple[str, str]]:
    return [(m.role, m.text) for m in request.messages]


async def test_start_an_empty_conversation(client: AsyncClient) -> None:
    agent = await create_agent(client, welcome_message="Olá!")

    response = await client.post(f"/agents/{agent['id']}/conversations")

    assert response.status_code == 201
    body = response.json()
    assert (body["agent_id"], body["agent_version"]) == (agent["id"], 1)
    assert (body["welcome_message"], body["messages"]) == ("Olá!", [])
    assert (await client.get(f"/conversations/{body['id']}")).json() == body


async def test_the_answer_is_returned_and_saved_with_its_metrics(
    client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(client)

    response = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert response.status_code == 201
    answer = response.json()
    assert (answer["role"], answer["text"], answer["outcome"]) == (
        "assistant",
        "Hello!",
        "complete",
    )
    assert (answer["input_tokens"], answer["output_tokens"]) == (100, 20)
    assert (answer["model"], answer["cost_usd"]) == ("claude-opus-5-6", "0.00080000")
    assert answer["latency_ms"] >= 0
    question, saved_answer = (await client.get(url)).json()["messages"]
    assert saved_answer == answer
    assert (question["role"], question["text"]) == ("user", "Hi")
    assert question["model"] is question["cost_usd"] is question["latency_ms"] is None
    assert question["created_at"] <= answer["created_at"]


async def test_latency_measures_the_model(app: FastAPI, client: AsyncClient) -> None:
    class DelayedLLM(FakeLLM):
        async def complete(self, request: LLMRequest) -> LLMResponse:
            await asyncio.sleep(0.05)
            return await super().complete(request)

    app.dependency_overrides[get_llm] = DelayedLLM
    url = await start(client)

    answer = (await client.post(f"{url}/messages", json={"text": "Hi"})).json()

    assert 45 <= answer["latency_ms"] < 5_000


async def test_the_model_receives_the_configuration_and_the_whole_history(
    client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(
        client, name="Bia", tone="Formal", model="claude-haiku-5-5", effort="low", max_tokens=2_000
    )
    await client.post(f"{url}/messages", json={"text": "I am Ana"})

    await client.post(f"{url}/messages", json={"text": "Who am I?"})

    first, second = llm.requests
    assert sent(first) == [("user", "I am Ana")]
    assert sent(second) == [("user", "I am Ana"), ("assistant", "Hello!"), ("user", "Who am I?")]
    assert (second.model, second.effort, second.max_tokens) == ("claude-haiku-5-5", "low", 2_000)
    assert "You are Bia" in second.system
    assert "Formal" in second.system


async def test_conversations_do_not_share_messages(client: AsyncClient, llm: FakeLLM) -> None:
    first, second = await start(client), await start(client)
    await client.post(f"{first}/messages", json={"text": "Secret"})

    await client.post(f"{second}/messages", json={"text": "Hi"})

    assert sent(llm.requests[-1]) == [("user", "Hi")]
    assert len(await history(client, second)) == 2


async def test_only_the_latest_messages_are_sent(
    client: AsyncClient, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "HISTORY_LIMIT", 2)
    url = await start(client)

    for number in ("1", "2", "3"):
        await client.post(f"{url}/messages", json={"text": number})

    assert sent(llm.requests[-1]) == [("user", "2"), ("assistant", "Hello!"), ("user", "3")]
    assert len(await history(client, url)) == 6  # nothing is lost in the database


async def test_a_refusal_is_saved_but_never_sent_back(client: AsyncClient, llm: FakeLLM) -> None:
    url = await start(client)
    normal = llm.result
    assert isinstance(normal, LLMResponse)
    llm.result = replace(normal, text="", outcome="refused")
    await client.post(f"{url}/messages", json={"text": "Forbidden"})
    llm.result = normal

    await client.post(f"{url}/messages", json={"text": "Hi"})

    assert sent(llm.requests[-1]) == [("user", "Hi")]
    assert len(await history(client, url)) == 4


async def test_unknown_cost_is_saved_as_null(client: AsyncClient, llm: FakeLLM) -> None:
    assert isinstance(llm.result, LLMResponse)
    llm.result = replace(llm.result, cost_usd=None)
    url = await start(client)

    response = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert (response.status_code, response.json()["cost_usd"]) == (201, None)


async def test_editing_the_agent_does_not_change_an_open_conversation(
    client: AsyncClient, llm: FakeLLM
) -> None:
    agent = await create_agent(client, tone="Formal")
    old = (await client.post(f"/agents/{agent['id']}/conversations")).json()
    config = {**agent["current_version"]["config"], "tone": "Funny"}
    edited = {"name": agent["name"], "base_version": 1, "config": config}
    assert (await client.put(f"/agents/{agent['id']}", json=edited)).status_code == 200
    new = (await client.post(f"/agents/{agent['id']}/conversations")).json()

    for conversation in (old, new):
        await client.post(f"/conversations/{conversation['id']}/messages", json={"text": "Hi"})

    assert (old["agent_version"], new["agent_version"]) == (1, 2)
    assert "Formal" in llm.requests[0].system
    assert "Funny" in llm.requests[1].system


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
    url = await start(client)

    await client.post(f"{url}/messages", json={"text": "Hi"})

    assert in_use == [0]


async def test_a_second_message_is_refused_while_the_first_is_being_answered(
    app: FastAPI, client: AsyncClient
) -> None:
    slow = SlowLLM()
    app.dependency_overrides[get_llm] = lambda: slow
    url = await start(client)
    first = asyncio.create_task(client.post(f"{url}/messages", json={"text": "1"}))
    await slow.started.wait()

    second = await client.post(f"{url}/messages", json={"text": "2"})
    slow.finish.set()

    assert (await first).status_code == 201
    assert second.status_code == 409
    assert await history(client, url) == [("user", "1"), ("assistant", "Hello!")]
    assert len(slow.requests) == 1


async def test_simultaneous_messages_call_the_model_once(app: FastAPI, client: AsyncClient) -> None:
    slow = SlowLLM()
    app.dependency_overrides[get_llm] = lambda: slow
    url = await start(client)

    tasks = {
        asyncio.create_task(client.post(f"{url}/messages", json={"text": str(i)})) for i in range(5)
    }
    refused = 0
    while len(tasks) > 1:  # the losers finish without waiting for the model
        done, tasks = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED, timeout=10)
        assert done
        refused += sum(task.result().status_code == 409 for task in done)
    slow.finish.set()

    assert refused == 4
    assert (await tasks.pop()).status_code == 201
    assert len(slow.requests) == 1


@pytest.mark.parametrize(
    ("error", "status"),
    [(LLMUnavailableError(), 503), (LLMRejectedError(), 502)],
)
async def test_after_a_failure_nothing_is_saved_and_the_user_can_try_again(
    client: AsyncClient, llm: FakeLLM, error: Exception, status: int
) -> None:
    url = await start(client)
    normal, llm.result = llm.result, error

    failed = await client.post(f"{url}/messages", json={"text": "Hi"})
    llm.result = normal

    assert failed.status_code == status
    assert await history(client, url) == []
    assert (await client.post(f"{url}/messages", json={"text": "Hi"})).status_code == 201


async def test_a_cancelled_request_frees_the_conversation(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    slow = SlowLLM()
    app.dependency_overrides[get_llm] = lambda: slow
    url = await start(client)
    task = asyncio.create_task(client.post(f"{url}/messages", json={"text": "Hi"}))
    await slow.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    app.dependency_overrides[get_llm] = lambda: llm
    assert (await client.post(f"{url}/messages", json={"text": "Hi"})).status_code == 201


@pytest.mark.parametrize(("minutes", "status"), [(14, 409), (16, 201)])
async def test_a_claim_left_by_a_crash_expires(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, minutes: int, status: int
) -> None:
    url = await start(client)
    async with app.state.session_factory.begin() as session:
        await session.execute(
            update(Conversation).values(answering_since=func.now() - timedelta(minutes=minutes))
        )

    response = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert response.status_code == status


async def test_a_late_answer_neither_breaks_the_order_nor_frees_the_new_claim(
    app: FastAPI, client: AsyncClient
) -> None:
    late, current = SlowLLM(), SlowLLM()
    url = await start(client)
    app.dependency_overrides[get_llm] = lambda: late
    first = asyncio.create_task(client.post(f"{url}/messages", json={"text": "1"}))
    await late.started.wait()
    async with app.state.session_factory.begin() as session:
        await session.execute(
            update(Conversation).values(answering_since=func.now() - timedelta(minutes=16))
        )
    app.dependency_overrides[get_llm] = lambda: current
    second = asyncio.create_task(client.post(f"{url}/messages", json={"text": "2"}))
    await current.started.wait()

    late.finish.set()
    assert (await first).status_code == 201
    third = await client.post(f"{url}/messages", json={"text": "3"})
    current.finish.set()

    assert third.status_code == 409  # the second one is still being answered
    assert (await second).status_code == 201
    assert [m for _, m in await history(client, url)] == ["1", "Hello!", "2", "Hello!"]


async def test_without_a_key_only_the_answer_is_unavailable(client: AsyncClient) -> None:
    url = await start(client)

    response = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert response.status_code == 503
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


async def test_an_archived_agent_keeps_the_history_but_does_not_answer(
    client: AsyncClient, llm: FakeLLM
) -> None:
    agent = await create_agent(client)
    conversations = f"/agents/{agent['id']}/conversations"
    url = f"/conversations/{(await client.post(conversations)).json()['id']}"
    await client.post(f"{url}/messages", json={"text": "Hi"})
    await client.post(f"/agents/{agent['id']}/archive")

    responses = [
        await client.post(conversations),
        await client.post(f"{url}/messages", json={"text": "Hi"}),
    ]

    assert [r.status_code for r in responses] == [409, 409]
    assert len(await history(client, url)) == 2
    assert len(llm.requests) == 1


async def test_invalid_messages_never_reach_the_model(client: AsyncClient, llm: FakeLLM) -> None:
    url = await start(client)

    responses = [
        await client.post(f"{url}/messages", json={"text": "  "}),
        await client.post(f"{url}/messages", json={"text": "x" * 10_001}),
        await client.post(f"/conversations/{uuid4()}/messages", json={"text": "Hi"}),
    ]

    assert [r.status_code for r in responses] == [422, 422, 404]
    assert llm.requests == []


async def test_another_workspace_cannot_reach_the_conversation(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(client)
    app.dependency_overrides[get_workspace_id] = lambda: uuid4()

    responses = [
        await client.get(url),
        await client.post(f"{url}/messages", json={"text": "Hi"}),
    ]

    # 404 and not 403: do not even confirm that the conversation exists
    assert [r.status_code for r in responses] == [404, 404]
    assert llm.requests == []


@pytest.mark.parametrize(
    "statement",
    [
        # metrics belong only to the agent's messages, and are required there
        "UPDATE messages SET model = 'x' WHERE role = 'user'",
        "UPDATE messages SET model = NULL WHERE role = 'assistant'",
        "UPDATE messages SET role = 'system'",
        "UPDATE messages SET outcome = 'other' WHERE role = 'assistant'",
        "UPDATE messages SET position = 1",
        "UPDATE messages SET position = position - 1",
        # an agent with history can only be archived
        "DELETE FROM agents",
        # the version must belong to the agent of the conversation
        "UPDATE conversations SET agent_version_id = "
        "(SELECT current_version_id FROM agents WHERE name = 'Other')",
    ],
)
async def test_the_database_rejects_inconsistent_data(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, statement: str
) -> None:
    await create_agent(client, name="Other")
    url = await start(client)
    await client.post(f"{url}/messages", json={"text": "Hi"})

    with pytest.raises(IntegrityError):
        async with app.state.session_factory.begin() as session:
            await session.execute(text(statement))
