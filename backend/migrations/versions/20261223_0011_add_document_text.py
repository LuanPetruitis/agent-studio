"""add the text of the documents

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 17:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Documents received before this stay without text."""
    op.add_column("documents", sa.Column("sections", postgresql.JSONB(), nullable=True))
    op.add_column(
        "documents",
        sa.Column("pages_without_text", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    """Remove the text. It can be extracted again from the original files."""
    op.drop_column("documents", "pages_without_text")
    op.drop_column("documents", "sections")
