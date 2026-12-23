from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.vault import create_vault
from app.llm.base import LLMResponse
from app.models import DEFAULT_WORKSPACE_ID
from app.services.provider_keys import save_key
from tests.helpers import FakeEmbedder, FakeLLM, create_agent, parse_events, run_worker, use_llm

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]


@pytest.fixture(autouse=True)
async def saved_key(migrated_database: None, running_app: FastAPI) -> None:
    async with running_app.state.session_factory() as session:
        key = SecretStr("sk-example-not-a-real-key-1111")
        vault = create_vault(get_settings())
        await save_key(session, vault, DEFAULT_WORKSPACE_ID, "anthropic", key)


@pytest.fixture
def llm(app: FastAPI) -> FakeLLM:
    fake = FakeLLM()
    use_llm(app, fake)
    return fake


@pytest.fixture
async def agent_url(client: AsyncClient) -> str:
    return f"/agents/{(await create_agent(client))['id']}"


async def add(app: FastAPI, client: AsyncClient, agent_url: str, **files: str) -> dict[str, str]:
    """Send the documents and return the id of each one."""
    ids = {}
    for name, content in files.items():
        file = (f"{name}.md", content.encode())
        response = await client.post(f"{agent_url}/documents", files={"file": file})
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    await run_worker(app)
    return ids


async def start(client: AsyncClient, agent_url: str) -> str:
    return f"/conversations/{(await client.post(f'{agent_url}/conversations')).json()['id']}"


async def ask(client: AsyncClient, url: str, text: str) -> dict[str, Any]:
    name, data = parse_events(await client.post(f"{url}/messages", json={"text": text}))[-1]
    assert name == "done", data
    return data


def will_answer(llm: FakeLLM, text: str, **changes: Any) -> None:
    assert isinstance(llm.result, LLMResponse)
    llm.result = replace(llm.result, text=text, **changes)


async def test_the_answer_shows_the_excerpts_that_it_cites(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    ids = await add(app, client, agent_url, rules="# Pets\nDogs can stay", food="Coffee at seven")
    url = await start(client, agent_url)
    will_answer(llm, "They can [[1]], for free [[8]].")

    answer = await ask(client, url, "Can dogs stay?")

    assert answer["text"] == "They can [[1]], for free."
    assert answer["sources"] == [
        {
            "number": 1,
            "document_id": ids["rules"],
            "document_name": "rules.md",
            "text": "Dogs can stay",
            "headings": ["Pets"],
            "first_page": None,
            "last_page": None,
        }
    ]
    [request] = llm.requests
    assert "<documents_rules>" in request.system
    assert "Dogs can stay" not in request.system
    [message] = request.messages
    assert '<document number="1" name="rules.md" section="Pets">\nDogs can stay' in message.text
    assert "<question>\nCan dogs stay?\n</question>" in message.text
    # what is saved is what the person wrote
    [question, saved] = (await client.get(url)).json()["messages"]
    assert (question["text"], question["sources"]) == ("Can dogs stay?", [])
    assert saved == answer


async def test_the_sources_outlive_the_document(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    ids = await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    will_answer(llm, "Yes [[1]]")
    await ask(client, url, "Dogs?")

    response = await client.delete(f"{agent_url}/documents/{ids['rules']}")

    assert response.status_code == 204
    [_, saved] = (await client.get(url)).json()["messages"]
    assert saved["sources"][0]["text"] == "Dogs can stay"
    # and the next question goes without documents
    await ask(client, url, "Cats?")
    assert llm.requests[-1].messages[-1].text == "Cats?"
    assert "<documents_rules>" not in llm.requests[-1].system


async def test_the_history_has_neither_excerpts_nor_old_numbers(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    will_answer(llm, "Yes [[1]].")
    await ask(client, url, "Dogs?")
    will_answer(llm, "[[1]]")
    await ask(client, url, "Sure?")

    await ask(client, url, "Cats?")

    # an answer with only a citation would be empty, and providers reject empty messages
    [question, answer, last] = llm.requests[-1].messages
    assert (question.text, answer.text) == ("Dogs?", "Yes.")
    assert last.text.count("Dogs can stay") == 1


async def test_the_search_also_considers_the_previous_question(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    embedder = app.state.embedder
    await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    embedder.texts.clear()

    for text in ("Dogs?", "How long?", "Cats?"):
        await ask(client, url, text)

    assert embedder.texts == [
        "Dogs?",
        "How long?",
        "Dogs?\nHow long?",
        "Cats?",
        "How long?\nCats?",
    ]


async def test_a_stopped_or_cut_answer_has_no_half_citation(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    will_answer(llm, "Yes [[1]] and [[1", outcome="truncated")

    answer = await ask(client, url, "Dogs?")

    assert answer["text"] == "Yes [[1]] and"
    assert [source["number"] for source in answer["sources"]] == [1]


async def test_without_documents_nothing_is_searched(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    other = f"/agents/{(await create_agent(client, name='Other'))['id']}"
    await add(app, client, other, secret="Only of the other agent")
    # sent, but the worker did not read it yet
    file = ("new.md", b"Not ready")
    await client.post(f"{agent_url}/documents", files={"file": file})
    app.state.embedder.texts.clear()
    will_answer(llm, "Use [[1]].")

    answer = await ask(client, await start(client, agent_url), "Hi")

    assert app.state.embedder.texts == []
    assert (answer["text"], answer["sources"]) == ("Use [[1]].", [])
    assert [message.text for message in llm.requests[0].messages] == ["Hi"]


async def test_a_failure_in_the_search_frees_the_conversation(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    class Broken(FakeEmbedder):
        async def embed(self, texts: Sequence[str]) -> list[list[float]]:
            raise RuntimeError("no model")

    await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    working, app.state.embedder = app.state.embedder, Broken()
    with pytest.raises(RuntimeError):
        await client.post(f"{url}/messages", json={"text": "Dogs?"})
    app.state.embedder = working

    await ask(client, url, "Dogs?")

    assert len(llm.requests) == 1


async def test_no_connection_is_held_while_the_question_is_embedded(
    app: FastAPI, client: AsyncClient, llm: FakeLLM, agent_url: str
) -> None:
    pool = app.state.session_factory.kw["bind"].pool
    in_use: list[int] = []

    class Watching(FakeEmbedder):
        async def embed(self, texts: Sequence[str]) -> list[list[float]]:
            in_use.append(pool.checkedout())
            return await super().embed(texts)

    await add(app, client, agent_url, rules="Dogs can stay")
    url = await start(client, agent_url)
    app.state.embedder = Watching()

    await ask(client, url, "Dogs?")
    await ask(client, url, "Cats?")

    assert in_use == [0, 0, 0]
