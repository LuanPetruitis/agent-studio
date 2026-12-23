from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.document import DocumentKind, DocumentStatus
from app.schemas.agent import SafeText


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    kind: DocumentKind
    size_bytes: int
    status: DocumentStatus
    # Only when it failed
    error: str | None
    pages_without_text: int
    pages_from_images: int
    created_at: datetime


class SectionResponse(BaseModel):
    text: str
    page: int | None
    headings: list[str]


class DocumentTextResponse(BaseModel):
    name: str
    pages_without_text: int
    pages_from_images: int
    sections: list[SectionResponse]


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    text: str
    headings: list[str]
    first_page: int | None
    last_page: int | None


class SearchRequest(BaseModel):
    question: SafeText = Field(pattern=r"\S", max_length=10_000)
    # Up to 8 thousand characters: the right chunk is often not among the first ones
    limit: int = Field(default=10, ge=1, le=20)


class SearchResult(ChunkResponse):
    document_id: UUID
    document_name: str
    # Why it was found: the meaning, the part of the question written in it, and both together
    similarity: float
    words: float
    score: float
