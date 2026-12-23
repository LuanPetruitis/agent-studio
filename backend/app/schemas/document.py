from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.document import DocumentKind, DocumentStatus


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
    created_at: datetime


class SectionResponse(BaseModel):
    text: str
    page: int | None
    headings: list[str]


class DocumentTextResponse(BaseModel):
    name: str
    pages_without_text: int
    sections: list[SectionResponse]


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    text: str
    headings: list[str]
    first_page: int | None
    last_page: int | None
