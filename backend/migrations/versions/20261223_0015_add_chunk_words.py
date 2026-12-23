"""add the words of the chunks, to find codes and names

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-23 21:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema. The database fills the words of the chunks that already exist."""
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent WITH SCHEMA public")
    # Drops "de", "não", "você"... before the accents are removed, or they would not be recognized
    op.execute(
        "CREATE TEXT SEARCH DICTIONARY public.portuguese_stop_words"
        " (TEMPLATE = simple, STOPWORDS = portuguese, ACCEPT = false)"
    )
    op.execute("CREATE TEXT SEARCH CONFIGURATION public.portuguese_search (COPY = portuguese)")
    op.execute(
        "ALTER TEXT SEARCH CONFIGURATION public.portuguese_search"
        " ALTER MAPPING FOR asciiword, word, asciihword, hword, hword_asciipart, hword_part"
        " WITH public.portuguese_stop_words, public.unaccent, portuguese_stem"
    )
    # One function for both sides: a question and a chunk must be cut in the same way.
    # Without the hyphen, "E-4027" is not read as the negative number -4027.
    # The full names keep it working while a backup is restored
    op.execute(
        "CREATE FUNCTION public.search_words(content text) RETURNS text[]"
        " LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE"
        " RETURN tsvector_to_array(to_tsvector("
        "'public.portuguese_search'::regconfig, translate(content, '-/', '  ')))"
    )
    op.add_column(
        "chunks",
        sa.Column(
            "words",
            sa.ARRAY(sa.Text()),
            sa.Computed("search_words(headings::text || ' ' || text)", persisted=True),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove the words. They can be made again from the text."""
    op.drop_column("chunks", "words")
    op.execute("DROP FUNCTION public.search_words(text)")
    op.execute("DROP TEXT SEARCH CONFIGURATION public.portuguese_search")
    op.execute("DROP TEXT SEARCH DICTIONARY public.portuguese_stop_words")
    op.execute("DROP EXTENSION unaccent")
