"""add the tool calls behind each answer

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-29 13:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. The messages that already exist called nothing."""
    op.add_column(
        "messages",
        sa.Column("tool_calls", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_messages_tool_calls_only_from_agent"),
        "messages",
        "role = 'assistant' OR tool_calls = '[]'",
    )


def downgrade() -> None:
    """Remove the calls. The answers stay."""
    op.drop_constraint(op.f("ck_messages_tool_calls_only_from_agent"), "messages", type_="check")
    op.drop_column("messages", "tool_calls")
