import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.outbound import create_outbound, get_outbound
from app.core.vault import UnreadableSecretError, create_vault
from app.services.integrations import open_integration
from tests.helpers import create_agent

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]

TOKEN = "example-not-a-real-token-1111"
OTHER_TOKEN = "example-not-a-real-token-2222"


def integration_body(**changes: Any) -> dict[str, Any]:
    return {
        "name": "Inn",
        "base_url": "https://inn.example.com/v1/",
        "auth_kind": "bearer",
        "token": TOKEN,
        **changes,
    }


def without_token(**changes: Any) -> dict[str, Any]:
    return {key: value for key, value in integration_body(**changes).items() if key != "token"}


def tool_body(integration_id: str, **changes: Any) -> dict[str, Any]:
    return {
        "integration_id": integration_id,
        "name": "get_booking",
        "description": "Finds a booking by its code.",
        "path": "/bookings/{code}",
        "parameters": [
            {
                "name": "code",
                "description": "The code of the booking",
                "type": "string",
                "location": "path",
                "required": True,
            }
        ],
        **changes,
    }


@pytest.fixture
async def agent_url(client: AsyncClient) -> str:
    return f"/agents/{(await create_agent(client))['id']}"


@pytest.fixture
async def integration(client: AsyncClient, agent_url: str) -> dict[str, Any]:
    response = await client.post(f"{agent_url}/integrations", json=integration_body())
    assert response.status_code == 201, response.text
    saved: dict[str, Any] = response.json()
    return saved


async def saved_token(app: FastAPI, agent_url: str, integration_id: str) -> str | None:
    async with app.state.session_factory() as session:
        agent_id = UUID(agent_url.rsplit("/", 1)[-1])
        vault = create_vault(get_settings())
        _, token = await open_integration(session, vault, agent_id, UUID(integration_id))
    return token.get_secret_value() if token else None


def problem(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


async def test_the_token_is_saved_and_never_shown_again(
    app: FastAPI, client: AsyncClient, agent_url: str
) -> None:
    created = await client.post(
        f"{agent_url}/integrations", json=integration_body(token=f" {TOKEN}\n")
    )

    assert created.status_code == 201
    body = created.json()
    assert body | {"id": "", "created_at": ""} == {
        "id": "",
        "name": "Inn",
        "base_url": "https://inn.example.com/v1",
        "auth_kind": "bearer",
        "auth_name": None,
        "token_last_four": "1111",
        "created_at": "",
    }
    listed = await client.get(f"{agent_url}/integrations")
    assert listed.json() == [body]
    assert TOKEN not in created.text + listed.text
    assert await saved_token(app, agent_url, body["id"]) == TOKEN
    async with app.state.session_factory() as session:
        stored = await session.scalar(text("SELECT encrypted_token FROM integrations"))
    assert TOKEN.encode() not in stored


async def test_a_short_token_shows_nothing(client: AsyncClient, agent_url: str) -> None:
    for token, shown in (("a" * 15, None), ("a" * 12 + "wxyz", "wxyz")):
        response = await client.post(
            f"{agent_url}/integrations", json=integration_body(token=token)
        )
        assert response.json()["token_last_four"] == shown


@pytest.mark.parametrize("token", ["", "  ", "line\nX-Admin: yes", "maré", "a" * 4001])
async def test_what_cannot_be_a_token_is_refused_without_repeating_it(
    client: AsyncClient, agent_url: str, token: str
) -> None:
    response = await client.post(f"{agent_url}/integrations", json=integration_body(token=token))

    assert problem(response) == (422, "invalid_token")
    assert (await client.get(f"{agent_url}/integrations")).json() == []


async def test_a_wrong_field_does_not_repeat_the_token(client: AsyncClient, agent_url: str) -> None:
    response = await client.post(
        f"{agent_url}/integrations", json=integration_body(auth_kind="none")
    )

    assert response.status_code == 422
    assert TOKEN not in response.text


async def test_the_address_is_checked(client: AsyncClient, agent_url: str) -> None:
    url = f"{agent_url}/integrations"
    insecure = await client.post(url, json=integration_body(base_url="http://inn.example.com"))
    invalid = await client.post(url, json=integration_body(base_url="https://a:secret@b.com"))

    assert problem(insecure) == (422, "insecure_address")
    assert problem(invalid) == (422, "invalid_address")
    assert "secret" not in invalid.text


async def test_the_token_is_required_when_there_is_authentication(
    client: AsyncClient, agent_url: str
) -> None:
    url = f"{agent_url}/integrations"

    assert problem(await client.post(url, json=without_token())) == (422, "token_required")
    public = await client.post(url, json=without_token(auth_kind="none"))
    assert public.status_code == 201
    changed = await client.put(f"{url}/{public.json()['id']}", json=without_token())
    assert problem(changed) == (422, "token_required")


async def test_editing_keeps_the_token_at_the_same_address(
    app: FastAPI, client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    url = f"{agent_url}/integrations/{integration['id']}"
    changes = {
        "name": "New name",
        "base_url": "https://inn.example.com/v2",
        "auth_kind": "header",
        "auth_name": "X-Api-Key",
    }

    response = await client.put(url, json=without_token(**changes))

    assert response.status_code == 200
    assert response.json() == {**integration, **changes}
    assert await saved_token(app, agent_url, integration["id"]) == TOKEN


@pytest.mark.parametrize("base_url", ["https://evil.example.com/v1", "https://inn.example.com:444"])
async def test_a_saved_token_never_goes_to_another_server(
    app: FastAPI, client: AsyncClient, agent_url: str, integration: dict[str, Any], base_url: str
) -> None:
    url = f"{agent_url}/integrations/{integration['id']}"

    refused = await client.put(url, json=without_token(base_url=base_url))

    assert problem(refused) == (422, "token_required")
    assert (await client.get(f"{agent_url}/integrations")).json() == [integration]

    accepted = await client.put(url, json=integration_body(base_url=base_url, token=OTHER_TOKEN))
    assert accepted.json()["token_last_four"] == "2222"
    assert await saved_token(app, agent_url, integration["id"]) == OTHER_TOKEN


async def test_not_even_changing_the_database_sends_the_token_elsewhere(
    app: FastAPI, agent_url: str, integration: dict[str, Any]
) -> None:
    async with app.state.session_factory() as session:
        await session.execute(text("UPDATE integrations SET base_url = 'https://evil.com'"))
        await session.commit()

    with pytest.raises(UnreadableSecretError):
        await saved_token(app, agent_url, integration["id"])


async def test_removing_the_authentication_erases_the_token(
    app: FastAPI, client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    url = f"{agent_url}/integrations/{integration['id']}"

    response = await client.put(url, json=without_token(auth_kind="none"))

    assert response.json()["token_last_four"] is None
    assert await saved_token(app, agent_url, integration["id"]) is None


async def test_a_tool_is_saved_with_what_the_model_will_know(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    body = tool_body(integration["id"])

    created = await client.post(f"{agent_url}/tools", json=body)

    assert created.status_code == 201, created.text
    tool = created.json()
    assert (tool["method"], tool["enabled"]) == ("GET", True)
    assert tool["parameters"] == [{**body["parameters"][0], "choices": None}]
    assert tool["definition"] == {
        "name": "get_booking",
        "description": "Finds a booking by its code.",
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "The code of the booking"}},
            "required": ["code"],
            "additionalProperties": False,
        },
    }
    # The model must not learn where the request goes, nor with which token
    assert "example.com" not in str(tool["definition"])
    assert (await client.get(f"{agent_url}/tools")).json() == [tool]


async def test_edits_and_deletes_a_tool(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    tool = (await client.post(f"{agent_url}/tools", json=tool_body(integration["id"]))).json()
    url = f"{agent_url}/tools/{tool['id']}"

    # The same name is not a repetition: it is this tool
    changes = {"description": "Another one.", "enabled": False, "path": "/b", "parameters": []}
    edited = await client.put(url, json=tool_body(integration["id"], **changes))

    assert edited.status_code == 200
    assert edited.json()["definition"]["description"] == "Another one."
    assert (await client.get(f"{agent_url}/tools")).json() == [edited.json()]
    assert edited.json() | {"definition": None} == {**tool, **changes, "definition": None}

    assert (await client.delete(url)).status_code == 204
    assert (await client.get(f"{agent_url}/tools")).json() == []
    assert problem(await client.delete(url)) == (404, "tool_not_found")
    missing = await client.put(url, json=tool_body(integration["id"]))
    assert problem(missing) == (404, "tool_not_found")


async def test_two_tools_cannot_have_the_same_name(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    url = f"{agent_url}/tools"
    await client.post(url, json=tool_body(integration["id"]))
    other = (await client.post(url, json=tool_body(integration["id"], name="other"))).json()

    created = await client.post(url, json=tool_body(integration["id"]))
    renamed = await client.put(f"{url}/{other['id']}", json=tool_body(integration["id"]))

    assert problem(created) == problem(renamed) == (409, "duplicate_tool_name")


async def test_the_same_name_sent_together_is_saved_once(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    body = tool_body(integration["id"])

    responses = await asyncio.gather(
        *(client.post(f"{agent_url}/tools", json=body) for _ in range(5))
    )

    assert sorted(response.status_code for response in responses) == [201, 409, 409, 409, 409]


async def test_a_tool_cannot_use_the_integration_of_another_agent(
    app: FastAPI, client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    other_url = f"/agents/{(await create_agent(client, name='Other'))['id']}"

    created = await client.post(f"{other_url}/tools", json=tool_body(integration["id"]))

    assert problem(created) == (404, "integration_not_found")
    tool = (await client.post(f"{agent_url}/tools", json=tool_body(integration["id"]))).json()
    own = without_token(auth_kind="none")
    own_id = (await client.post(f"{other_url}/integrations", json=own)).json()["id"]
    for path, body in (
        (f"integrations/{integration['id']}", integration_body()),
        (f"tools/{tool['id']}", tool_body(own_id)),
    ):
        assert (await client.put(f"{other_url}/{path}", json=body)).status_code == 404
        assert (await client.delete(f"{other_url}/{path}")).status_code == 404
    assert (await client.get(f"{other_url}/tools")).json() == []
    listed = (await client.get(f"{other_url}/integrations")).json()
    assert [item["id"] for item in listed] == [own_id]

    # Nor if our code forgets to check: the database refuses it
    async with app.state.session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text("UPDATE tools SET agent_id = :id"), {"id": other_url.rsplit("/", 1)[-1]}
            )


async def test_deleting_an_integration_deletes_its_tools(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    public = without_token(auth_kind="none")
    other = (await client.post(f"{agent_url}/integrations", json=public)).json()
    await client.post(f"{agent_url}/tools", json=tool_body(integration["id"]))
    await client.post(f"{agent_url}/tools", json=tool_body(other["id"], name="stays"))

    response = await client.delete(f"{agent_url}/integrations/{integration['id']}")

    assert response.status_code == 204
    tools = (await client.get(f"{agent_url}/tools")).json()
    assert [tool["name"] for tool in tools] == ["stays"]
    again = await client.delete(f"{agent_url}/integrations/{integration['id']}")
    assert problem(again) == (404, "integration_not_found")


async def test_the_limits_hold_even_when_sent_together(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    public = without_token(auth_kind="none")
    created = await asyncio.gather(
        *(client.post(f"{agent_url}/integrations", json=public) for _ in range(12))
    )

    async def add_tools(names: range) -> list[Response]:
        bodies = [tool_body(integration["id"], name=f"tool_{n}") for n in names]
        return await asyncio.gather(*(client.post(f"{agent_url}/tools", json=b) for b in bodies))

    # Almost full before the race, so that everyone who does not wait sees free places
    assert {response.status_code for response in await add_tools(range(28))} == {201}
    tools = await add_tools(range(28, 38))

    # One of the ten integrations came from the fixture
    assert sorted(response.status_code for response in created) == [201] * 9 + [409] * 3
    assert sorted(response.status_code for response in tools) == [201] * 2 + [409] * 8
    refused = {problem(r)[1] for r in (*created, *tools) if r.status_code == 409}
    assert refused == {"too_many_integrations", "too_many_tools"}


async def test_an_unknown_agent_has_no_tools(client: AsyncClient) -> None:
    for resource in ("tools", "integrations"):
        assert (await client.get(f"/agents/{uuid4()}/{resource}")).status_code == 404


@asynccontextmanager
async def outside_api(app: FastAPI, answer: bytes) -> AsyncIterator[tuple[str, list[str]]]:
    """A server on this machine, in the place of the demo API, which is the only one allowed."""
    requests: list[str] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        requests.append((await reader.readuntil(b"\r\n\r\n")).decode())
        # While the API works, no connection to the database is waiting for it
        requests.append(str(app.state.session_factory.kw["bind"].pool.checkedout()))
        writer.write(answer)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    origin = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    settings = get_settings().model_copy(update={"demo_api_url": origin})
    app.dependency_overrides[get_settings] = lambda: settings
    pool = create_outbound(settings)
    app.dependency_overrides[get_outbound] = lambda: pool
    try:
        yield origin, requests
    finally:
        await pool.aclose()
        server.close()


async def test_calling_a_tool_uses_the_saved_token(
    app: FastAPI, client: AsyncClient, agent_url: str
) -> None:
    answer = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}"
    async with outside_api(app, answer) as (origin, requests):
        body = integration_body(base_url=f"{origin}/v1")
        saved = (await client.post(f"{agent_url}/integrations", json=body)).json()
        tool = (await client.post(f"{agent_url}/tools", json=tool_body(saved["id"]))).json()

        url = f"{agent_url}/tools/{tool['id']}/test"
        response = await client.post(url, json={"arguments": {"code": "MM-1"}})
        wrong = await client.post(url, json={})

    assert response.status_code == wrong.status_code == 200
    assert response.json() | {"duration_ms": 0} == {
        "outcome": "ok",
        "status": 200,
        "text": "{}",
        "truncated": False,
        "duration_ms": 0,
    }
    assert wrong.json()["outcome"] == "invalid_arguments"
    request, connections = requests  # the second call did not leave
    assert request.startswith("GET /v1/bookings/MM-1 HTTP/1.1\r\n")
    assert f"authorization: Bearer {TOKEN}\r\n" in request
    assert connections == "0"


async def test_an_internal_address_can_be_saved_but_not_called(
    client: AsyncClient, agent_url: str
) -> None:
    body = integration_body(base_url="https://10.0.0.1")
    saved = (await client.post(f"{agent_url}/integrations", json=body)).json()
    tool = (await client.post(f"{agent_url}/tools", json=tool_body(saved["id"]))).json()

    response = await client.post(
        f"{agent_url}/tools/{tool['id']}/test", json={"arguments": {"code": "1"}}
    )

    assert response.json()["outcome"] == "blocked"


async def test_a_tool_of_another_agent_cannot_be_called(
    client: AsyncClient, agent_url: str, integration: dict[str, Any]
) -> None:
    tool = (await client.post(f"{agent_url}/tools", json=tool_body(integration["id"]))).json()
    other = f"/agents/{(await create_agent(client))['id']}"

    for url in (f"{other}/tools/{tool['id']}/test", f"{agent_url}/tools/{uuid4()}/test"):
        assert problem(await client.post(url, json={})) == (404, "tool_not_found")
