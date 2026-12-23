from uuid import UUID

from fastapi import APIRouter, UploadFile, status

from app.core.database import SessionDep
from app.core.workspace import WorkspaceIdDep
from app.schemas.document import (
    ChunkResponse,
    DocumentResponse,
    DocumentTextResponse,
    SearchRequest,
    SearchResult,
    SectionResponse,
)
from app.services import documents as service
from app.services.embeddings import EmbedderDep
from app.services.search import search

router = APIRouter(prefix="/agents/{agent_id}/documents", tags=["documents"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_document(
    agent_id: UUID,
    file: UploadFile,
    session: SessionDep,
    workspace_id: WorkspaceIdDep,
) -> DocumentResponse:
    """Send a PDF, DOCX, TXT or MD file with up to 10 MB.

    The agent can use it when the status is "ready", a little later.
    """
    document = await service.add_document(
        # the type announced by the browser is ignored: anyone can write anything there
        session, workspace_id, agent_id, file.filename or "", await file.read()
    )  # fmt: skip
    return DocumentResponse.model_validate(document)


@router.get("")
async def list_documents(
    agent_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> list[DocumentResponse]:
    documents = await service.list_documents(session, workspace_id, agent_id)
    return [DocumentResponse.model_validate(document) for document in documents]


# POST: a question may be long and personal, and addresses are written in logs
@router.post("/search")
async def search_documents(
    agent_id: UUID,
    body: SearchRequest,
    session: SessionDep,
    embedder: EmbedderDep,
    workspace_id: WorkspaceIdDep,
) -> list[SearchResult]:
    """What the agent would read to answer this question."""
    results = await search(session, embedder, workspace_id, agent_id, body.question, body.limit)
    return [SearchResult.model_validate(result) for result in results]


@router.get("/{document_id}/text")
async def get_document_text(
    agent_id: UUID, document_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> DocumentTextResponse:
    """What the system could read. The agent will only know what appears here."""
    document, sections = await service.get_document_text(
        session, workspace_id, agent_id, document_id
    )
    return DocumentTextResponse(
        name=document.name,
        pages_without_text=document.pages_without_text,
        pages_from_images=document.pages_from_images,
        sections=[SectionResponse(**section) for section in sections],
    )


@router.get("/{document_id}/chunks")
async def list_chunks(
    agent_id: UUID, document_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> list[ChunkResponse]:
    """The pieces that the search will find, in the order of the document."""
    chunks = await service.list_chunks(session, workspace_id, agent_id, document_id)
    return [ChunkResponse.model_validate(chunk) for chunk in chunks]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    agent_id: UUID, document_id: UUID, session: SessionDep, workspace_id: WorkspaceIdDep
) -> None:
    await service.delete_document(session, workspace_id, agent_id, document_id)
