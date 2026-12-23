"""add the sources that each answer cites

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-23 22:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. The messages that already exist cite nothing."""
    op.add_column(
        "messages",
        sa.Column("sources", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_messages_sources_only_from_agent"),
        "messages",
        "role = 'assistant' OR sources = '[]'",
    )


def downgrade() -> None:
    """Remove the sources. The numbers stay in the text of the answers."""
    op.drop_constraint(op.f("ck_messages_sources_only_from_agent"), "messages", type_="check")
    op.drop_column("messages", "sources")
