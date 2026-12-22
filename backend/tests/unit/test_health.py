from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session


@pytest.fixture
def session(app: FastAPI) -> AsyncMock:
    """Replace the real database session and settings with test doubles."""
    session = AsyncMock(spec=AsyncSession)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_settings] = lambda: Settings.model_construct(environment="test")
    return session


async def test_healthy(client: AsyncClient, session: AsyncMock) -> None:
    session.scalar.return_value = "1.0.0"

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "environment": "test",
        "database": "ok",
        "pgvector_version": "1.0.0",
    }


async def test_unavailable_without_pgvector(client: AsyncClient, session: AsyncMock) -> None:
    session.scalar.return_value = None

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
    assert response.json()["database"] == "ok"


@pytest.mark.parametrize(
    "error",
    [
        ConnectionRefusedError("secret-host refused"),
        TimeoutError("secret-host timed out"),
        OperationalError("SELECT 1", {}, Exception("secret-host closed the connection")),
    ],
)
async def test_unavailable_when_database_fails(
    client: AsyncClient, session: AsyncMock, error: Exception
) -> None:
    session.scalar.side_effect = error

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"
    assert "secret-host" not in response.text
