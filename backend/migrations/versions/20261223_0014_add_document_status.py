"""add the status of the documents, which makes the table a queue

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-23 20:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Documents without all their vectors go to the queue."""
    op.add_column("documents", sa.Column("status", sa.String(10), server_default="queued"))
    op.add_column("documents", sa.Column("error", sa.String(40)))
    op.add_column("documents", sa.Column("attempts", sa.Integer(), server_default="0"))
    op.add_column("documents", sa.Column("reserved_until", sa.DateTime(timezone=True)))
    op.execute(
        "UPDATE documents SET status = 'ready' WHERE sections IS NOT NULL"
        " AND EXISTS (SELECT FROM chunks WHERE document_id = documents.id)"
        " AND NOT EXISTS"
        " (SELECT FROM chunks WHERE document_id = documents.id AND embedding IS NULL)"
    )
    # They come back with a vector, as soon as the worker takes the document
    op.execute("DELETE FROM chunks WHERE embedding IS NULL")
    op.alter_column("chunks", "embedding", nullable=False)
    op.alter_column("documents", "status", nullable=False)
    op.alter_column("documents", "attempts", nullable=False)
    op.create_check_constraint(
        "status_allowed", "documents", "status IN ('queued', 'processing', 'ready', 'failed')"
    )
    op.create_check_constraint(
        "error_only_when_failed", "documents", "(status = 'failed') = (error IS NOT NULL)"
    )
    op.create_check_constraint(
        "reserved_only_when_processing",
        "documents",
        "(status = 'processing') = (reserved_until IS NOT NULL)",
    )
    op.create_check_constraint(
        "ready_has_text", "documents", "status <> 'ready' OR sections IS NOT NULL"
    )
    # Only what is waiting: the index stays small, however many documents there are
    op.create_index(
        "ix_documents_queue",
        "documents",
        ["created_at", "id"],
        postgresql_where=sa.text("status IN ('queued', 'processing')"),
    )


def downgrade() -> None:
    """Remove the status. A document that is not ready looks like one that was never read."""
    op.drop_index("ix_documents_queue", "documents")
    for name in (
        "ready_has_text",
        "reserved_only_when_processing",
        "error_only_when_failed",
        "status_allowed",
    ):
        op.drop_constraint(op.f(f"ck_documents_{name}"), "documents")
    op.alter_column("chunks", "embedding", nullable=True)
    for column in ("reserved_until", "attempts", "error", "status"):
        op.drop_column("documents", column)
