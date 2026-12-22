"""create agent tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22 16:58:00.254792

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
    )
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("current_version_id", sa.Uuid(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_agents_slug_format")),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_agents_workspace_id_workspaces")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agents")),
        sa.UniqueConstraint("workspace_id", "slug", name="uq_agents_workspace_id_slug"),
    )
    op.create_table(
        "agent_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("tone", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=35), nullable=False),
        sa.Column("welcome_message", sa.Text(), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("effort", sa.String(length=10), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "effort IN ('low', 'medium', 'high', 'xhigh', 'max')",
            name=op.f("ck_agent_versions_effort_allowed"),
        ),
        sa.CheckConstraint("max_tokens > 0", name=op.f("ck_agent_versions_max_tokens_positive")),
        sa.CheckConstraint("number > 0", name=op.f("ck_agent_versions_number_positive")),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
            name=op.f("fk_agent_versions_agent_id_agents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_versions")),
        sa.UniqueConstraint("agent_id", "id", name="uq_agent_versions_agent_id_id"),
        sa.UniqueConstraint("agent_id", "number", name="uq_agent_versions_agent_id_number"),
    )
    # agents and agent_versions reference each other, so this key needs both tables to exist.
    # Autogenerate puts it inside create_table, where Alembic silently ignores it.
    op.create_foreign_key(
        "fk_agents_current_version",
        "agents",
        "agent_versions",
        ["id", "current_version_id"],
        ["agent_id", "id"],
        deferrable=True,
        initially="DEFERRED",
    )

    # Autogenerate does not know about triggers: this one keeps versions immutable
    op.execute("""
        CREATE FUNCTION reject_agent_version_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'agent_versions rows are immutable, create a new version instead'
                USING ERRCODE = 'restrict_violation';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER agent_versions_immutable
        BEFORE UPDATE ON agent_versions
        FOR EACH ROW EXECUTE FUNCTION reject_agent_version_update()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_agents_current_version", "agents", type_="foreignkey")
    op.drop_table("agent_versions")
    op.execute("DROP FUNCTION reject_agent_version_update()")
    op.drop_table("agents")
    op.drop_table("workspaces")
