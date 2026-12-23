"""The only tests with the real model. They protect the quality measured when it was chosen."""

import json
from pathlib import Path

import numpy as np
import pytest

from app.core.config import get_settings
from app.services.chunking import Chunk
from app.services.embeddings import DIMENSIONS, LocalEmbedder, text_to_embed

pytestmark = pytest.mark.model

QUESTIONS = Path(__file__).resolve().parents[2] / "evals" / "search_pt.json"


@pytest.fixture(scope="module")
def embedder() -> LocalEmbedder:
    return LocalEmbedder(get_settings().embedding_model_dir)


async def test_questions_find_the_text_that_answers_them(embedder: LocalEmbedder) -> None:
    items = json.loads(QUESTIONS.read_text())["items"]

    texts = np.array(await embedder.embed([text for text, _ in items]))
    questions = np.array(await embedder.embed([question for _, question in items]))

    assert texts.shape == (len(items), DIMENSIONS)
    assert np.allclose(np.linalg.norm(texts, axis=1), 1)
    scores = questions @ texts.T
    position = (scores >= np.diag(scores)[:, None]).sum(axis=1)
    # Measured: 94%. Another processor rounds differently, so there is some room
    assert np.mean(position <= 5) >= 0.88


async def test_the_end_of_a_long_text_counts(embedder: LocalEmbedder) -> None:
    start = "Regra da casa: silêncio. " * 60

    one, other = await embedder.embed([start, start + "O código do cofre é 1234."])

    assert one != other


def test_the_headings_go_together_with_the_text() -> None:
    assert text_to_embed(Chunk("Costs R$ 40", ["Fees", "Pets"])) == "Fees > Pets\nCosts R$ 40"
    assert text_to_embed(Chunk("Costs R$ 40")) == "Costs R$ 40"
