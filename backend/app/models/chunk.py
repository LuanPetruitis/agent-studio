from uuid import UUID, uuid4

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Computed,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Chunk(Base):
    """A piece of a document. This is what the search finds and the model reads."""

    __tablename__ = "chunks"
    __table_args__ = (
        # Both columns together: every search filters by agent_id, so it can never be wrong
        ForeignKeyConstraint(
            ["document_id", "agent_id"],
            ["documents.id", "documents.agent_id"],
            name="fk_chunks_document",
            ondelete="CASCADE",
        ),
        UniqueConstraint("document_id", "position", name="uq_chunks_document_id_position"),
        CheckConstraint("position >= 0", name="position_not_negative"),
        CheckConstraint(
            "(first_page IS NULL AND last_page IS NULL)"
            " OR (first_page IS NOT NULL AND last_page IS NOT NULL AND first_page <= last_page)",
            name="pages_in_order",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID]
    agent_id: Mapped[UUID] = mapped_column(index=True)
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    headings: Mapped[list[str]] = mapped_column(JSONB)
    first_page: Mapped[int | None]
    last_page: Mapped[int | None]
    # The size belongs to the model: another model needs a migration and new vectors for all.
    embedding: Mapped[list[float]] = mapped_column(
        VECTOR(1024), deferred=True, deferred_raiseload=True
    )
    # Without accents and endings. Filled by the database, see migration 0015
    words: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        Computed("search_words(headings::text || ' ' || text)", persisted=True),
        deferred=True,
        deferred_raiseload=True,
    )
