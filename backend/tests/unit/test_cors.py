from httpx import AsyncClient

ALLOWED = "http://localhost:3000"


async def test_allows_the_frontend_origin(client: AsyncClient) -> None:
    response = await client.get("/openapi.json", headers={"Origin": ALLOWED})

    assert response.headers["access-control-allow-origin"] == ALLOWED


async def test_does_not_allow_other_origins(client: AsyncClient) -> None:
    response = await client.get("/openapi.json", headers={"Origin": "https://evil.example"})

    # The server still answers: it is the browser that blocks the page from reading it
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


async def test_preflight_rejects_methods_not_in_use(client: AsyncClient) -> None:
    response = await client.options(
        "/openapi.json",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "DELETE"},
    )

    assert response.status_code == 400


async def test_preflight_allows_saving_json(client: AsyncClient) -> None:
    response = await client.options(
        "/agents",
        headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
