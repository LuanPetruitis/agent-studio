"""add the embedding of the chunks

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 19:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. Chunks made before this stay without a vector."""
    op.add_column("chunks", sa.Column("embedding", VECTOR(1024), nullable=True))


def downgrade() -> None:
    """Remove the vectors. They can be made again from the text of the chunks."""
    op.drop_column("chunks", "embedding")
