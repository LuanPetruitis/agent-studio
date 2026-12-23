from datetime import datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

DocumentKind = Literal["pdf", "docx", "txt", "md"]


class Document(Base):
    """A file that the agent can consult. It belongs to the agent, not to one of its versions."""

    __tablename__ = "documents"
    __table_args__ = (
        # The same file twice would appear twice in every search
        UniqueConstraint("agent_id", "content_hash", name="uq_documents_agent_id_content_hash"),
        # Target of the composite foreign key in Chunk
        UniqueConstraint("id", "agent_id", name="uq_documents_id_agent_id"),
        CheckConstraint("kind IN ('pdf', 'docx', 'txt', 'md')", name="kind_allowed"),
        CheckConstraint("size_bytes > 0 AND size_bytes = length(content)", name="size_matches"),
        CheckConstraint("length(content_hash) = 32", name="content_hash_length"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    # Only to be shown: never used as a path
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(4))
    size_bytes: Mapped[int]
    content_hash: Mapped[bytes] = mapped_column(LargeBinary)
    # Never loaded by accident: a list of documents would bring hundreds of megabytes
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, deferred_raiseload=True)
    # What could be read, in order. NULL: received before the system knew how to read
    sections: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB(none_as_null=True), deferred=True, deferred_raiseload=True
    )
    # Probably scanned pages: the agent will not know what they say
    pages_without_text: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
