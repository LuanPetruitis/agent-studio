"""Finds the chunks that may answer a question, by meaning and by word.

The meaning finds "cachorro" in a text about pets. The words tell E-4027 from E-4072, which mean
almost the same to a model. See docs/decisoes/011 for the comparison that chose the formula.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.agents import get_agent
from app.services.embeddings import Embedder

# How much a chunk gains for having every word of the question. The similarity of two unrelated
# texts and of a good answer differ by about 0.3, so the words decide only between close ones
WORDS_WEIGHT = 0.1

# Compares with every chunk of the agent, without an index: 10 thousand take 0.2 second, and an
# approximate index could miss the right one
SEARCH = text(
    """
    WITH question AS (
        SELECT word FROM unnest(search_words(:question)) AS word
    ),
    found AS (
        SELECT chunks.id, word
        FROM chunks CROSS JOIN unnest(chunks.words) AS word
        WHERE chunks.agent_id = :agent_id AND word IN (SELECT word FROM question)
    ),
    -- a word that is in few chunks says more than one that is everywhere
    weights AS (
        SELECT word, ln(1 + (total - count(id) + 0.5) / (count(id) + 0.5)) AS weight
        FROM question
        LEFT JOIN found USING (word)
        CROSS JOIN (SELECT count(*) AS total FROM chunks WHERE agent_id = :agent_id) AS all_chunks
        GROUP BY word, total
    ),
    -- from 0 to 1: how much of the question is written in the chunk
    matches AS (
        SELECT id, sum(weight) / (SELECT sum(weight) FROM weights) AS written
        FROM found JOIN weights USING (word)
        GROUP BY id
    ),
    scored AS (
        SELECT
            chunks.id,
            1 - (chunks.embedding <=> CAST(:vector AS vector)) AS similarity,
            coalesce(matches.written, 0)::float8 AS written
        FROM chunks LEFT JOIN matches USING (id)
        WHERE chunks.agent_id = :agent_id
    )
    SELECT scored.id, similarity, written AS words, similarity + :weight * written AS score,
        documents.name AS document_name, chunks.document_id, chunks.position, chunks.text,
        chunks.headings, chunks.first_page, chunks.last_page
    FROM scored
    JOIN chunks USING (id)
    JOIN documents ON documents.id = chunks.document_id
    ORDER BY score DESC, chunks.document_id, chunks.position
    LIMIT :limit
    """
)


@dataclass(frozen=True)
class Result:
    id: UUID
    document_id: UUID
    document_name: str
    position: int
    text: str
    headings: list[str]
    first_page: int | None
    last_page: int | None
    # Why it was found
    similarity: float
    words: float
    score: float


async def search(
    session: AsyncSession,
    embedder: Embedder,
    workspace_id: UUID,
    agent_id: UUID,
    question: str,
    limit: int,
) -> list[Result]:
    """The best chunks first. There is always a "best", even when none has the answer."""
    await get_agent(session, workspace_id, agent_id)
    # Give the connection back while the model works
    await session.commit()
    [vector] = await embedder.embed([question])
    rows = await session.execute(
        SEARCH,
        {
            "question": question,
            "agent_id": agent_id,
            "vector": str(vector),
            "weight": WORDS_WEIGHT,
            "limit": limit,
        },
    )
    return [Result(**row) for row in rows.mappings()]
