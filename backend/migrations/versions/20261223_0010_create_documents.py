"""create documents

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 17:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=4), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.LargeBinary(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('pdf', 'docx', 'txt', 'md')", name=op.f("ck_documents_kind_allowed")
        ),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes = length(content)",
            name=op.f("ck_documents_size_matches"),
        ),
        sa.CheckConstraint(
            "length(content_hash) = 32", name=op.f("ck_documents_content_hash_length")
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
            name=op.f("fk_documents_agent_id_agents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        # Also the index that finds the documents of an agent: agent_id comes first
        sa.UniqueConstraint("agent_id", "content_hash", name="uq_documents_agent_id_content_hash"),
    )


def downgrade() -> None:
    """Remove the documents. Users would have to send the files again."""
    op.drop_table("documents")
