"""Accept images, and count the pages read by the OCR.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-23 20:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_documents_kind_allowed"


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(op.f(NAME), "documents")
    op.create_check_constraint(
        op.f(NAME), "documents", "kind IN ('pdf', 'docx', 'txt', 'md', 'jpg', 'png')"
    )
    op.add_column(
        "documents",
        sa.Column("pages_from_images", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    """Fails if there are images: only their owners can decide to delete them."""
    op.drop_column("documents", "pages_from_images")
    op.drop_constraint(op.f(NAME), "documents")
    op.create_check_constraint(op.f(NAME), "documents", "kind IN ('pdf', 'docx', 'txt', 'md')")
