"""enable pgvector extension

Revision ID: 0001
Revises:
Create Date: 2026-12-22 15:58:46.947874

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable pgvector. Idempotent: the Docker init script may have done it already."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Remove pgvector. Fails on purpose if any column still uses the vector type."""
    op.execute("DROP EXTENSION IF EXISTS vector")
