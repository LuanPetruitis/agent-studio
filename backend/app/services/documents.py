"""Documents that an agent can consult. Knows nothing about HTTP."""

import hashlib
from typing import Any
from uuid import UUID, uuid4

from anyio import to_thread
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.body_limit import MAX_FILE_BYTES
from app.models import Chunk, Document
from app.models.document import DocumentKind
from app.services.agents import get_agent
from app.services.files import check_content, clean_name, find_kind

MAX_DOCUMENTS = 50


class DocumentNotFoundError(Exception):
    """The agent has no such document."""


class NotReadYetError(Exception):
    """The document is still in the queue, or could not be read."""


class FileTooLargeError(Exception):
    """Above MAX_FILE_BYTES."""


class TooManyDocumentsError(Exception):
    """The agent already has MAX_DOCUMENTS."""


class DuplicateDocumentError(Exception):
    """The agent already has a file with this same content, maybe under another name."""

    def __init__(self, existing_name: str) -> None:
        super().__init__("Duplicate document")
        self.existing_name = existing_name


def _inspect(kind: DocumentKind, content: bytes) -> bytes:
    """Check the content and return its hash."""
    check_content(kind, content)
    return hashlib.sha256(content).digest()


async def add_document(
    session: AsyncSession,
    workspace_id: UUID,
    agent_id: UUID,
    name: str,
    content: bytes,
) -> Document:
    """Check and save the file. The worker does the slow part, see processing.py."""
    await get_agent(session, workspace_id, agent_id)
    # Give the connection back while the file is examined
    await session.commit()
    if len(content) > MAX_FILE_BYTES:
        raise FileTooLargeError
    name = clean_name(name)
    kind = find_kind(name)
    # In a thread: a big file takes long enough to delay every other request
    content_hash = await to_thread.run_sync(_inspect, kind, content)

    # Lock the agent: files sent together must not pass the limit or be saved twice
    await get_agent(session, workspace_id, agent_id, lock=True)
    existing_name = await session.scalar(
        select(Document.name).where(
            Document.agent_id == agent_id, Document.content_hash == content_hash
        )
    )
    if existing_name is not None:
        raise DuplicateDocumentError(existing_name)
    total = await session.scalar(
        select(func.count()).select_from(Document).where(Document.agent_id == agent_id)
    )
    if (total or 0) >= MAX_DOCUMENTS:
        raise TooManyDocumentsError

    document = Document(
        id=uuid4(),
        agent_id=agent_id,
        name=name,
        kind=kind,
        size_bytes=len(content),
        content_hash=content_hash,
        content=content,
    )
    session.add(document)
    await session.commit()
    return document


async def list_documents(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID
) -> list[Document]:
    await get_agent(session, workspace_id, agent_id)  # 404 instead of an empty list
    documents = await session.scalars(
        select(Document)
        .where(Document.agent_id == agent_id)
        .order_by(Document.created_at.desc(), Document.id)
    )
    return list(documents)


async def get_document_text(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, document_id: UUID
) -> tuple[Document, list[dict[str, Any]]]:
    await get_agent(session, workspace_id, agent_id)
    document = await session.scalar(
        select(Document)
        .where(Document.id == document_id, Document.agent_id == agent_id)
        .options(undefer(Document.sections))
    )
    if document is None:
        raise DocumentNotFoundError
    if document.status != "ready" or document.sections is None:
        raise NotReadYetError
    return document, document.sections


async def list_chunks(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, document_id: UUID
) -> list[Chunk]:
    await get_agent(session, workspace_id, agent_id)
    status = await session.scalar(
        select(Document.status).where(Document.id == document_id, Document.agent_id == agent_id)
    )
    if status is None:
        raise DocumentNotFoundError
    if status != "ready":
        raise NotReadYetError
    chunks = await session.scalars(
        select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.position)
    )
    return list(chunks)


async def delete_document(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, document_id: UUID
) -> None:
    await get_agent(session, workspace_id, agent_id)
    deleted = await session.scalar(
        delete(Document)
        .where(Document.id == document_id, Document.agent_id == agent_id)
        .returning(Document.id)
    )
    await session.commit()
    if deleted is None:
        raise DocumentNotFoundError
