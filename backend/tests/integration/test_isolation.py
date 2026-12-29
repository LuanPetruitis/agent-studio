"""Two real accounts, and every route of the API. A new route enters these tests by itself."""

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.llm.key_check import get_key_checker
from tests.helpers import PDF, FakeLLM, create_agent, use_llm

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app"),
]

# The only routes that work without an account
PUBLIC = {
    ("GET", "/health"),
    ("POST", "/auth/signup"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
}


ANA_KEY = "sk-example-not-a-real-key-of-ana"
BOB_KEY = "sk-example-not-a-real-key-of-bob"


def private_routes(app: FastAPI) -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if (method.upper(), path) not in PUBLIC
    ]


@pytest.fixture
async def other_client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """A second browser, with its own cookies."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def sign_up(client: AsyncClient, email: str) -> None:
    response = await client.post(
        "/auth/signup", json={"email": email, "password": "correct horse battery"}
    )
    assert response.status_code == 201


async def save_key(app: FastAPI, client: AsyncClient, key: str) -> None:
    async def accept(*_: object) -> None:
        pass

    app.dependency_overrides[get_key_checker] = lambda: accept
    response = await client.put("/provider-keys/anthropic", json={"key": key})
    assert response.status_code == 200


async def conversation_of(client: AsyncClient, agent_id: str) -> str:
    conversation = (await client.post(f"/agents/{agent_id}/conversations")).json()
    url = f"/conversations/{conversation['id']}"
    assert (await client.post(f"{url}/messages", json={"text": "Hi"})).status_code == 200
    return str(conversation["id"])


async def test_every_private_route_requires_an_account(app: FastAPI, client: AsyncClient) -> None:
    llm = FakeLLM()
    use_llm(app, llm)
    routes = private_routes(app)
    assert len(routes) >= 12  # the list must not be empty by mistake

    for method, path in routes:
        url = path.replace("{agent_id}", str(uuid4())).replace("{conversation_id}", str(uuid4()))
        url = url.replace("{provider}", "openai").replace("{document_id}", str(uuid4()))
        url = url.replace("{integration_id}", str(uuid4())).replace("{tool_id}", str(uuid4()))
        for cookies in ({}, {"Cookie": "session=invented"}):
            response = await client.request(method, url, json={"text": "Hi"}, headers=cookies)
            assert response.status_code == 401, (method, path)
            assert response.json()["code"] == "not_signed_in"

    assert llm.requests == []


async def test_one_user_cannot_reach_anything_of_another(
    app: FastAPI, client: AsyncClient, other_client: AsyncClient
) -> None:
    llm = FakeLLM()
    use_llm(app, llm)
    await sign_up(client, "ana@example.com")
    await sign_up(other_client, "bob@example.com")
    await save_key(app, client, ANA_KEY)
    agent = await create_agent(client, name="Secret agent")
    conversation_id = await conversation_of(client, agent["id"])
    documents = f"/agents/{agent['id']}/documents"
    sent = await client.post(documents, files={"file": ("secret.pdf", PDF)})
    document_id = sent.json()["id"]
    integrations, tools = f"/agents/{agent['id']}/integrations", f"/agents/{agent['id']}/tools"
    integration = {"name": "Inn", "base_url": "https://inn.example.com", "auth_kind": "none"}
    integration_id = (await client.post(integrations, json=integration)).json()["id"]
    tool = {
        "integration_id": integration_id,
        "name": "list_rooms",
        "description": "Lists the rooms.",
        "path": "/rooms",
        "parameters": [],
    }
    tool_id = (await client.post(tools, json=tool)).json()["id"]
    lists = [documents, integrations, tools]
    before = await everything(client) + [(await client.get(url)).json() for url in lists]
    assert all(before[-3:])
    calls = len(llm.requests)
    bodies: dict[tuple[str, str], Any] = {
        ("PUT", "/agents/{agent_id}"): {
            "name": "Invaded",
            "config": agent["current_version"]["config"],
            "base_version": 1,
        },
        ("POST", "/conversations/{conversation_id}/messages"): {"text": "Hi"},
        ("POST", "/agents/{agent_id}/documents/search"): {"question": "Pets"},
        ("POST", "/agents/{agent_id}/integrations"): integration,
        ("PUT", "/agents/{agent_id}/integrations/{integration_id}"): integration,
        ("POST", "/agents/{agent_id}/tools"): tool,
        ("PUT", "/agents/{agent_id}/tools/{tool_id}"): tool,
        ("POST", "/agents/{agent_id}/tools/{tool_id}/test"): {},
    }

    tried = 0
    for method, path in private_routes(app):
        # The address of a key says only the provider: each user reaches their own.
        # test_provider_keys_api.py checks that they never mix
        if "{" not in path or path.startswith("/provider-keys"):
            continue
        url = path.format(
            agent_id=agent["id"],
            conversation_id=conversation_id,
            document_id=document_id,
            integration_id=integration_id,
            tool_id=tool_id,
        )
        if (method, path) == ("POST", "/agents/{agent_id}/documents"):
            response = await other_client.post(url, files={"file": ("mine.pdf", PDF)})
        else:
            response = await other_client.request(method, url, json=bodies.get((method, path)))
        # 404 and not 403: do not even confirm that it exists
        assert response.status_code == 404, (method, path)
        tried += 1

    assert tried >= 23
    assert (await other_client.get("/agents")).json() == []
    assert (await other_client.get("/conversations")).json() == []
    params = {"agent_id": agent["id"]}
    assert (await other_client.get("/conversations", params=params)).json() == []
    assert await everything(client) + [(await client.get(url)).json() for url in lists] == before
    assert len(llm.requests) == calls


async def test_each_user_pays_with_their_own_key(
    app: FastAPI, client: AsyncClient, other_client: AsyncClient
) -> None:
    used = use_llm(app, FakeLLM())
    await sign_up(client, "ana@example.com")
    await sign_up(other_client, "bob@example.com")
    await save_key(app, client, ANA_KEY)
    bob_agent = (await create_agent(other_client))["id"]
    url = f"/agents/{bob_agent}/conversations"
    bob_conversation = (await other_client.post(url)).json()["id"]
    bob_messages = f"/conversations/{bob_conversation}/messages"

    # Ana has a key, but it is not Bob's to use
    refused = await other_client.post(bob_messages, json={"text": "Hi"})
    assert refused.json()["code"] == "missing_provider_key"
    assert used == []

    await save_key(app, other_client, BOB_KEY)
    await conversation_of(client, (await create_agent(client))["id"])
    assert (await other_client.post(bob_messages, json={"text": "Hi"})).status_code == 200
    assert used == [("anthropic", ANA_KEY), ("anthropic", BOB_KEY)]


async def everything(client: AsyncClient) -> list[Any]:
    urls = ["/agents", "/agents?archived=true", "/conversations"]
    return [(await client.get(url)).json() for url in urls]


async def test_the_same_name_is_free_for_each_user(
    client: AsyncClient, other_client: AsyncClient
) -> None:
    await sign_up(client, "ana@example.com")
    await sign_up(other_client, "bob@example.com")

    slugs = [
        (await create_agent(browser, name="Bot"))["slug"] for browser in (client, other_client)
    ]

    assert slugs == ["bot", "bot"]  # "bot-2" would reveal that someone else has one


async def test_signing_out_closes_the_door(client: AsyncClient) -> None:
    await sign_up(client, "ana@example.com")
    assert (await client.get("/agents")).status_code == 200

    await client.post("/auth/logout")

    assert (await client.get("/agents")).status_code == 401
