import base64
from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.main import create_app

# Never the one in .env
TEST_VAULT_KEY = base64.b64encode(b"0" * 32).decode()


@pytest.fixture(autouse=True)
def fresh_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Settings are cached per process; clear them so tests never affect each other."""
    # Overrides the real key of .env: no test may ever spend money
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VAULT_KEYS", TEST_VAULT_KEY)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Call the app in memory: no server, no network port."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
