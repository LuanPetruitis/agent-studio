"""Measures the search with questions about real documents. Needs the database and the model.

uv run python -m evals.measure_search [--sizes 800:100 1600:200] [--failures]

It uses the search of the system, in a temporary database that is dropped at the end.
"""

import argparse
import asyncio
import fnmatch
import hashlib
import json
import math
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

import numpy as np
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import BACKEND_DIR, get_settings
from app.core.database import create_session_factory
from app.models import DEFAULT_WORKSPACE_ID, Chunk, Document
from app.schemas.agent import AgentCreate, NewAgentConfig
from app.services.agents import create_agent
from app.services.chunking import MAX_CHARACTERS, OVERLAP_CHARACTERS, split_sections
from app.services.embeddings import Embedder, LocalEmbedder, text_to_embed
from app.services.extraction import extract
from app.services.search import Result, search

QUESTIONS = Path(__file__).with_name("search_questions_pt.json")
VECTORS = BACKEND_DIR / ".models" / "eval-vectors"
# How much text the model would read. It makes the comparison fair: five big chunks have more
# text than five small ones
BUDGET = 8_000


# All the chunks of the agent, from the best to the worst
Ask = Callable[[str], Awaitable[list[Result]]]


@dataclass(frozen=True)
class Question:
    type: str
    question: str
    answers: list[str]


@dataclass(frozen=True)
class Score:
    """How well one question went."""

    position: int | None  # of the first right chunk, from 1
    within_budget: bool


def one_line(content: str) -> str:
    return " ".join(content.split())


def score(question: Question, results: Sequence[Result]) -> Score:
    position, used = None, 0
    for number, result in enumerate(results, start=1):
        used += len(result.text)
        if any(answer in one_line(result.text) for answer in question.answers):
            position = number
            break
    return Score(position, position is not None and used <= BUDGET)


def interval(right: int, total: int) -> tuple[float, float]:
    """Wilson: where the real rate probably is (95%). Few questions give a wide interval."""
    z = 1.96
    rate = right / total
    center = (rate + z**2 / (2 * total)) / (1 + z**2 / total)
    margin = z * math.sqrt(rate * (1 - rate) / total + z**2 / (4 * total**2)) / (1 + z**2 / total)
    return max(0.0, center - margin), min(1.0, center + margin)


def by_rank_fusion(results: list[Result]) -> Callable[[Result], float]:
    """The usual recipe, to compare: only the positions in the two lists matter."""

    def positions(value: Callable[[Result], float]) -> dict[float, int]:
        ordered = sorted((value(result) for result in results), reverse=True)
        return {v: i for i, v in reversed(list(enumerate(ordered, start=1)))}

    meaning, words = positions(lambda r: r.similarity), positions(lambda r: r.words)
    return lambda r: (
        1 / (60 + meaning[r.similarity]) + (1 / (60 + words[r.words]) if r.words else 0)
    )


def orders(results: list[Result]) -> dict[str, Callable[[Result], float]]:
    return {
        "meaning": lambda r: r.similarity,
        "words": lambda r: r.words,
        "rank fusion": by_rank_fusion(results),
        "system": lambda r: r.score,
    }


class CachedEmbedder:
    """The same text always gives the same vector, and making them is the slow part."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        VECTORS.mkdir(parents=True, exist_ok=True)

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = []
        for content in texts:
            file = VECTORS / f"{hashlib.sha256(content.encode()).hexdigest()}.npy"
            if not file.exists():
                np.save(file, (await self._embedder.embed([content]))[0])
            vectors.append([float(number) for number in np.load(file)])
        return vectors


def read_documents(revision: str, patterns: list[str]) -> dict[str, bytes]:
    """From a fixed revision: the documents change, and the questions are about these."""

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", "-C", str(BACKEND_DIR.parent), *args], capture_output=True, check=True
        ).stdout

    names = git("ls-tree", "-r", "--name-only", revision).decode().splitlines()
    return {
        name: git("show", f"{revision}:{name}")
        for name in names
        if any(fnmatch.fnmatch(name, pattern) for pattern in patterns)
    }


@asynccontextmanager
async def temporary_database() -> AsyncIterator[AsyncSession]:
    url = make_url(str(get_settings().database_url))
    name = f"{url.database}_eval"
    own_url = url.set(database=name)
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    engine = create_async_engine(own_url)
    try:
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await connection.execute(text(f'CREATE DATABASE "{name}"'))
        await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=os.environ | {"DATABASE_URL": own_url.render_as_string(hide_password=False)},
            check=True,
            capture_output=True,
        )
        async with create_session_factory(engine)() as session:
            yield session
    finally:
        await engine.dispose()
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


async def add_documents(
    session: AsyncSession, embedder: Embedder, documents: dict[str, bytes], size: int, overlap: int
) -> tuple[Ask, int]:
    """Give them to a new agent, cut in this size. Returns how to ask, and how many chunks."""
    agent, _ = await create_agent(
        session,
        DEFAULT_WORKSPACE_ID,
        AgentCreate(name="Eval", config=NewAgentConfig(system_prompt="Eval")),
    )
    total = 0
    for name, content in documents.items():
        extraction = extract("md", content)
        document = Document(
            id=uuid4(),
            agent_id=agent.id,
            name=name,
            kind="md",
            size_bytes=len(content),
            content_hash=hashlib.sha256(content).digest(),
            content=content,
            status="ready",
            sections=[asdict(section) for section in extraction.sections],
        )
        session.add(document)
        await session.flush()
        chunks = split_sections(extraction.sections, size, overlap)
        vectors = await embedder.embed([text_to_embed(chunk) for chunk in chunks])
        session.add_all(
            Chunk(
                document_id=document.id,
                agent_id=agent.id,
                position=position,
                embedding=vector,
                **asdict(chunk),
            )
            for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        )
        total += len(chunks)
    await session.commit()

    async def ask(question: str) -> list[Result]:
        return await search(session, embedder, DEFAULT_WORKSPACE_ID, agent.id, question, total)

    return ask, total


def report(name: str, scores: list[Score]) -> None:
    total = len(scores)
    first = sum(s.position == 1 for s in scores)
    top5 = sum(s.position is not None and s.position <= 5 for s in scores)
    budget = sum(s.within_budget for s in scores)
    mrr = sum(1 / s.position for s in scores if s.position) / total
    low, high = interval(top5, total)
    print(
        f"{name:14} first {first / total:4.0%}  top 5 {top5 / total:4.0%} ({low:.0%} to {high:.0%})"
        f"  in {BUDGET} characters {budget / total:4.0%}  MRR {mrr:.2f}"
    )


def report_unanswerable(best: dict[bool, list[float]]) -> None:
    """The search always finds something. Does the score tell when it is useless?"""
    with_answer, without = sorted(best[True]), sorted(best[False])
    print("\nBest similarity of each question")
    for name, values in (("with answer", with_answer), ("without", without)):
        low, middle, high = np.percentile(values, [0, 50, 100])
        print(f"  {name:12} from {low:.2f} to {high:.2f}, middle {middle:.2f}")
    print("  limit   answerable questions lost   useless searches avoided")
    for limit in np.arange(0.40, 0.56, 0.025):
        lost = np.mean([value < limit for value in with_answer])
        avoided = np.mean([value < limit for value in without])
        print(f"  {limit:.3f}   {lost:25.0%}   {avoided:24.0%}")


def compare(before: list[Score], after: list[Score]) -> None:
    """The same questions in both: only the ones that changed say something."""
    changes = {
        "first": [(b.position == 1, a.position == 1) for b, a in zip(before, after, strict=True)],
        f"in {BUDGET} characters": [
            (b.within_budget, a.within_budget) for b, a in zip(before, after, strict=True)
        ],
    }
    for name, pairs in changes.items():
        print(f"  {name}: {pairs.count((False, True))} better, {pairs.count((True, False))} worse")


async def measure(ask: Ask, questions: list[Question], failures: bool) -> list[Score]:
    """Print the results and return the scores of the system."""
    scores: dict[str, list[tuple[Question, Score]]] = {}
    best: dict[bool, list[float]] = {True: [], False: []}
    for question in questions:
        results = await ask(question.question)
        best[bool(question.answers)].append(max(result.similarity for result in results))
        if not question.answers:
            continue
        for name, value in orders(results).items():
            ordered = sorted(results, key=value, reverse=True)
            result = score(question, ordered)
            scores.setdefault(name, []).append((question, result))
            if failures and name == "system" and result.position != 1:
                print(f"\n[{question.type}] {question.question}  -> position {result.position}")
                for found in ordered[:2]:
                    print(
                        f"    {found.score:.2f} {found.document_name}: {one_line(found.text)[:150]}"
                    )
    for name, pairs in scores.items():
        report(name, [result for _, result in pairs])
    print("\nThe system, by type of question")
    for kind in dict.fromkeys(question.type for question, _ in scores["system"]):
        report(kind, [result for question, result in scores["system"] if question.type == kind])
    report_unanswerable(best)
    return [result for _, result in scores["system"]]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    current = f"{MAX_CHARACTERS}:{OVERLAP_CHARACTERS}"
    parser.add_argument("--sizes", nargs="+", default=[current], help="characters:overlap")
    parser.add_argument("--failures", action="store_true", help="show what was not found first")
    arguments = parser.parse_args()

    data = json.loads(QUESTIONS.read_text())
    questions = [Question(**item) for item in data["questions"]]
    documents = read_documents(data["revision"], data["documents"])
    embedder = CachedEmbedder(LocalEmbedder(get_settings().embedding_model_dir))
    first: list[Score] | None = None
    async with temporary_database() as session:
        for option in arguments.sizes:
            size, overlap = (int(number) for number in option.split(":"))
            ask, total = await add_documents(session, embedder, documents, size, overlap)
            print(f"\n=== {len(documents)} documents, {total} chunks of up to {size} characters")
            scores = await measure(ask, questions, arguments.failures)
            if first is None:
                first = scores
            else:
                print(f"\nCompared with {arguments.sizes[0]}")
                compare(first, scores)


if __name__ == "__main__":
    asyncio.run(main())
