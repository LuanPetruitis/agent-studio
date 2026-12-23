from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text

from app.core.config import get_settings
from app.llm.key_check import (
    KeyRejectedError,
    KeyWithoutPermissionError,
    ProviderUnavailableError,
    get_key_checker,
)
from app.models.provider_key import Provider

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app"),
]

FIRST = "sk-example-not-a-real-key-1111"
SECOND = "sk-example-not-a-real-key-2222"


class FakeChecker:
    """Stands in for the providers. No test may call the real ones."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.checked: list[tuple[str, str]] = []
        self.error: Exception | None = None
        self.busy_connections: list[int] = []

    async def __call__(self, provider: Provider, key: SecretStr) -> None:
        self.checked.append((provider, key.get_secret_value()))
        pool = self.app.state.session_factory.kw["bind"].pool
        self.busy_connections.append(pool.checkedout())
        if self.error:
            raise self.error


@pytest.fixture
def checker(app: FastAPI) -> FakeChecker:
    checker = FakeChecker(app)
    app.dependency_overrides[get_key_checker] = lambda: checker
    return checker


@pytest.fixture
async def ana(client: AsyncClient, checker: FakeChecker) -> AsyncClient:
    return await sign_up(client, "ana@example.com")


@pytest.fixture
async def bob(app: FastAPI, checker: FakeChecker) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield await sign_up(client, "bob@example.com")


async def sign_up(client: AsyncClient, email: str) -> AsyncClient:
    body = {"email": email, "password": "correct horse battery"}
    assert (await client.post("/auth/signup", json=body)).status_code == 201
    return client


async def shown(client: AsyncClient) -> list[tuple[str, str]]:
    keys = (await client.get("/provider-keys")).json()
    return [(key["provider"], key["last_four"]) for key in keys]


async def test_saves_a_key_that_works_and_never_shows_it_again(
    ana: AsyncClient, checker: FakeChecker
) -> None:
    response = await ana.put("/provider-keys/openai", json={"key": f" {FIRST}\n"})

    assert response.status_code == 200
    assert response.json().keys() == {"provider", "last_four", "saved_at"}
    assert checker.checked == [("openai", FIRST)]
    listed = await ana.get("/provider-keys")
    assert listed.json() == [response.json()]
    assert FIRST not in response.text + listed.text


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (KeyRejectedError(), 422, "key_rejected"),
        (KeyWithoutPermissionError(), 422, "key_without_permission"),
        (ProviderUnavailableError(), 502, "provider_unavailable"),
    ],
)
async def test_a_key_that_fails_does_not_replace_the_one_that_works(
    ana: AsyncClient, checker: FakeChecker, error: Exception, status: int, code: str
) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})
    checker.error = error

    response = await ana.put("/provider-keys/openai", json={"key": SECOND})

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert SECOND not in response.text
    assert await shown(ana) == [("openai", "1111")]


@pytest.mark.parametrize("key", ["", "short", "sk-example with spaces 1234"])
async def test_what_cannot_be_a_key_is_not_even_sent(
    ana: AsyncClient, checker: FakeChecker, key: str
) -> None:
    response = await ana.put("/provider-keys/openai", json={"key": key})

    assert (response.status_code, response.json()["code"]) == (422, "invalid_key_format")
    assert checker.checked == []


async def test_an_invalid_body_does_not_repeat_the_key(ana: AsyncClient) -> None:
    response = await ana.put("/provider-keys/openai", json={"api_key": FIRST})

    assert response.status_code == 422
    assert FIRST not in response.text


async def test_unknown_provider_is_refused(ana: AsyncClient, checker: FakeChecker) -> None:
    assert (await ana.put("/provider-keys/other", json={"key": FIRST})).status_code == 422
    assert checker.checked == []


async def test_tests_the_saved_key(ana: AsyncClient, checker: FakeChecker) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})
    checker.checked.clear()

    assert (await ana.post("/provider-keys/openai/test")).status_code == 204
    assert checker.checked == [("openai", FIRST)]

    checker.error = KeyRejectedError()  # revoked at the provider
    response = await ana.post("/provider-keys/openai/test")
    assert (response.status_code, response.json()["code"]) == (422, "key_rejected")
    assert await shown(ana) == [("openai", "1111")]


async def test_does_not_hold_a_database_connection_while_the_provider_answers(
    ana: AsyncClient, checker: FakeChecker
) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})
    await ana.post("/provider-keys/openai/test")

    assert checker.busy_connections == [0, 0]


async def test_removes_a_key(ana: AsyncClient) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})

    assert (await ana.delete("/provider-keys/openai")).status_code == 204
    assert await shown(ana) == []
    for response in (
        await ana.delete("/provider-keys/openai"),
        await ana.post("/provider-keys/openai/test"),
    ):
        assert (response.status_code, response.json()["code"]) == (404, "key_not_found")


async def test_the_keys_of_two_users_never_mix(
    ana: AsyncClient, bob: AsyncClient, checker: FakeChecker
) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})

    assert await shown(bob) == []
    assert (await bob.post("/provider-keys/openai/test")).status_code == 404
    assert (await bob.delete("/provider-keys/openai")).status_code == 404

    await bob.put("/provider-keys/openai", json={"key": SECOND})
    await bob.delete("/provider-keys/openai")
    assert await shown(ana) == [("openai", "1111")]


async def test_a_key_saved_with_a_lost_master_key_asks_to_be_saved_again(
    app: FastAPI, ana: AsyncClient
) -> None:
    await ana.put("/provider-keys/openai", json={"key": FIRST})
    async with app.state.session_factory() as session:
        await session.execute(text("UPDATE provider_keys SET encrypted_key = 'x'::bytea"))
        await session.commit()

    response = await ana.post("/provider-keys/openai/test")
    assert (response.status_code, response.json()["code"]) == (409, "key_unreadable")

    assert (await ana.put("/provider-keys/openai", json={"key": SECOND})).status_code == 200
    assert (await ana.post("/provider-keys/openai/test")).status_code == 204


async def test_without_a_master_key_the_reason_is_clear(
    ana: AsyncClient, checker: FakeChecker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_KEYS", "")
    get_settings.cache_clear()

    response = await ana.put("/provider-keys/openai", json={"key": FIRST})

    assert (response.status_code, response.json()["code"]) == (503, "vault_not_configured")
    assert checker.checked == []
    assert (await ana.get("/provider-keys")).status_code == 200
