import pytest
from httpx import AsyncClient


@pytest.mark.parametrize(
    ("origin", "blocked"),
    [
        ("http://localhost:3000", False),  # our page
        ("http://test", False),  # the API's own page, /docs
        (None, False),  # not a browser
        ("https://evil.example", True),
        ("http://localhost:3001", True),  # another project on the same computer
        ("null", True),  # a sandboxed frame or a local file
    ],
)
async def test_only_known_origins_can_change_something(
    client: AsyncClient, origin: str | None, blocked: bool
) -> None:
    headers = {"Origin": origin} if origin else {}

    # no such route: a request that gets through answers 404
    response = await client.post("/nothing", headers=headers)

    assert response.status_code == (403 if blocked else 404)


async def test_reading_is_left_to_cors(client: AsyncClient) -> None:
    response = await client.get("/openapi.json", headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
