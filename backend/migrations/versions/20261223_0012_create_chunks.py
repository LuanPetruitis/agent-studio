"""create chunks

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23 18:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Target of the composite foreign key in chunks
    op.create_unique_constraint("uq_documents_id_agent_id", "documents", ["id", "agent_id"])
    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("headings", postgresql.JSONB(), nullable=False),
        sa.Column("first_page", sa.Integer(), nullable=True),
        sa.Column("last_page", sa.Integer(), nullable=True),
        sa.CheckConstraint("position >= 0", name=op.f("ck_chunks_position_not_negative")),
        sa.CheckConstraint(
            "(first_page IS NULL AND last_page IS NULL)"
            " OR (first_page IS NOT NULL AND last_page IS NOT NULL AND first_page <= last_page)",
            name=op.f("ck_chunks_pages_in_order"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "agent_id"],
            ["documents.id", "documents.agent_id"],
            name="fk_chunks_document",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
        sa.UniqueConstraint("document_id", "position", name="uq_chunks_document_id_position"),
    )
    op.create_index(op.f("ix_chunks_agent_id"), "chunks", ["agent_id"])


def downgrade() -> None:
    """Remove the chunks. They can be made again from the text of the documents."""
    op.drop_table("chunks")
    op.drop_constraint("uq_documents_id_agent_id", "documents")
