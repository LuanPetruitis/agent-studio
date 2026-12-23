import asyncio
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import anyio
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text

from app import worker
from app.services import processing
from app.services.extraction import MAX_CHARACTERS
from app.services.processing import process_next
from tests.helpers import PDF, FakeEmbedder, build_pdf, create_agent, run_worker

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]


class SlowEmbedder(FakeEmbedder):
    """Stops in the middle of the work until the test lets it go."""

    def __init__(self) -> None:
        super().__init__()
        self.started, self.go = asyncio.Event(), asyncio.Event()

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.started.set()
        await self.go.wait()
        return await super().embed(texts)


class BrokenEmbedder(FakeEmbedder):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise RuntimeError("bug")


@pytest.fixture
async def url(client: AsyncClient) -> str:
    return f"/agents/{(await create_agent(client))['id']}/documents"


async def send(client: AsyncClient, url: str, name: str, content: bytes) -> dict[str, Any]:
    response = await client.post(url, files={"file": (name, content)})
    assert response.status_code == 201, response.text
    document: dict[str, Any] = response.json()
    return document


async def get_status(client: AsyncClient, url: str) -> tuple[str, str | None]:
    [document] = (await client.get(url)).json()
    return document["status"], document["error"]


async def run_sql(app: FastAPI, sql: str) -> Any:
    async with app.state.session_factory() as session:
        result = await session.execute(text(sql))
        await session.commit()
        return result.scalar() if result.returns_rows else None


async def expire(app: FastAPI) -> None:
    await run_sql(app, "UPDATE documents SET reserved_until = now() - interval '1 second'")


@pytest.mark.parametrize(
    ("name", "content", "error"),
    [
        ("scanned.pdf", build_pdf("", ""), "no_text"),
        ("book.txt", b"x" * (MAX_CHARACTERS + 1), "too_complex"),
        ("rules.pdf", b"%PDF-1.7 broken", "unreadable_file"),
    ],
)
async def test_a_problem_of_the_file_is_not_tried_again(
    app: FastAPI, client: AsyncClient, url: str, name: str, content: bytes, error: str
) -> None:
    await send(client, url, name, content)

    await run_worker(app)

    assert await get_status(client, url) == ("failed", error)
    assert await run_sql(app, "SELECT attempts FROM documents") == 1


async def test_the_oldest_comes_first_and_each_worker_gets_another(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    for name in ("first", "second", "third"):
        await send(client, url, f"{name}.txt", name.encode())
    slow, other = SlowEmbedder(), FakeEmbedder()

    async with asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        assert await process_next(app.state.session_factory, other)
        slow.go.set()

    assert (slow.texts, other.texts) == (["first"], ["second"])


async def test_workers_that_start_together_never_repeat_a_document(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    for i in range(8):
        await send(client, url, f"{i}.txt", b"%d" % i)
    embedder = FakeEmbedder()

    results = await asyncio.gather(
        *(process_next(app.state.session_factory, embedder) for _ in range(8))
    )

    assert all(results)
    assert sorted(embedder.texts) == [str(i) for i in range(8)]
    assert await run_sql(app, "SELECT max(attempts) FROM documents") == 1


async def test_a_document_of_a_dead_worker_is_taken_again(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        # the reservation protects the document while it is valid
        assert not await process_next(app.state.session_factory, FakeEmbedder())
        await expire(app)
        await run_worker(app)
        # the first one was only slow, and now finds out that it lost its place
        before = await run_sql(app, "SELECT id::text FROM chunks")
        slow.go.set()

    assert await get_status(client, url) == ("ready", None)
    assert await run_sql(app, "SELECT id::text FROM chunks") == before


async def test_a_slow_worker_cannot_save_over_the_one_that_replaced_it(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await send(client, url, "rules.pdf", PDF)
    slow, second = SlowEmbedder(), SlowEmbedder()

    async with asyncio.TaskGroup() as group:
        first = group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        await expire(app)
        group.create_task(process_next(app.state.session_factory, second))
        await second.started.wait()
        slow.go.set()
        await first
        assert await get_status(client, url) == ("processing", None)
        second.go.set()

    assert await get_status(client, url) == ("ready", None)


async def test_a_document_that_always_breaks_is_given_up(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await send(client, url, "rules.pdf", PDF)

    for _ in range(processing.MAX_ATTEMPTS):
        assert (await get_status(client, url))[1] is None
        assert await process_next(app.state.session_factory, BrokenEmbedder())
        # not at once: it waits for the reservation to expire
        assert not await process_next(app.state.session_factory, BrokenEmbedder())
        await expire(app)

    assert not await process_next(app.state.session_factory, FakeEmbedder())
    assert await get_status(client, url) == ("failed", "processing_failed")


async def test_a_long_work_keeps_its_reservation(
    app: FastAPI, client: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(processing, "RESERVATION", timedelta(seconds=0.5))
    monkeypatch.setattr(processing, "RENEW_SECONDS", 0.1)
    await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        await asyncio.sleep(1)
        assert not await process_next(app.state.session_factory, FakeEmbedder())
        slow.go.set()

    assert await get_status(client, url) == ("ready", None)


async def test_deleting_a_document_stops_the_work(
    app: FastAPI, client: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(processing, "RENEW_SECONDS", 0.1)
    document = await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        assert (await client.delete(f"{url}/{document['id']}")).status_code == 204
        # slow.go is never set: only the cancellation can end this

    assert await run_sql(app, "SELECT count(*) FROM chunks") == 0


async def test_a_document_deleted_at_the_last_moment_leaves_nothing(
    app: FastAPI, client: AsyncClient, url: str, caplog: pytest.LogCaptureFixture
) -> None:
    document = await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        await client.delete(f"{url}/{document['id']}")
        slow.go.set()

    assert (await client.get(url)).json() == []
    # an ordinary situation, not an error
    assert "Could not prepare" not in caplog.text
    assert await run_sql(app, "SELECT count(*) FROM chunks") == 0


async def test_turning_off_the_worker_gives_the_document_back(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with anyio.create_task_group() as group:
        group.start_soon(worker.work, app.state.session_factory, slow)
        await slow.started.wait()
        group.cancel_scope.cancel()

    assert await get_status(client, url) == ("queued", None)
    # an update of the system is not the fault of the file
    assert await run_sql(app, "SELECT attempts FROM documents") == 0
    await run_worker(app)
    assert await get_status(client, url) == ("ready", None)


async def test_the_worker_survives_without_the_database(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker, "PAUSE_SECONDS", 0)
    calls = 0

    async def failing(*_: object) -> bool:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise KeyError("a bug is not hidden")
        raise ConnectionRefusedError

    monkeypatch.setattr(worker, "process_next", failing)

    with pytest.raises(KeyError):
        await worker.work(app.state.session_factory, FakeEmbedder())
    assert calls == 3


async def test_no_database_connection_is_held_during_the_work(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    pool = app.state.session_factory.kw["bind"].pool
    await send(client, url, "rules.pdf", PDF)
    slow = SlowEmbedder()

    async with asyncio.TaskGroup() as group:
        group.create_task(process_next(app.state.session_factory, slow))
        await slow.started.wait()
        assert pool.checkedout() == 0
        slow.go.set()


async def test_documents_from_before_the_queue(
    app: FastAPI, client: AsyncClient, url: str, alembic_config: Config
) -> None:
    for name in ("complete", "without_vector", "without_chunks", "never_read"):
        await send(client, url, f"{name}.txt", name.encode())
    await run_worker(app)
    await asyncio.to_thread(command.downgrade, alembic_config, "0013")
    await run_sql(app, "UPDATE chunks SET embedding = NULL WHERE text = 'without_vector'")
    await run_sql(app, "DELETE FROM chunks WHERE text IN ('without_chunks', 'never_read')")
    await run_sql(app, "UPDATE documents SET sections = NULL WHERE name = 'never_read.txt'")

    await asyncio.to_thread(command.upgrade, alembic_config, "head")

    documents = (await client.get(url)).json()
    assert {document["name"]: document["status"] for document in documents} == {
        "complete.txt": "ready",
        "without_vector.txt": "queued",
        "without_chunks.txt": "queued",
        "never_read.txt": "queued",
    }
    await run_worker(app)
    assert {document["status"] for document in (await client.get(url)).json()} == {"ready"}
