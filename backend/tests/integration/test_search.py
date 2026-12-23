import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.services.embeddings import DIMENSIONS, LocalEmbedder
from tests.helpers import FakeEmbedder, create_agent, run_worker

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]

EVALS = Path(__file__).resolve().parents[2] / "evals"


class SameMeaning(FakeEmbedder):
    """All texts mean the same, so only the words can tell them apart."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * (DIMENSIONS - 1) for _ in texts]


@pytest.fixture
async def url(client: AsyncClient) -> str:
    return f"/agents/{(await create_agent(client))['id']}/documents"


async def add(app: FastAPI, client: AsyncClient, url: str, *contents: str) -> None:
    for number, content in enumerate(contents):
        file = (f"{number}.md", content.encode())
        response = await client.post(url, files={"file": file})
        assert response.status_code == 201, response.text
    await run_worker(app)


async def search(client: AsyncClient, url: str, question: str, **body: Any) -> list[dict[str, Any]]:
    response = await client.post(f"{url}/search", json={"question": question, **body})
    assert response.status_code == 200, response.text
    results: list[dict[str, Any]] = response.json()
    return results


async def test_a_result_tells_where_it_is_and_why_it_was_found(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await add(app, client, url, "# Rules\nPets are welcome", "Breakfast at seven")

    # the fake embedder only finds similar what is identical, headings included
    [first, second] = await search(client, url, "Rules\nPets are welcome")

    assert (first["document_name"], first["headings"]) == ("0.md", ["Rules"])
    assert (first["text"], first["position"], first["first_page"]) == ("Pets are welcome", 0, None)
    assert first["similarity"] == pytest.approx(1)
    assert first["words"] == pytest.approx(1)
    assert first["score"] == pytest.approx(1.1)
    assert (second["similarity"], second["words"], second["score"]) == (0, 0, 0)


@pytest.mark.parametrize(
    ("question", "right"),
    [
        ("O que é o erro E-4027?", "Erro E-4027: sem água"),
        ("e4027 / E 4027", "Erro E-4027: sem água"),
        ("cancelamento de diaria", "Cancelamentos de diárias em até 7 dias"),
        ("diaria", "Cancelamentos de diárias em até 7 dias"),
        ("CAFÉ", "O cafe é servido às 7h"),
        ("check-out", "Check-in/check-out na recepção"),
    ],
)
async def test_the_words_are_found_however_they_are_written(
    app: FastAPI, client: AsyncClient, url: str, question: str, right: str
) -> None:
    app.state.embedder = SameMeaning()
    texts = [
        "Erro E-4072: sensor parado",
        "Cancelamentos de diárias em até 7 dias",
        "O cafe é servido às 7h",
        "Check-in/check-out na recepção",
        "Erro E-4027: sem água",
    ]
    await add(app, client, url, *texts)

    best = (await search(client, url, question))[0]

    assert best["text"] == right
    # not by luck: with a tie, the order means nothing
    assert best["words"] > 0


async def test_words_that_are_everywhere_say_nothing(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await add(app, client, url, "Você não é, já são, até está")

    assert (await search(client, url, "Até você não está? Já são?"))[0]["words"] == 0


async def test_a_rare_word_is_worth_more_than_common_ones(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    app.state.embedder = SameMeaning()
    await add(
        app, client, url, "quarto grande azul", "quarto grande verde", "quarto grande", "jacuzzi"
    )

    results = await search(client, url, "quarto grande jacuzzi")

    assert results[0]["text"] == "jacuzzi"


async def test_the_headings_are_searched_too(app: FastAPI, client: AsyncClient, url: str) -> None:
    app.state.embedder = SameMeaning()
    await add(app, client, url, "# Horários\nDas 7h às 10h\n# Animais\nCusta R$ 40")

    assert (await search(client, url, "animais"))[0]["text"] == "Custa R$ 40"


@pytest.mark.parametrize(
    "question", ["de que é o?", "?", "'); DROP TABLE chunks; --", "\\ ' & | !"]
)
async def test_a_strange_question_is_only_a_question(
    app: FastAPI, client: AsyncClient, url: str, question: str
) -> None:
    await add(app, client, url, "Pets are welcome")

    [result] = await search(client, url, question)

    assert result["words"] == 0


async def test_only_the_documents_of_the_agent_are_searched(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    other = f"/agents/{(await create_agent(client))['id']}/documents"
    await add(app, client, other, "Pets are welcome", "Pets", "Pets and people")
    assert await search(client, url, "Pets are welcome") == []

    await add(app, client, url, "Pets sleep outside", "Breakfast")
    results = await search(client, url, "Pets are welcome")

    assert [result["text"] for result in results] == ["Pets sleep outside", "Breakfast"]
    # the documents of the others do not change the score either: "pets" is in 1 of 2 here
    alone = results[0]["words"]
    await add(app, client, other, "More pets", "Even more pets")
    assert (await search(client, url, "Pets are welcome"))[0]["words"] == alone


async def test_a_document_in_the_queue_is_not_found(client: AsyncClient, url: str) -> None:
    await client.post(url, files={"file": ("rules.txt", b"Pets are welcome")})

    assert await search(client, url, "Pets are welcome") == []


async def test_the_limits_of_a_search(app: FastAPI, client: AsyncClient, url: str) -> None:
    await add(app, client, url, *(f"text {i}" for i in range(12)))

    assert len(await search(client, url, "text")) == 10
    assert len(await search(client, url, "text", limit=2)) == 2
    for body in ({"question": " "}, {"question": "a", "limit": 21}, {"question": "a" * 10_001}):
        assert (await client.post(f"{url}/search", json=body)).status_code == 422
    unknown = await client.post(
        f"/agents/{uuid4()}/documents/search", json={"question": "Pets are welcome"}
    )
    assert unknown.status_code == 404


async def test_no_database_connection_is_held_while_the_model_works(
    app: FastAPI, client: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    await add(app, client, url, "Pets are welcome")
    pool = app.state.session_factory.kw["bind"].pool
    in_use: list[int] = []

    async def watching(texts: Sequence[str]) -> list[list[float]]:
        in_use.append(pool.checkedout())
        return await FakeEmbedder().embed(texts)

    monkeypatch.setattr(app.state.embedder, "embed", watching)
    await search(client, url, "Pets")

    assert in_use == [0]


@pytest.mark.model
async def test_the_quality_that_was_measured(app: FastAPI, client: AsyncClient, url: str) -> None:
    app.state.embedder = LocalEmbedder(get_settings().embedding_model_dir)
    sets = {
        name: json.loads((EVALS / name).read_text())["items"]
        for name in ("search_pt.json", "search_codes_pt.json")
    }
    # one document, with a heading for each text, so that they are different chunks
    everything = [content for items in sets.values() for content, _ in items]
    await add(app, client, url, "\n".join(f"# Item\n{content}" for content in everything))
    async with app.state.session_factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM chunks")) == len(everything)

    found = {}
    for name, items in sets.items():
        results = [
            [r["text"] for r in await search(client, url, question)] for _, question in items
        ]
        pairs = list(zip(items, results, strict=True))
        found[name] = (
            sum(texts[0] == content for (content, _), texts in pairs) / len(items),
            sum(content in texts for (content, _), texts in pairs) / len(items),
        )

    print(found)
    first, top5 = found["search_pt.json"]
    assert first >= 0.6 and top5 >= 0.85
    first, top5 = found["search_codes_pt.json"]
    assert first >= 0.9 and top5 >= 0.95
