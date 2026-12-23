from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.workspace import get_workspace_id
from app.models import DEFAULT_WORKSPACE_ID
from tests.helpers import FakeEmbedder

BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def temporary_database_url() -> AsyncIterator[str]:
    """Create an empty `<name>_test` database and drop it at the end.

    The development database is never touched.
    """
    get_settings.cache_clear()
    url = make_url(str(get_settings().database_url))
    test_url = url.set(database=f"{url.database}_test")
    name = f'"{test_url.database}"'

    # CREATE/DROP DATABASE cannot run inside a transaction
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {name}"))

    yield test_url.render_as_string(hide_password=False)

    async with admin.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
    await admin.dispose()


@pytest.fixture
def alembic_config(temporary_database_url: str, monkeypatch: pytest.MonkeyPatch) -> Config:
    monkeypatch.setenv("DATABASE_URL", temporary_database_url)
    get_settings.cache_clear()
    return Config(BACKEND_DIR / "alembic.ini")


@pytest.fixture
def migrated_database(alembic_config: Config) -> Iterator[None]:
    """Apply every migration before the test and undo them after it."""
    command.upgrade(alembic_config, "head")
    yield
    command.downgrade(alembic_config, "base")


@pytest.fixture
async def running_app(app: FastAPI, alembic_config: Config) -> AsyncIterator[FastAPI]:
    """Run the app lifespan, so it opens a real connection pool on the test database."""
    async with app.router.lifespan_context(app):
        # The real model takes seconds to load. test_real_embeddings.py is the one that uses it
        app.state.embedder = FakeEmbedder()
        yield app


@pytest.fixture
def in_default_workspace(app: FastAPI) -> None:
    """Skip the login, for tests about other rules. test_isolation.py uses real accounts."""
    app.dependency_overrides[get_workspace_id] = lambda: DEFAULT_WORKSPACE_ID
