import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings

pytestmark = pytest.mark.integration


@pytest.mark.usefixtures("migrated_database", "running_app")
async def test_health_with_migrated_database(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"
    assert response.json()["pgvector_version"]


@pytest.mark.usefixtures("running_app")
async def test_health_before_migrations(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json()["database"] == "ok"
    assert response.json()["pgvector_version"] is None


async def test_health_with_unreachable_database(
    app: FastAPI, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # nothing listens on port 1, so the real driver gets a real connection error
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://user:pass@127.0.0.1:1/db")
    get_settings.cache_clear()

    async with app.router.lifespan_context(app):
        response = await client.get("/health")

    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"


@pytest.mark.usefixtures("migrated_database")
def test_models_match_migrations(alembic_config: Config) -> None:
    """Fail when a model changes and nobody creates the migration for it."""
    command.check(alembic_config)


@pytest.mark.usefixtures("running_app")
async def test_a_database_error_does_not_show_the_data(app: FastAPI) -> None:
    async with app.state.session_factory() as session:
        with pytest.raises(DBAPIError) as raised:
            await session.execute(text("SELECT * FROM missing WHERE x = :x"), {"x": "private"})

    assert "missing" in str(raised.value)  # still useful to investigate
    assert "private" not in str(raised.value)
