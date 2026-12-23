"""Documents that an agent can consult. Knows nothing about HTTP."""

import hashlib
from dataclasses import asdict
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
from app.services.chunking import split_sections
from app.services.embeddings import Embedder, text_to_embed
from app.services.files import check_content, clean_name, find_kind
from app.services.reading import read_file

MAX_DOCUMENTS = 50


class DocumentNotFoundError(Exception):
    """The agent has no such document."""


class NotReadYetError(Exception):
    """The document was received before the system knew how to read."""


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
    embedder: Embedder,
    workspace_id: UUID,
    agent_id: UUID,
    name: str,
    content: bytes,
) -> Document:
    await get_agent(session, workspace_id, agent_id)
    # Give the connection back while the file is examined
    await session.commit()
    if len(content) > MAX_FILE_BYTES:
        raise FileTooLargeError
    name = clean_name(name)
    kind = find_kind(name)
    # In a thread: a big file takes long enough to delay every other request
    content_hash = await to_thread.run_sync(_inspect, kind, content)
    extraction = await read_file(kind, content)
    chunks = await to_thread.run_sync(split_sections, extraction.sections)
    vectors = await embedder.embed([text_to_embed(chunk) for chunk in chunks])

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
        sections=[asdict(section) for section in extraction.sections],
        pages_without_text=extraction.pages_without_text,
    )
    session.add(document)
    await session.flush()  # the chunks point to the document
    session.add_all(
        Chunk(
            document_id=document.id,
            agent_id=agent_id,
            position=position,
            embedding=vector,
            **asdict(chunk),
        )
        for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
    )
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
    if document.sections is None:
        raise NotReadYetError
    return document, document.sections


async def list_chunks(
    session: AsyncSession, workspace_id: UUID, agent_id: UUID, document_id: UUID
) -> list[Chunk]:
    await get_agent(session, workspace_id, agent_id)
    found = await session.scalar(
        select(Document.id).where(Document.id == document_id, Document.agent_id == agent_id)
    )
    if found is None:
        raise DocumentNotFoundError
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
