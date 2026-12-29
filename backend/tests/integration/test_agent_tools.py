"""An agent that uses its tools in a conversation, from the message to what is saved."""

import asyncio
import math
import re
from datetime import datetime
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.vault import create_vault
from app.llm.base import LLMUnavailableError
from app.llm.connect import get_connector
from app.models import DEFAULT_WORKSPACE_ID
from app.models.provider_key import Provider
from app.schemas.tool import ToolResult
from app.services import conversations as service
from app.services.provider_keys import save_key
from tests.helpers import (
    FakeEmbedder,
    FakeLLM,
    asks_for,
    create_agent,
    outside_api,
    parse_events,
    use_llm,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]

TOKEN = "example-not-a-real-token-1111"
BODY = b'{"rooms": 2}'
ANSWER = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (
    len(BODY),
    BODY,
)


@pytest.fixture
def llm(app: FastAPI) -> FakeLLM:
    fake = FakeLLM()
    use_llm(app, fake)
    return fake


async def start(
    app: FastAPI, client: AsyncClient, origin: str, model: str = "claude-opus-5-6", **changes: Any
) -> str:
    """An agent with one tool, that asks an API for the rooms of a day."""
    providers: dict[str, Provider] = {"claude": "anthropic", "gpt": "openai", "gemini": "google"}
    async with app.state.session_factory() as session:
        vault = create_vault(get_settings())
        provider = providers[model.split("-")[0]]
        await save_key(
            session,
            vault,
            DEFAULT_WORKSPACE_ID,
            provider,
            SecretStr("sk-example-not-a-real-key-1111"),
        )
    url = f"/agents/{(await create_agent(client, model=model))['id']}"
    integration = {"name": "Inn", "base_url": origin, "auth_kind": "bearer", "token": TOKEN}
    saved = await client.post(f"{url}/integrations", json=integration)
    day = {"name": "day", "description": "x", "type": "date", "location": "query", "required": True}
    tool = {
        "integration_id": saved.json()["id"],
        "name": "rooms",
        "description": "Lists the free rooms of a day.",
        "path": "/rooms",
        "parameters": [day],
        **changes,
    }
    assert (await client.post(f"{url}/tools", json=tool)).status_code == 201
    return f"/conversations/{(await client.post(f'{url}/conversations')).json()['id']}"


async def ask(client: AsyncClient, url: str) -> list[tuple[str, dict[str, Any]]]:
    return parse_events(await client.post(f"{url}/messages", json={"text": "Any room?"}))


async def test_the_agent_calls_the_api_and_the_call_is_saved(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    llm.script = [asks_for(("rooms", {"day": "2027-01-10"}), text="Let me see.")]
    async with outside_api(app, ANSWER) as (origin, requests):
        url = await start(app, client, origin)
        events = await ask(client, url)

    assert [name for name, _ in events] == ["text", "tool", "text", "text", "text", "done"]
    assert events[1][1] == {"name": "rooms"}
    done = events[-1][1]
    assert done["text"] == "Let me see.\n\nHello!"
    assert done["text"] == "".join(data["text"] for name, data in events[:-1] if name == "text")
    assert (done["input_tokens"], done["output_tokens"], done["cost_usd"]) == (
        200,
        40,
        "0.00160000",
    )
    [call] = done["tool_calls"]
    assert call | {"duration_ms": 0} == {
        "name": "rooms",
        "arguments": {"day": "2027-01-10"},
        "outcome": "ok",
        "status": 200,
        "text": '{"rooms": 2}',
        "duration_ms": 0,
    }
    question, answer = (await client.get(url)).json()["messages"]
    assert (question["tool_calls"], answer) == ([], done)

    request, connections = requests
    assert request.startswith("GET /rooms?day=2027-01-10 HTTP/1.1")
    assert f"Bearer {TOKEN}" in request
    assert connections == "0"  # no database connection waits for the API
    assert llm.requests[1].rounds[0].answers[0].text == '{"rooms": 2}'


@pytest.mark.parametrize("model", ["claude-opus-5-6", "gpt-6-luna", "gemini-helium"])
async def test_the_model_never_sees_the_address_or_the_token(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, model: str
) -> None:
    llm.script = [asks_for(("rooms", {"day": "2027-01-10"}))]
    async with outside_api(app, ANSWER) as (origin, _):
        await ask(client, await start(app, client, origin, model))

    first, second = llm.requests
    assert [tool.name for tool in first.tools] == ["rooms"]
    assert "<tools_rules>" in first.system
    assert "127.0.0.1" not in repr(second)
    assert TOKEN not in repr(second)


async def test_the_model_knows_the_date_but_the_system_prompt_does_not(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    async with outside_api(app, ANSWER) as (origin, _):
        url = await start(app, client, origin)
        await ask(client, url)
        await ask(client, url)

    timezone = get_settings().timezone
    today = datetime.now(timezone).strftime("%A, %Y-%m-%d")
    request = llm.requests[1]
    assert request.messages[-1].text == f"<today>{today}</today>\n\nAny room?"
    assert request.messages[0].text == "Any room?"  # the history has only what was said
    assert not re.search(r"\d{4}-\d\d-\d\d", request.system)


@pytest.mark.parametrize("name", ["rooms", "delete\x00_everything"])
async def test_what_the_model_invents_is_explained_to_it(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, name: str
) -> None:
    llm.script = [asks_for((name, {"day": "tomorrow", "a\x00": ["\ud83d\x00", math.inf]}))]
    async with outside_api(app, ANSWER) as (origin, requests):
        [*_, (_, done)] = await ask(client, await start(app, client, origin))

    assert requests == []
    [call] = done["tool_calls"]
    assert call["name"] == name.replace("\x00", "")
    assert call["outcome"] == "invalid_arguments"
    assert call["arguments"] == {"day": "tomorrow", "a": ["?", "inf"]}  # what Postgres accepts
    assert llm.requests[1].rounds[0].answers[0].failed


async def test_a_long_result_is_read_whole_but_saved_in_part(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    long = (
        b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 5000\r\n\r\n" + b"a" * 5000
    )
    llm.script = [asks_for(("rooms", {"day": "2027-01-10"}))]
    async with outside_api(app, long) as (origin, _):
        [*_, (_, done)] = await ask(client, await start(app, client, origin))

    assert len(llm.requests[1].rounds[0].answers[0].text) == 5000
    assert len(done["tool_calls"][0]["text"]) == 2000


async def test_a_disabled_tool_is_not_offered(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    async with outside_api(app, ANSWER) as (origin, _):
        await ask(client, await start(app, client, origin, enabled=False))

    assert llm.requests[0].tools == []
    assert "<tools_rules>" not in llm.requests[0].system
    assert llm.requests[0].messages[-1].text == "Any room?"


async def test_each_agent_has_only_its_own_tools_always_in_the_same_order(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    await start(app, client, "https://api.example.com", name="of_another_agent")
    url = await start(app, client, "https://api.example.com", name="rooms")
    agent = f"/agents/{(await client.get(url)).json()['agent_id']}"
    [rooms] = (await client.get(f"{agent}/tools")).json()
    fields = ("integration_id", "description", "path", "parameters")
    for name in ("weather", "activities"):
        body = {key: rooms[key] for key in fields} | {"name": name}
        assert (await client.post(f"{agent}/tools", json=body)).status_code == 201

    assert (await ask(client, url))[-1][0] == "done"

    assert [tool.name for tool in llm.requests[0].tools] == ["activities", "rooms", "weather"]


async def test_a_failure_after_a_call_saves_nothing_and_frees_the_conversation(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    llm.script = [asks_for(("rooms", {"day": "2027-01-10"}))]
    result, llm.result = llm.result, LLMUnavailableError()
    async with outside_api(app, ANSWER) as (origin, _):
        url = await start(app, client, origin)
        assert (await ask(client, url))[-1][0] == "error"
        assert (await client.get(url)).json()["messages"] == []

        llm.result = result
        assert (await ask(client, url))[-1][0] == "done"


async def test_the_database_refuses_calls_in_a_question(
    app: FastAPI, client: AsyncClient, llm: FakeLLM
) -> None:
    async with outside_api(app, ANSWER) as (origin, _):
        await ask(client, await start(app, client, origin))
    async with app.state.session_factory() as session:
        with pytest.raises(IntegrityError, match="tool_calls_only_from_agent"):
            await session.execute(text("UPDATE messages SET tool_calls = '[1]'"))


async def test_leaving_during_a_call_stops_it_and_keeps_what_happened(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    waiting, stopped = asyncio.Event(), asyncio.Event()

    async def answers_only_once(*_: Any) -> ToolResult:
        if not waiting.is_set() and len(llm.requests) == 1:
            return ToolResult(outcome="ok", status=200, text="Two rooms")
        waiting.set()
        try:
            await asyncio.sleep(60)
        finally:
            stopped.set()
        raise AssertionError

    monkeypatch.setattr(service, "call_tool", answers_only_once)
    call = ("rooms", {"day": "2027-01-10"})
    llm.script = [asks_for(call, text="Let me see."), asks_for(call)]
    url = await start(app, client, "https://api.example.com")

    async def answer() -> None:
        settings, connect = get_settings(), app.dependency_overrides[get_connector]()
        vault, outbound = create_vault(settings), app.state.outbound
        ids = DEFAULT_WORKSPACE_ID, UUID(url.split("/")[-1])
        async with (
            app.state.session_factory() as session,
            service.open_answer(
                session, vault, connect, FakeEmbedder(), outbound, settings, *ids, "Any room?"
            ) as answer,
        ):
            async for _ in answer.events():
                pass

    task = asyncio.create_task(answer())
    async with asyncio.timeout(5):
        await waiting.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert stopped.is_set()
    [_, saved] = (await client.get(url)).json()["messages"]
    assert (saved["text"], saved["outcome"]) == ("Let me see.", "stopped")
    assert (saved["input_tokens"], saved["output_tokens"], saved["cost_usd"]) == (200, None, None)
    assert [item["text"] for item in saved["tool_calls"]] == ["Two rooms"]  # only the finished one
    assert (await ask(client, url))[-1][0] == "done"  # the conversation is free
