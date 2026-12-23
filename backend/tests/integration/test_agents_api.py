import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from app.core.workspace import get_workspace_id
from app.models import DEFAULT_WORKSPACE_ID, Workspace
from tests.helpers import create_agent

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]


def edit(agent: dict[str, Any], name: str | None = None, **changes: object) -> dict[str, Any]:
    """Build the PUT body the way a screen would: everything it loaded plus the changes."""
    current = agent["current_version"]
    return {
        "name": name or agent["name"],
        "base_version": current["number"],
        "config": {**current["config"], **changes},
    }


async def test_create_starts_at_version_one(client: AsyncClient) -> None:
    agent = await create_agent(client, name="Atenção ao Cliente")

    assert agent["slug"] == "atencao-ao-cliente"
    assert agent["archived_at"] is None
    assert agent["current_version"]["number"] == 1
    assert (await client.get(f"/agents/{agent['id']}")).json() == agent


async def test_invalid_body_returns_422(client: AsyncClient) -> None:
    response = await client.post("/agents", json={"name": " ", "config": {"system_prompt": "x"}})

    assert response.status_code == 422


async def test_editing_the_config_creates_a_version(client: AsyncClient) -> None:
    agent = await create_agent(client)

    response = await client.put(f"/agents/{agent['id']}", json=edit(agent, tone="Formal"))

    assert response.status_code == 200
    assert response.json()["current_version"]["number"] == 2
    versions = (await client.get(f"/agents/{agent['id']}/versions")).json()
    assert [(v["number"], v["config"]["tone"]) for v in versions] == [(2, "Formal"), (1, "")]
    assert versions[1] == agent["current_version"]  # the old one is untouched


async def test_renaming_creates_no_version_and_keeps_the_slug(client: AsyncClient) -> None:
    agent = await create_agent(client)

    renamed = (await client.put(f"/agents/{agent['id']}", json=edit(agent, name="New name"))).json()

    assert renamed == {**agent, "name": "New name"}


async def test_restoring_an_old_version_creates_a_new_one(client: AsyncClient) -> None:
    agent = await create_agent(client)
    url = f"/agents/{agent['id']}"
    changed = (await client.put(url, json=edit(agent, tone="Formal"))).json()

    # what the screen does to restore: the old configuration, based on the current version
    old = {**edit(agent), "base_version": changed["current_version"]["number"]}
    restored = (await client.put(url, json=old)).json()

    assert restored["current_version"]["number"] == 3
    assert restored["current_version"]["config"] == agent["current_version"]["config"]
    versions = (await client.get(f"{url}/versions")).json()
    assert [v["config"]["tone"] for v in versions] == ["", "Formal", ""]


async def test_edit_based_on_an_old_version_is_refused(client: AsyncClient) -> None:
    agent = await create_agent(client)
    url = f"/agents/{agent['id']}"
    await client.put(url, json=edit(agent, tone="Formal"))

    response = await client.put(url, json=edit(agent, tone="Funny"))

    assert response.status_code == 409
    assert response.json()["current_version"] == 2
    assert (await client.get(url)).json()["current_version"]["config"]["tone"] == "Formal"


async def test_simultaneous_edits_have_exactly_one_winner(client: AsyncClient) -> None:
    agent = await create_agent(client)
    url = f"/agents/{agent['id']}"

    responses = await asyncio.gather(
        *(client.put(url, json=edit(agent, tone=f"Tone {i}")) for i in range(5))
    )

    assert sorted(r.status_code for r in responses) == [200, 409, 409, 409, 409]
    assert len((await client.get(f"{url}/versions")).json()) == 2


async def test_simultaneous_creations_get_different_slugs(client: AsyncClient) -> None:
    agents = await asyncio.gather(*(create_agent(client, name="Bot") for _ in range(4)))

    assert sorted(agent["slug"] for agent in agents) == ["bot", "bot-2", "bot-3", "bot-4"]


async def test_archive_and_unarchive(client: AsyncClient) -> None:
    kept, archived = await create_agent(client, name="Kept"), await create_agent(client, name="Old")
    url = f"/agents/{archived['id']}"

    first = (await client.post(f"{url}/archive")).json()
    second = (await client.post(f"{url}/archive")).json()

    assert first["archived_at"] is not None
    assert second == first
    assert [a["id"] for a in (await client.get("/agents")).json()] == [kept["id"]]
    in_archive = (await client.get("/agents", params={"archived": True})).json()
    assert [a["id"] for a in in_archive] == [archived["id"]]

    assert (await client.post(f"{url}/unarchive")).json() == archived
    assert len((await client.get("/agents")).json()) == 2


async def test_list_shows_the_current_version_without_the_prompt(client: AsyncClient) -> None:
    agent = await create_agent(client)
    await client.put(f"/agents/{agent['id']}", json=edit(agent, model="claude-haiku-5-5"))

    [item] = (await client.get("/agents")).json()

    assert (item["version"], item["model"]) == (2, "claude-haiku-5-5")
    assert "system_prompt" not in str(item)


REQUESTS = [
    ("GET", ""),
    ("PUT", ""),
    ("POST", "/archive"),
    ("POST", "/unarchive"),
    ("GET", "/versions"),
    ("POST", "/conversations"),
]


@pytest.mark.parametrize(("method", "path"), REQUESTS)
async def test_another_workspace_cannot_reach_the_agent(
    app: FastAPI, client: AsyncClient, method: str, path: str
) -> None:
    agent = await create_agent(client)
    body = edit(agent, name="Invaded") if method == "PUT" else None
    app.dependency_overrides[get_workspace_id] = lambda: uuid4()

    response = await client.request(method, f"/agents/{agent['id']}{path}", json=body)

    # 404 and not 403: do not even confirm that the agent exists
    assert response.status_code == 404
    assert (await client.get("/agents")).json() == []

    app.dependency_overrides[get_workspace_id] = lambda: DEFAULT_WORKSPACE_ID
    assert (await client.get(f"/agents/{agent['id']}")).json() == agent


async def test_unknown_agent_returns_404(client: AsyncClient) -> None:
    assert (await client.get(f"/agents/{uuid4()}")).status_code == 404


async def test_migration_creates_the_default_workspace(running_app: FastAPI) -> None:
    async with running_app.state.session_factory() as session:
        ids: list[UUID] = list(await session.scalars(select(Workspace.id)))

    assert ids == [DEFAULT_WORKSPACE_ID]


async def test_undoing_the_workspace_migration_keeps_existing_agents(
    client: AsyncClient, alembic_config: Config
) -> None:
    agent = await create_agent(client)

    # Alembic starts its own event loop, so it needs another thread
    await asyncio.to_thread(command.downgrade, alembic_config, "0002")
    await asyncio.to_thread(command.upgrade, alembic_config, "head")

    assert (await client.get(f"/agents/{agent['id']}")).json() == agent
