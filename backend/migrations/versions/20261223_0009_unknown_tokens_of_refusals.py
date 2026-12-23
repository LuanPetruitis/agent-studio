"""accept refusals with an unknown number of tokens

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23 20:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Gemini blocks a message with an error, which does not count the tokens."""
    op.drop_constraint(op.f("ck_messages_input_tokens_known"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_input_tokens_known"),
        "messages",
        "CASE role WHEN 'assistant' THEN input_tokens IS NOT NULL "
        "OR outcome IN ('stopped', 'refused') ELSE input_tokens IS NULL END",
    )
    op.drop_constraint(op.f("ck_messages_output_tokens_known"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_output_tokens_known"),
        "messages",
        "CASE WHEN outcome = 'refused' THEN true "
        "ELSE (output_tokens IS NULL) = (role = 'user' OR outcome = 'stopped') END",
    )


def downgrade() -> None:
    """The old rules need numbers. The cost stays NULL, which says the zeros are not real."""
    op.execute("""
        UPDATE messages
        SET input_tokens = coalesce(input_tokens, 0), output_tokens = coalesce(output_tokens, 0)
        WHERE outcome = 'refused'
    """)
    op.drop_constraint(op.f("ck_messages_output_tokens_known"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_output_tokens_known"),
        "messages",
        "(output_tokens IS NULL) = (role = 'user' OR outcome = 'stopped')",
    )
    op.drop_constraint(op.f("ck_messages_input_tokens_known"), "messages")
    op.create_check_constraint(
        op.f("ck_messages_input_tokens_known"),
        "messages",
        "CASE role WHEN 'assistant' THEN input_tokens IS NOT NULL OR outcome = 'stopped' "
        "ELSE input_tokens IS NULL END",
    )
