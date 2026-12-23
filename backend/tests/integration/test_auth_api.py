import asyncio
from http.cookies import SimpleCookie
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text

from app.core.config import get_settings
from app.core.passwords import verify_password
from app.models import DEFAULT_WORKSPACE_ID

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app"),
]

ANA = {"email": "ana@example.com", "password": "correct horse battery"}


async def sql(app: FastAPI, query: str, **values: Any) -> list[Any]:
    async with app.state.session_factory() as session:
        result = await session.execute(text(query), values)
        rows = list(result) if result.returns_rows else []
        await session.commit()
        return rows


def session_cookie(response: Response) -> Any:
    cookie = SimpleCookie(response.headers["set-cookie"])
    return cookie["session"]


async def test_signing_up_signs_in(client: AsyncClient) -> None:
    created = await client.post("/auth/signup", json={**ANA, "email": "Ana@Example.com"})

    assert created.status_code == 201
    assert set(created.json()) == {"id", "email", "created_at"}
    assert created.json()["email"] == "ana@example.com"
    assert (await client.get("/auth/me")).json() == created.json()


async def test_the_cookie_is_protected(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    cookie = session_cookie(await client.post("/auth/signup", json=ANA))
    assert cookie["httponly"] is True
    assert cookie["samesite"] == "strict"
    assert cookie["path"] == "/"
    assert int(cookie["max-age"]) == 30 * 24 * 60 * 60
    assert not cookie["secure"]

    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    assert session_cookie(await client.post("/auth/login", json=ANA))["secure"] is True


async def test_the_database_has_neither_password_nor_token(
    app: FastAPI, client: AsyncClient
) -> None:
    token = session_cookie(await client.post("/auth/signup", json=ANA)).value

    saved = str(await sql(app, "SELECT * FROM users")) + str(
        await sql(app, "SELECT * FROM user_sessions")
    )

    assert len(token) >= 43  # 256 random bits
    assert ANA["password"] not in saved
    assert token not in saved


async def test_wrong_password_and_unknown_email_give_the_same_answer(client: AsyncClient) -> None:
    await client.post("/auth/signup", json=ANA)
    client.cookies.clear()

    wrong = await client.post("/auth/login", json={**ANA, "password": "wrong"})
    unknown = await client.post("/auth/login", json={**ANA, "email": "bob@example.com"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["code"] == "invalid_credentials"
    assert "set-cookie" not in wrong.headers
    assert (await client.get("/auth/me")).json()["code"] == "not_signed_in"


async def test_an_email_has_only_one_account(client: AsyncClient) -> None:
    responses = await asyncio.gather(
        *(client.post("/auth/signup", json=ANA) for _ in range(3)),
        client.post("/auth/signup", json={**ANA, "email": "ANA@example.com"}),
    )

    assert sorted(response.status_code for response in responses) == [201, 409, 409, 409]
    refused = next(response for response in responses if response.status_code == 409)
    assert refused.json()["code"] == "email_taken"


async def test_only_the_first_account_inherits_the_existing_data(
    app: FastAPI, client: AsyncClient
) -> None:
    emails = [f"user{number}@example.com" for number in range(4)]

    responses = await asyncio.gather(
        *(client.post("/auth/signup", json={**ANA, "email": email}) for email in emails)
    )

    assert {response.status_code for response in responses} == {201}
    workspaces = [row[0] for row in await sql(app, "SELECT workspace_id FROM users")]
    assert workspaces.count(DEFAULT_WORKSPACE_ID) == 1
    assert len(set(workspaces)) == 4


async def test_a_refused_account_leaves_no_workspace_behind(
    app: FastAPI, client: AsyncClient
) -> None:
    for _ in range(3):
        await client.post("/auth/signup", json=ANA)

    assert (await sql(app, "SELECT count(*) FROM workspaces"))[0][0] == 1


async def test_signing_out_ends_only_this_session(app: FastAPI, client: AsyncClient) -> None:
    old = session_cookie(await client.post("/auth/signup", json=ANA)).value
    await client.post("/auth/login", json=ANA)

    response = await client.post("/auth/logout")

    assert response.status_code == 204
    assert (await client.get("/auth/me")).status_code == 401
    # someone who copied the cookie of the other browser before still needs that one
    client.cookies.clear()
    assert (await client.get("/auth/me", headers={"Cookie": f"session={old}"})).status_code == 200
    assert (await client.post("/auth/logout")).status_code == 204  # nothing to end


async def test_an_ended_session_cannot_be_used_again(client: AsyncClient) -> None:
    token = session_cookie(await client.post("/auth/signup", json=ANA)).value
    await client.post("/auth/logout")

    # the browser forgot the cookie, but a copy of it must not work either
    copied = await client.get("/auth/me", headers={"Cookie": f"session={token}"})

    assert copied.status_code == 401


async def test_sessions_expire_and_the_old_ones_are_removed(
    app: FastAPI, client: AsyncClient
) -> None:
    await client.post("/auth/signup", json=ANA)
    days = await sql(app, "SELECT extract(day FROM expires_at - created_at) FROM user_sessions")
    assert days[0][0] == 30

    await sql(app, "UPDATE user_sessions SET expires_at = now()")
    assert (await client.get("/auth/me")).status_code == 401

    await client.post("/auth/login", json=ANA)
    assert (await sql(app, "SELECT count(*) FROM user_sessions"))[0][0] == 1


async def test_signing_in_updates_an_old_hash(app: FastAPI, client: AsyncClient) -> None:
    await client.post("/auth/signup", json=ANA)
    old = PasswordHasher(time_cost=1).hash(ANA["password"])
    await sql(app, "UPDATE users SET password_hash = :hash", hash=old)

    for _ in range(2):
        assert (await client.post("/auth/login", json=ANA)).status_code == 200

    assert "t=3" in (await sql(app, "SELECT password_hash FROM users"))[0][0]


@pytest.mark.parametrize(
    "change",
    [
        {"email": "not an email"},
        {"password": "qwerty"},
        {"password": "x" * 129},
        {"is_admin": True},
    ],
)
async def test_invalid_accounts_are_refused_without_repeating_the_password(
    client: AsyncClient, change: dict[str, Any]
) -> None:
    data = {**ANA, **change}

    response = await client.post("/auth/signup", json=data)

    assert response.status_code == 422
    assert str(data["password"]) not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", *change]


async def test_the_page_can_send_the_cookie(client: AsyncClient) -> None:
    response = await client.get("/auth/me", headers={"Origin": "http://localhost:3000"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.parametrize("route", ["/auth/signup", "/auth/login"])
async def test_half_a_character_in_the_password_is_refused(client: AsyncClient, route: str) -> None:
    body = r'{"email": "ana@example.com", "password": "correct horse \ud800"}'

    response = await client.post(route, content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]
    assert "correct horse" not in response.text


@pytest.mark.parametrize("email", ["ana@example.com", "nobody@example.com"])
async def test_no_database_connection_is_held_while_the_password_is_checked(
    app: FastAPI, client: AsyncClient, monkeypatch: pytest.MonkeyPatch, email: str
) -> None:
    await client.post("/auth/signup", json=ANA)
    pool = app.state.session_factory.kw["bind"].pool
    in_use: list[int] = []

    async def watching(password_hash: str | None, password: str) -> bool:
        in_use.append(pool.checkedout())
        return await verify_password(password_hash, password)

    monkeypatch.setattr("app.services.auth.verify_password", watching)

    await client.post("/auth/login", json={**ANA, "email": email})

    assert in_use == [0]
