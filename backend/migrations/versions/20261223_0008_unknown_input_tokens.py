"""accept stopped answers with an unknown number of input tokens

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23 19:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """OpenAI counts the input only at the end, so a stopped answer never learns it."""
    op.drop_constraint(op.f("ck_messages_metrics_match_role"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_metrics_match_role"),
        "messages",
        "num_nulls(outcome, model, latency_ms) = CASE role WHEN 'assistant' THEN 0 ELSE 3 END",
    )
    op.create_check_constraint(
        op.f("ck_messages_input_tokens_known"),
        "messages",
        "CASE role WHEN 'assistant' THEN input_tokens IS NOT NULL OR outcome = 'stopped' "
        "ELSE input_tokens IS NULL END",
    )


def downgrade() -> None:
    """The old rule needs a number. The cost stays NULL, which says the zero is not real."""
    op.execute("""
        UPDATE messages SET input_tokens = 0
        WHERE role = 'assistant' AND input_tokens IS NULL
    """)
    op.drop_constraint(op.f("ck_messages_input_tokens_known"), "messages")
    op.drop_constraint(op.f("ck_messages_metrics_match_role"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_metrics_match_role"),
        "messages",
        "num_nulls(outcome, model, input_tokens, latency_ms) = "
        "CASE role WHEN 'assistant' THEN 0 ELSE 4 END",
    )
