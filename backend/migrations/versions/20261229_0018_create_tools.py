"""create integrations and tools

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-29 11:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "integrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("auth_kind", sa.String(length=10), nullable=False),
        sa.Column("auth_name", sa.String(length=100), nullable=True),
        sa.Column("encrypted_token", sa.LargeBinary(), nullable=True),
        sa.Column("token_last_four", sa.String(length=4), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "auth_kind IN ('none', 'bearer', 'header', 'query')",
            name=op.f("ck_integrations_auth_kind_allowed"),
        ),
        sa.CheckConstraint(
            "(auth_kind IN ('header', 'query')) = (auth_name IS NOT NULL)",
            name=op.f("ck_integrations_auth_name_matches"),
        ),
        sa.CheckConstraint(
            "(auth_kind = 'none') = (encrypted_token IS NULL)",
            name=op.f("ck_integrations_token_matches_auth_kind"),
        ),
        sa.CheckConstraint(
            "length(token_last_four) = 4", name=op.f("ck_integrations_token_last_four_length")
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
            name=op.f("fk_integrations_agent_id_agents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_integrations")),
        sa.UniqueConstraint("id", "agent_id", name="uq_integrations_id_agent_id"),
    )
    op.create_index(op.f("ix_integrations_agent_id"), "integrations", ["agent_id"])
    op.create_table(
        "tools",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("integration_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("method", sa.String(length=6), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("name ~ '^[a-z][a-z0-9_]{0,63}$'", name=op.f("ck_tools_name_format")),
        sa.CheckConstraint("method = 'GET'", name=op.f("ck_tools_method_allowed")),
        sa.CheckConstraint(
            "jsonb_typeof(parameters) = 'array'", name=op.f("ck_tools_parameters_is_a_list")
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agents.id"], name=op.f("fk_tools_agent_id_agents"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["integration_id", "agent_id"],
            ["integrations.id", "integrations.agent_id"],
            name="fk_tools_integration",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tools")),
        sa.UniqueConstraint("agent_id", "name", name="uq_tools_agent_id_name"),
    )
    op.create_index(op.f("ix_tools_integration_id"), "tools", ["integration_id"])


def downgrade() -> None:
    """Remove the tools and the saved tokens. Users would have to type them again."""
    op.drop_table("tools")
    op.drop_table("integrations")
