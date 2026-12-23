"""Prepares documents in the background: reads, cuts and embeds them.

The documents table is the queue. A worker reserves a document for a short time and keeps
renewing it. If the worker dies, the reservation expires and the document is taken again.
"""

import logging
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any, cast
from uuid import UUID

from anyio import (
    CancelScope,
    create_task_group,
    get_cancelled_exc_class,
    sleep,
    to_thread,
)
from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Chunk, Document
from app.models.document import DocumentKind
from app.services.chunking import split_sections
from app.services.embeddings import Embedder, text_to_embed
from app.services.extraction import (
    NoTextError,
    ProtectedFileError,
    TooComplexError,
    UnreadableFileError,
)
from app.services.reading import read_file

logger = logging.getLogger(__name__)

RESERVATION = timedelta(minutes=1)
RENEW_SECONDS = 15.0
# A file that brings the worker down must not do it forever
MAX_ATTEMPTS = 3

# Problems of the file itself: trying again would give the same result
FILE_PROBLEMS: dict[type[Exception], str] = {
    NoTextError: "no_text",
    ProtectedFileError: "protected_file",
    UnreadableFileError: "unreadable_file",
    TooComplexError: "too_complex",
}

SessionFactory = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class Job:
    document_id: UUID
    agent_id: UUID
    kind: DocumentKind
    content: bytes
    # Also says who owns the reservation: a new one always has another number
    attempt: int


async def process_next(factory: SessionFactory, embedder: Embedder) -> bool:
    """Prepare the oldest document in the queue. False: there was nothing to do."""
    async with factory() as session:
        job = await _reserve(session)
    if job is None:
        return False
    async with create_task_group() as group:
        group.start_soon(_keep_reserved, factory, job, group.cancel_scope)
        try:
            await _prepare(factory, embedder, job)
        except get_cancelled_exc_class():
            # The worker is being turned off: the next one does not need to wait
            with CancelScope(shield=True):
                await _update(factory, job, status="queued", attempts=job.attempt - 1)
            raise
        except Exception:
            # The reservation expires by itself, and that is the pause before trying again
            logger.exception("Could not prepare document %s", job.document_id)
        group.cancel_scope.cancel()
    return True


async def _reserve(session: AsyncSession) -> Job | None:
    # The clock of the database, the only one that all workers share
    expired = and_(Document.status == "processing", Document.reserved_until < func.now())
    await session.execute(
        update(Document)
        .where(expired, Document.attempts >= MAX_ATTEMPTS)
        .values(status="failed", error="processing_failed", reserved_until=None)
    )
    oldest = (
        select(Document.id)
        .where(or_(Document.status == "queued", expired))
        .order_by(Document.created_at, Document.id)
        .limit(1)
        # Two workers never get the same document, and none waits for the other
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    row = (
        await session.execute(
            update(Document)
            .where(Document.id == oldest)
            .values(
                status="processing",
                attempts=Document.attempts + 1,
                reserved_until=func.now() + RESERVATION,
            )
            .returning(
                Document.id, Document.agent_id, Document.kind, Document.content, Document.attempts
            )
        )
    ).one_or_none()
    await session.commit()
    if row is None:
        return None
    return Job(row.id, row.agent_id, cast(DocumentKind, row.kind), row.content, row.attempts)


async def _keep_reserved(factory: SessionFactory, job: Job, work: CancelScope) -> None:
    while True:
        await sleep(RENEW_SECONDS)
        try:
            still_ours = await _update(factory, job, reserved_until=func.now() + RESERVATION)
        except Exception:
            # There is time for other tries before it expires
            logger.warning("Could not renew document %s", job.document_id, exc_info=True)
            continue
        if not still_ours:
            # Deleted by the user, or taken by another worker
            work.cancel()
            return


async def _prepare(factory: SessionFactory, embedder: Embedder, job: Job) -> None:
    try:
        extraction = await read_file(job.kind, job.content)
    except tuple(FILE_PROBLEMS) as problem:
        await _update(factory, job, status="failed", error=FILE_PROBLEMS[type(problem)])
        return
    chunks = await to_thread.run_sync(split_sections, extraction.sections)
    vectors = await embedder.embed([text_to_embed(chunk) for chunk in chunks])

    # All or nothing: a search never finds half of a document
    async with factory() as session:
        saved = await session.execute(
            update(Document)
            .where(_is_ours(job))
            .values(
                status="ready",
                reserved_until=None,
                sections=[asdict(section) for section in extraction.sections],
                pages_without_text=extraction.pages_without_text,
                pages_from_images=extraction.pages_from_images,
            )
            .returning(Document.id)
        )
        if saved.one_or_none() is None:
            return
        await session.execute(delete(Chunk).where(Chunk.document_id == job.document_id))
        session.add_all(
            Chunk(
                document_id=job.document_id,
                agent_id=job.agent_id,
                position=position,
                embedding=vector,
                **asdict(chunk),
            )
            for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        )
        await session.commit()


def _is_ours(job: Job) -> ColumnElement[bool]:
    return and_(
        Document.id == job.document_id,
        Document.status == "processing",
        Document.attempts == job.attempt,
    )


async def _update(factory: SessionFactory, job: Job, **values: Any) -> bool:
    """Change the document only if it is still ours. Outside "processing", nobody holds it."""
    if "status" in values:
        values["reserved_until"] = None
    async with factory() as session:
        changed = await session.scalar(
            update(Document).where(_is_ours(job)).values(**values).returning(Document.id)
        )
        await session.commit()
    return changed is not None
