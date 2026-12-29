import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from anyio import CancelScope
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.vault import Vault, create_vault
from app.core.workspace import get_workspace_id
from app.llm.base import (
    LLMEvent,
    LLMRejectedError,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    LLMUnavailableError,
    LLMUnreachableError,
    TextDelta,
)
from app.llm.connect import get_connector
from app.models import DEFAULT_WORKSPACE_ID, Conversation
from app.models.provider_key import Provider
from app.services import conversations as service
from app.services.provider_keys import delete_key, save_key
from tests.helpers import FakeEmbedder, FakeLLM, create_agent, parse_events, use_llm

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]


KEY = "sk-example-not-a-real-key-1111"


@pytest.fixture(autouse=True)
async def saved_key(migrated_database: None, running_app: FastAPI) -> None:
    """The user already has a key of the provider of the default model."""
    async with running_app.state.session_factory() as session:
        vault = create_vault(get_settings())
        await save_key(session, vault, DEFAULT_WORKSPACE_ID, "anthropic", SecretStr(KEY))


@pytest.fixture
def llm(app: FastAPI) -> FakeLLM:
    fake = FakeLLM()
    use_llm(app, fake)
    return fake


class SlowLLM(FakeLLM):
    """Writes the first piece and finishes only when the test allows it."""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.finish = asyncio.Event()
        self.closed = asyncio.Event()

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        try:
            async for event in super().stream(request):
                yield event
                if isinstance(event, TextDelta) and not self.started.is_set():
                    self.started.set()
                    async with asyncio.timeout(3):  # a broken rule must fail, not hang
                        await self.finish.wait()
        finally:
            self.closed.set()


@pytest.fixture
async def server(app: FastAPI, running_app: FastAPI) -> AsyncIterator[AsyncClient]:
    """A real HTTP server: the in-memory client only delivers finished answers."""
    config = uvicorn.Config(app, port=0, lifespan="off", log_level="warning")
    uvicorn_server = uvicorn.Server(config)
    task = asyncio.create_task(uvicorn_server.serve())
    while not uvicorn_server.started:
        await asyncio.sleep(0.01)
    port = uvicorn_server.servers[0].sockets[0].getsockname()[1]
    async with AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
        yield client
    uvicorn_server.should_exit = True
    await task


def direct_answer(
    app: FastAPI, session: AsyncSession, llm: FakeLLM, *args: Any
) -> AbstractAsyncContextManager[service.Answer]:
    """Without HTTP in the middle, to cancel at an exact moment."""
    use_llm(app, llm)
    connect = app.dependency_overrides[get_connector]()
    settings = get_settings()
    vault, outbound = create_vault(settings), app.state.outbound
    return service.open_answer(session, vault, connect, FakeEmbedder(), outbound, settings, *args)


async def ask(client: AsyncClient, url: str, text: str = "Hi") -> dict[str, Any]:
    """Send a message and return the saved answer."""
    name, data = parse_events(await client.post(f"{url}/messages", json={"text": text}))[-1]
    assert name == "done", data
    return data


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

    assert response.headers["content-type"].startswith("text/event-stream")
    *pieces, (last, answer) = parse_events(response)
    assert pieces == [("text", {"text": "Hel"}), ("text", {"text": "lo!"})]
    assert last == "done"
    assert (answer["role"], answer["text"], answer["outcome"]) == (
        "assistant",
        "Hello!",
        "complete",
    )
    assert (answer["input_tokens"], answer["output_tokens"]) == (100, 20)
    assert (answer["model"], answer["cost_usd"]) == ("claude-opus-5-6", "0.00080000")
    assert 0 <= answer["first_text_ms"] <= answer["latency_ms"]
    question, saved_answer = (await client.get(url)).json()["messages"]
    assert saved_answer == answer
    assert (question["role"], question["text"]) == ("user", "Hi")
    assert question["model"] is question["cost_usd"] is question["latency_ms"] is None
    assert question["created_at"] <= answer["created_at"]


async def test_first_text_and_total_time_are_measured(app: FastAPI, client: AsyncClient) -> None:
    class DelayedLLM(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            async for event in super().stream(request):
                await asyncio.sleep(0.05)
                yield event

    use_llm(app, DelayedLLM())
    url = await start(client)

    answer = await ask(client, url)

    # events: started, "Hel", "lo!", finished
    assert 95 <= answer["first_text_ms"] <= answer["latency_ms"] - 95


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

    assert (await ask(client, url))["cost_usd"] is None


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
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            async for event in super().stream(request):
                in_use.append(pool.checkedout())
                yield event

    use_llm(app, WatchingLLM())
    url = await start(client)

    await client.post(f"{url}/messages", json={"text": "Hi"})

    assert in_use == [0, 0, 0, 0]


async def test_a_second_message_is_refused_while_the_first_is_being_answered(
    app: FastAPI, client: AsyncClient
) -> None:
    slow = SlowLLM()
    use_llm(app, slow)
    url = await start(client)
    first = asyncio.create_task(client.post(f"{url}/messages", json={"text": "1"}))
    await slow.started.wait()

    second = await client.post(f"{url}/messages", json={"text": "2"})
    slow.finish.set()

    assert (await first).status_code == 200
    assert second.status_code == 409
    assert second.json()["code"] == "conversation_busy"
    assert await history(client, url) == [("user", "1"), ("assistant", "Hello!")]
    assert len(slow.requests) == 1


async def test_simultaneous_messages_call_the_model_once(app: FastAPI, client: AsyncClient) -> None:
    slow = SlowLLM()
    use_llm(app, slow)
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
    assert (await tasks.pop()).status_code == 200
    assert len(slow.requests) == 1


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (LLMUnreachableError(), "unreachable"),
        (LLMUnavailableError(), "unavailable"),
        (LLMRejectedError(), "rejected"),
    ],
)
async def test_after_a_failure_nothing_is_saved_and_the_user_can_try_again(
    client: AsyncClient, llm: FakeLLM, error: Exception, code: str
) -> None:
    url = await start(client)
    normal, llm.result = llm.result, error

    failed = parse_events(await client.post(f"{url}/messages", json={"text": "Hi"}))
    llm.result = normal

    assert [name for name, _ in failed] == ["text", "text", "error"]
    assert failed[-1][1]["code"] == code
    assert await history(client, url) == []
    await ask(client, url)


async def test_text_reaches_the_user_before_the_answer_is_finished(
    app: FastAPI, server: AsyncClient
) -> None:
    slow = SlowLLM()
    use_llm(app, slow)
    url = await start(server)

    async with server.stream("POST", f"{url}/messages", json={"text": "Hi"}) as response:
        lines = response.aiter_lines()
        first = [await anext(lines), await anext(lines)]
        assert not slow.finish.is_set()  # the model is still writing
        slow.finish.set()
        rest = [line async for line in lines]

    assert first == ["event: text", 'data: {"text":"Hel"}']
    assert "event: done" in rest


async def test_leaving_stops_the_model_and_keeps_what_was_written(
    app: FastAPI, server: AsyncClient, llm: FakeLLM
) -> None:
    slow = SlowLLM()
    use_llm(app, slow)
    url = await start(server)

    async with server.stream("POST", f"{url}/messages", json={"text": "Hi"}) as response:
        await anext(response.aiter_lines())
    async with asyncio.timeout(2):
        await slow.closed.wait()

    use_llm(app, llm)
    async with asyncio.timeout(2):
        while not (messages := (await server.get(url)).json()["messages"]):
            await asyncio.sleep(0.01)
    question, answer = messages
    assert question["text"] == "Hi"
    assert (answer["text"], answer["outcome"]) == ("Hel", "stopped")
    assert (answer["model"], answer["input_tokens"]) == ("claude-opus-5-6", 100)
    assert answer["output_tokens"] is answer["cost_usd"] is None  # unknown, not zero

    # the conversation is free, and the model knows how far it got
    await ask(server, url, "Go on")
    assert sent(llm.requests[-1]) == [("user", "Hi"), ("assistant", "Hel"), ("user", "Go on")]


async def test_a_stopped_answer_may_not_know_its_input_tokens(
    app: FastAPI, client: AsyncClient, alembic_config: Config
) -> None:
    class CountsAtTheEndLLM(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            yield LLMStarted(model="gpt-6.2-sol", input_tokens=None)
            yield TextDelta("Hel")
            await asyncio.sleep(60)

    url = await start(client)
    async with (
        app.state.session_factory() as session,
        direct_answer(
            app, session, CountsAtTheEndLLM(), DEFAULT_WORKSPACE_ID, UUID(url.split("/")[-1]), "Hi"
        ) as answer,
    ):
        await anext(answer.events())

    [_, saved] = (await client.get(url)).json()["messages"]
    assert (saved["text"], saved["outcome"]) == ("Hel", "stopped")
    assert saved["input_tokens"] is None  # unknown, not zero

    # going back one migration must work with this row in the table
    await asyncio.to_thread(command.downgrade, alembic_config, "0007")
    await asyncio.to_thread(command.upgrade, alembic_config, "head")


async def test_a_blocked_message_may_not_count_any_token(
    client: AsyncClient, llm: FakeLLM, alembic_config: Config
) -> None:
    llm.result = LLMResponse(
        text="",
        outcome="refused",
        model="gemini-helium",
        input_tokens=None,
        output_tokens=None,
        cost_usd=None,
    )
    url = await start(client)

    answer = await ask(client, url, "Something forbidden")

    assert answer["outcome"] == "refused"
    assert answer["input_tokens"] is answer["output_tokens"] is None  # unknown, not zero

    # going back one migration must work with this row in the table
    await asyncio.to_thread(command.downgrade, alembic_config, "0008")
    await asyncio.to_thread(command.upgrade, alembic_config, "head")


async def test_leaving_before_the_model_starts_only_frees_the_conversation(
    app: FastAPI, server: AsyncClient, llm: FakeLLM
) -> None:
    waiting, closed = asyncio.Event(), asyncio.Event()

    class SilentLLM(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            waiting.set()
            try:
                await asyncio.sleep(3)
            finally:
                closed.set()
            yield TextDelta("too late")

    use_llm(app, SilentLLM())
    url = await start(server)
    async with server.stream("POST", f"{url}/messages", json={"text": "Hi"}):
        await waiting.wait()
    async with asyncio.timeout(2):
        await closed.wait()

    use_llm(app, llm)
    async with asyncio.timeout(2):
        while (await server.post(f"{url}/messages", json={"text": "Hi"})).status_code == 409:
            await asyncio.sleep(0.01)
    assert await history(server, url) == [("user", "Hi"), ("assistant", "Hello!")]


async def test_leaving_between_two_pieces_closes_the_model_at_once(
    app: FastAPI, client: AsyncClient
) -> None:
    slow = SlowLLM()
    conversation_id = UUID((await start(client)).split("/")[-1])

    async with (
        app.state.session_factory() as session,
        direct_answer(app, session, slow, DEFAULT_WORKSPACE_ID, conversation_id, "Hi") as answer,
    ):
        events = answer.events()
        assert await anext(events) == TextDelta("Hel")
        assert not slow.closed.is_set()

    assert slow.closed.is_set()


@pytest.mark.parametrize(
    ("cancel_at", "expected"),
    [(TextDelta, ("Hel", "stopped")), (LLMResponse, ("Hello!", "complete"))],
)
async def test_a_cancellation_never_interrupts_the_saving(
    app: FastAPI, client: AsyncClient, cancel_at: type, expected: tuple[str, str]
) -> None:
    url = await start(client)
    conversation_id = UUID(url.split("/")[-1])

    class CancellingLLM(FakeLLM):
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
            async for event in super().stream(request):
                if isinstance(event, cancel_at):
                    scope.cancel()
                yield event
                await asyncio.sleep(0)  # the cancellation arrives at the next await

    async with app.state.session_factory() as session:
        with CancelScope() as scope:
            async with direct_answer(
                app, session, CancellingLLM(), DEFAULT_WORKSPACE_ID, conversation_id, "Hi"
            ) as answer:
                async for _ in answer.events():
                    pass

    [_, saved] = (await client.get(url)).json()["messages"]
    assert (saved["text"], saved["outcome"]) == expected


async def test_silence_is_filled_with_pings(
    app: FastAPI, server: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fastapi.routing._PING_INTERVAL", 0.05)
    slow = SlowLLM()
    use_llm(app, slow)
    url = await start(server)

    async with server.stream("POST", f"{url}/messages", json={"text": "Hi"}) as response:
        async for line in response.aiter_lines():
            if line == ": ping":
                slow.finish.set()
                break
        else:
            pytest.fail("no ping")


@pytest.mark.parametrize(("minutes", "status"), [(14, 409), (16, 200)])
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
    use_llm(app, late)
    first = asyncio.create_task(client.post(f"{url}/messages", json={"text": "1"}))
    await late.started.wait()
    async with app.state.session_factory.begin() as session:
        await session.execute(
            update(Conversation).values(answering_since=func.now() - timedelta(minutes=16))
        )
    use_llm(app, current)
    second = asyncio.create_task(client.post(f"{url}/messages", json={"text": "2"}))
    await current.started.wait()

    late.finish.set()
    assert (await first).status_code == 200
    third = await client.post(f"{url}/messages", json={"text": "3"})
    current.finish.set()

    assert third.status_code == 409  # the second one is still being answered
    assert (await second).status_code == 200
    assert [m for _, m in await history(client, url)] == ["1", "Hello!", "2", "Hello!"]


@pytest.mark.parametrize(
    ("model", "provider"),
    [("claude-haiku-5-5", "anthropic"), ("gpt-6-luna", "openai"), ("gemini-helium", "google")],
)
async def test_the_model_decides_which_key_is_used(
    app: FastAPI, client: AsyncClient, model: str, provider: Provider
) -> None:
    llm = FakeLLM()
    used = use_llm(app, llm)
    key = f"example-not-a-real-key-of-{provider}"
    async with app.state.session_factory() as session:
        vault = create_vault(get_settings())
        await save_key(session, vault, DEFAULT_WORKSPACE_ID, provider, SecretStr(key))
    url = await start(client, model=model)

    await ask(client, url)

    assert used == [(provider, key)]
    assert llm.requests[0].model == model
    assert (await client.get(url)).json()["model"] == model


async def test_without_the_key_of_the_provider_nothing_is_sent(
    app: FastAPI, client: AsyncClient
) -> None:
    llm = FakeLLM()
    used = use_llm(app, llm)
    url = await start(client, model="gpt-6-luna")  # there is a key, but of another provider

    refused = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert refused.status_code == 409
    assert refused.json()["code"] == "missing_provider_key"
    assert refused.json()["provider"] == "openai"
    assert used == []
    assert await history(client, url) == []

    # the conversation was not left reserved: it works as soon as the key exists
    async with app.state.session_factory() as session:
        vault = create_vault(get_settings())
        await save_key(session, vault, DEFAULT_WORKSPACE_ID, "openai", SecretStr(KEY))
    assert (await ask(client, url))["text"] == "Hello!"


async def test_a_removed_key_stops_working_at_once(app: FastAPI, client: AsyncClient) -> None:
    used = use_llm(app, FakeLLM())
    url = await start(client)
    await ask(client, url)

    async with app.state.session_factory() as session:
        await delete_key(session, DEFAULT_WORKSPACE_ID, "anthropic")
    refused = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert refused.json()["code"] == "missing_provider_key"
    assert len(used) == 1


async def test_a_key_that_cannot_be_read_asks_for_a_new_one(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(client)
    app.dependency_overrides[create_vault] = lambda: Vault([b"1" * 32])  # another master key

    refused = await client.post(f"{url}/messages", json={"text": "Hi"})

    assert (refused.status_code, refused.json()["code"]) == (409, "key_unreadable")
    assert llm.requests == []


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
    assert {r.json()["code"] for r in responses} == {"agent_archived"}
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
        # only a stopped answer has an unknown number of tokens
        "UPDATE messages SET output_tokens = NULL WHERE role = 'assistant'",
        "UPDATE messages SET input_tokens = NULL WHERE role = 'assistant'",
        "UPDATE messages SET input_tokens = 1 WHERE role = 'user'",
        "UPDATE messages SET outcome = 'stopped' WHERE role = 'assistant'",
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


async def test_list_shows_the_last_used_conversation_first(
    client: AsyncClient, llm: FakeLLM
) -> None:
    agent = await create_agent(client, name="Bia")
    first, second, empty = [
        (await client.post(f"/agents/{agent['id']}/conversations")).json()["id"] for _ in range(3)
    ]
    await ask(client, f"/conversations/{first}", "First question")
    await ask(client, f"/conversations/{second}", "x" * 500)
    answer = await ask(client, f"/conversations/{first}", "Another")

    listed = (await client.get("/conversations", params={"agent_id": agent["id"]})).json()

    assert [item["id"] for item in listed] == [first, second]
    assert empty not in [item["id"] for item in listed]
    assert listed[0] == {
        "id": first,
        "agent_id": agent["id"],
        "agent_name": "Bia",
        "agent_version": 1,
        "title": "First question",
        "message_count": 4,
        "last_message_at": answer["created_at"],
    }
    assert listed[1]["title"] == "x" * 120


async def test_list_can_have_every_agent_or_only_one(client: AsyncClient, llm: FakeLLM) -> None:
    one, other = await start(client, name="One"), await start(client, name="Other")
    await ask(client, one)
    await ask(client, other)

    everything = (await client.get("/conversations")).json()
    agent_id = next(item["agent_id"] for item in everything if item["agent_name"] == "One")
    only_one = (await client.get("/conversations", params={"agent_id": agent_id})).json()

    assert {"One", "Other"} <= {item["agent_name"] for item in everything}
    assert [item["agent_name"] for item in only_one] == ["One"]


async def test_list_has_nothing_from_another_workspace(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(client)
    await ask(client, url)
    agent_id = (await client.get(url)).json()["agent_id"]
    app.dependency_overrides[get_workspace_id] = lambda: uuid4()

    assert (await client.get("/conversations")).json() == []
    assert (await client.get("/conversations", params={"agent_id": agent_id})).json() == []


async def test_list_keeps_conversations_of_archived_agents(
    client: AsyncClient, llm: FakeLLM
) -> None:
    url = await start(client)
    await ask(client, url)
    agent_id = (await client.get(url)).json()["agent_id"]

    await client.post(f"/agents/{agent_id}/archive")

    listed = (await client.get("/conversations", params={"agent_id": agent_id})).json()
    assert len(listed) == 1
