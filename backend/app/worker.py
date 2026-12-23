"""Prepares the documents in the queue. Run it with `uv run python -m app.worker`.

It is a separate process: a heavy document must not delay the answers of the API.
"""

import logging
import signal
import tempfile
from pathlib import Path

import anyio
from sqlalchemy.exc import SQLAlchemyError
from watchfiles import run_process

from app.core.config import BACKEND_DIR, get_settings
from app.core.database import create_engine, create_session_factory
from app.services.embeddings import Embedder, LocalEmbedder
from app.services.processing import SessionFactory, process_next

logger = logging.getLogger(__name__)

PAUSE_SECONDS = 1.0
# The health check looks at the date of this file
ALIVE_FILE = Path(tempfile.gettempdir()) / "agent-studio-worker-alive"


async def work(factory: SessionFactory, embedder: Embedder) -> None:
    while True:
        try:
            worked = await process_next(factory, embedder)
        except (SQLAlchemyError, OSError):
            logger.warning("The database is not available", exc_info=True)
            worked = False
        if not worked:
            await anyio.sleep(PAUSE_SECONDS)


async def show_alive() -> None:
    while True:
        await anyio.to_thread.run_sync(ALIVE_FILE.touch)
        await anyio.sleep(5)


async def main() -> None:
    settings = get_settings()
    engine = create_engine(settings)
    try:
        # Both signals: Docker sends one, Ctrl+C sends the other
        with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
            async with anyio.create_task_group() as group:
                group.start_soon(show_alive)
                group.start_soon(
                    work,
                    create_session_factory(engine),
                    LocalEmbedder(settings.embedding_model_dir),
                )
                logger.info("Waiting for documents")
                async for _ in signals:
                    group.cancel_scope.cancel()
                    break
    finally:
        await engine.dispose()


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    anyio.run(main)


if __name__ == "__main__":
    if get_settings().environment == "development":
        # Like the API, start again when the code changes
        run_process(BACKEND_DIR / "app", target=run)
    else:
        run()
