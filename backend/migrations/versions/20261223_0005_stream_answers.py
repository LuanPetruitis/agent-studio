"""stream answers

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-23 09:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Accept answers stopped by the user and measure the wait for the first text."""
    op.add_column("messages", sa.Column("first_text_ms", sa.Integer(), nullable=True))
    # Autogenerate does not detect changes in CHECK constraints: these are written by hand
    op.drop_constraint(op.f("ck_messages_outcome_allowed"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_outcome_allowed"),
        "messages",
        "outcome IN ('complete', 'truncated', 'refused', 'stopped')",
    )
    op.drop_constraint(op.f("ck_messages_metrics_match_role"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_metrics_match_role"),
        "messages",
        "num_nulls(outcome, model, input_tokens, latency_ms) = "
        "CASE role WHEN 'assistant' THEN 0 ELSE 4 END",
    )
    op.create_check_constraint(
        op.f("ck_messages_output_tokens_known"),
        "messages",
        "(output_tokens IS NULL) = (role = 'user' OR outcome = 'stopped')",
    )


def downgrade() -> None:
    """The old rules do not know stopped answers: keep them as truncated ones."""
    op.drop_constraint(op.f("ck_messages_output_tokens_known"), "messages")
    # The cost stays NULL, which already says that the zero is not a real count
    op.execute("""
        UPDATE messages SET outcome = 'truncated', output_tokens = 0
        WHERE outcome = 'stopped'
    """)
    op.drop_constraint(op.f("ck_messages_metrics_match_role"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_metrics_match_role"),
        "messages",
        "num_nulls(outcome, model, input_tokens, output_tokens, latency_ms) = "
        "CASE role WHEN 'assistant' THEN 0 ELSE 5 END",
    )
    op.drop_constraint(op.f("ck_messages_outcome_allowed"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_outcome_allowed"),
        "messages",
        "outcome IN ('complete', 'truncated', 'refused')",
    )
    op.drop_column("messages", "first_text_ms")
