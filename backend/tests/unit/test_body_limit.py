from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient, Response

from app.core.body_limit import DEFAULT_LIMIT, UPLOAD_LIMIT

UPLOAD = "/agents/a1/documents"


async def in_pieces(size: int) -> AsyncIterator[bytes]:
    """Without Content-Length: the server finds out the size only while it arrives."""
    while size > 0:
        yield b"x" * min(size, 65_536)
        size -= 65_536


@pytest.mark.parametrize("announced", [True, False])
@pytest.mark.parametrize(
    ("path", "limit", "code"),
    [
        ("/auth/login", DEFAULT_LIMIT, "request_too_large"),
        (UPLOAD, UPLOAD_LIMIT, "file_too_large"),
    ],
)
async def test_the_body_has_a_limit(
    client: AsyncClient, path: str, limit: int, code: str, announced: bool
) -> None:
    async def send(size: int) -> Response:
        content = b"x" * size if announced else in_pieces(size)
        headers = {"Content-Type": "multipart/form-data; boundary=b"}
        if path != UPLOAD:
            headers = {"Content-Type": "application/json"}
        return await client.post(path, content=content, headers=headers)

    refused = await send(limit + 1)
    assert (refused.status_code, refused.json()["code"]) == (413, code)
    assert (await send(limit)).status_code in (
        400,
        422,
    )  # read to the end, and then refused as nonsense


async def test_the_page_can_read_the_refusal(client: AsyncClient) -> None:
    origin = "http://localhost:3000"

    response = await client.post(
        "/auth/login",
        content=b"x" * (DEFAULT_LIMIT + 1),
        headers={"Origin": origin, "Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == origin
