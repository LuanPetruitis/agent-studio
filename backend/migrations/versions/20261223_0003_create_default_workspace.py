"""create default workspace

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23 09:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the single workspace used until login exists."""
    op.execute("""
        INSERT INTO workspaces (id, name)
        VALUES ('00000000-0000-0000-0000-000000000001', 'Default')
        ON CONFLICT (id) DO NOTHING
    """)


def downgrade() -> None:
    """Remove it only when empty: undoing a migration must not delete the user's agents."""
    op.execute("""
        DELETE FROM workspaces
        WHERE id = '00000000-0000-0000-0000-000000000001'
        AND NOT EXISTS (SELECT 1 FROM agents WHERE workspace_id = workspaces.id)
    """)
