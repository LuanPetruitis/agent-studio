import asyncio
import hashlib
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.body_limit import MAX_FILE_BYTES
from app.models import Chunk
from app.services import documents as service
from app.services.files import check_content
from tests.helpers import DOCX, PDF, build_pdf, create_agent, draw_paper, run_worker, save_image

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("migrated_database", "running_app", "in_default_workspace"),
]


@pytest.fixture
async def url(client: AsyncClient) -> str:
    return f"/agents/{(await create_agent(client))['id']}/documents"


async def send(client: AsyncClient, url: str, name: str, content: bytes) -> Response:
    return await client.post(url, files={"file": (name, content)})


async def names(client: AsyncClient, url: str) -> list[str]:
    return [document["name"] for document in (await client.get(url)).json()]


@pytest.mark.parametrize(
    ("name", "content", "kind"),
    [
        ("rules.pdf", PDF, "pdf"),
        ("rules.docx", DOCX, "docx"),
        ("Regras da casa ção.txt", "Olá".encode(), "txt"),
        ("rules.md", b"# Rules", "md"),
    ],
)
async def test_a_file_is_saved_as_it_came(
    app: FastAPI, client: AsyncClient, url: str, name: str, content: bytes, kind: str
) -> None:
    response = await send(client, url, name, content)

    assert response.status_code == 201, response.text
    document = response.json()
    assert (document["name"], document["kind"], document["size_bytes"]) == (
        name,
        kind,
        len(content),
    )
    assert (document["status"], document["error"]) == ("queued", None)
    assert (await client.get(url)).json() == [document]
    async with app.state.session_factory() as session:
        [row] = await session.execute(text("SELECT content, content_hash FROM documents"))
    assert row.content == content
    await run_worker(app)
    assert (await client.get(url)).json() == [document | {"status": "ready"}]
    text_read = (await client.get(f"{url}/{document['id']}/text")).json()
    assert text_read["name"] == name
    assert text_read["sections"][0]["text"] in ("Pets are welcome", "Olá", "Rules")
    assert row.content_hash == hashlib.sha256(content).digest()


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("program.exe", b"MZ", 415, "unsupported_file"),
        ("rules.pdf", b"MZ", 422, "wrong_content"),
        ("rules.txt", b"  ", 422, "empty_file"),
        ("rules.txt", b"x" * (MAX_FILE_BYTES + 1), 413, "file_too_large"),
    ],
)
async def test_a_refused_file_leaves_nothing_behind(
    client: AsyncClient, url: str, name: str, content: bytes, status: int, code: str
) -> None:
    response = await send(client, url, name, content)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert await names(client, url) == []


async def test_the_largest_file_is_accepted(client: AsyncClient, url: str) -> None:
    content = b"x".ljust(MAX_FILE_BYTES)

    assert (await send(client, url, "big.txt", content)).status_code == 201


async def test_the_same_content_is_saved_once_per_agent(client: AsyncClient, url: str) -> None:
    await send(client, url, "rules.pdf", PDF)

    repeated = await send(client, url, "copy.pdf", PDF)

    assert repeated.status_code == 409
    assert repeated.json()["code"] == "duplicate_document"
    assert repeated.json()["existing_name"] == "rules.pdf"
    other = f"/agents/{(await create_agent(client))['id']}/documents"
    assert (await send(client, other, "rules.pdf", PDF)).status_code == 201


async def test_files_sent_together_respect_the_rules(
    client: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    same = await asyncio.gather(*(send(client, url, f"{i}.pdf", PDF) for i in range(5)))
    assert sorted(r.status_code for r in same) == [201, 409, 409, 409, 409]

    monkeypatch.setattr(service, "MAX_DOCUMENTS", 3)
    others = await asyncio.gather(*(send(client, url, f"{i}.txt", b"%d" % i) for i in range(5)))
    assert sorted(r.status_code for r in others) == [201, 201, 409, 409, 409]
    codes = {r.json()["code"] for r in others if r.status_code == 409}
    assert codes == {"too_many_documents"}
    assert len(await names(client, url)) == 3


async def test_a_deleted_document_can_be_sent_again(client: AsyncClient, url: str) -> None:
    document = (await send(client, url, "rules.pdf", PDF)).json()
    other = f"/agents/{(await create_agent(client))['id']}/documents"

    wrong_agent = await client.delete(f"{other}/{document['id']}")
    deleted = await client.delete(f"{url}/{document['id']}")
    again = await client.delete(f"{url}/{document['id']}")

    assert [r.status_code for r in (wrong_agent, deleted, again)] == [404, 204, 404]
    assert await names(client, url) == []
    assert (await send(client, url, "rules.pdf", PDF)).status_code == 201


async def test_the_text_says_which_page_it_came_from(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    file = build_pdf("Pets are welcome", "", "Check-in at 2 pm")
    document = (await send(client, url, "rules.pdf", file)).json()
    await run_worker(app)

    response = await client.get(f"{url}/{document['id']}/text")

    assert (await client.get(url)).json()[0]["pages_without_text"] == 1
    assert response.json() == {
        "name": "rules.pdf",
        "pages_without_text": 1,
        "pages_from_images": 0,
        "sections": [
            {"text": "Pets are welcome", "page": 1, "headings": []},
            {"text": "Check-in at 2 pm", "page": 3, "headings": []},
        ],
    }


async def test_a_photo_becomes_text_that_can_be_searched(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    photo = save_image(draw_paper("Check-in at 2 pm"), "JPEG")
    document = (await send(client, url, "rules.jpeg", photo)).json()
    await run_worker(app)

    listed = (await client.get(url)).json()[0]
    chunks = (await client.get(f"{url}/{document['id']}/chunks")).json()

    assert (listed["kind"], listed["status"], listed["pages_from_images"]) == ("jpg", "ready", 1)
    assert [(chunk["text"], chunk["first_page"]) for chunk in chunks] == [
        ("Check-in at 2 pm", None)
    ]
    # the migration that accepts photos is only undone when there are none
    await client.delete(f"{url}/{document['id']}")


async def test_the_document_is_cut_into_chunks(app: FastAPI, client: AsyncClient, url: str) -> None:
    rule = "Small pets are welcome in every room of the house. "
    content = f"# Rules\n## Pets\n{rule * 20}\n# Hours\nFrom 2 pm."
    document = (await send(client, url, "rules.md", content.encode())).json()
    await run_worker(app)

    chunks = (await client.get(f"{url}/{document['id']}/chunks")).json()

    assert [chunk["position"] for chunk in chunks] == [0, 1, 2]
    assert [chunk["headings"] for chunk in chunks] == [["Rules", "Pets"]] * 2 + [["Hours"]]
    assert chunks[2]["text"] == "From 2 pm."
    # the headings are part of the meaning
    assert app.state.embedder.texts[2] == "Hours\nFrom 2 pm."
    assert app.state.embedder.texts[0].startswith("Rules > Pets\nSmall pets")
    async with app.state.session_factory() as session:
        found = await session.scalars(
            select(Chunk.position).order_by(
                Chunk.embedding.cosine_distance(
                    (await app.state.embedder.embed(["Hours\nFrom 2 pm."]))[0]
                )
            )
        )
        assert found.first() == 2
    assert (await client.get(f"{url}/{uuid4()}/chunks")).status_code == 404
    await client.delete(f"{url}/{document['id']}")
    async with app.state.session_factory() as session:
        assert await session.scalar(text("SELECT count(*) FROM chunks")) == 0


async def test_a_chunk_cannot_point_to_a_document_of_another_agent(
    app: FastAPI, client: AsyncClient, url: str
) -> None:
    await send(client, url, "rules.pdf", PDF)
    await run_worker(app)
    other = (await create_agent(client))["id"]

    async with app.state.session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(text(f"UPDATE chunks SET agent_id = '{other}'"))


async def test_a_document_in_the_queue_has_no_text_yet(client: AsyncClient, url: str) -> None:
    document = (await send(client, url, "rules.pdf", PDF)).json()

    for part in ("text", "chunks"):
        response = await client.get(f"{url}/{document['id']}/{part}")
        assert (response.status_code, response.json()["code"]) == (409, "not_read_yet")
    assert (await client.get(f"{url}/{uuid4()}/text")).status_code == 404


async def test_an_unknown_agent_has_no_documents(client: AsyncClient) -> None:
    url = f"/agents/{uuid4()}/documents"

    assert (await send(client, url, "rules.pdf", PDF)).status_code == 404
    assert (await client.get(url)).status_code == 404


async def test_no_database_connection_is_held_while_the_file_is_examined(
    app: FastAPI, client: AsyncClient, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pool = app.state.session_factory.kw["bind"].pool
    in_use: list[int] = []

    def watching(kind: Any, content: bytes) -> None:
        in_use.append(pool.checkedout())
        check_content(kind, content)

    monkeypatch.setattr(service, "check_content", watching)

    await send(client, url, "rules.pdf", PDF)

    assert in_use == [0]


@pytest.mark.parametrize(
    "change",
    [
        "size_bytes = 1",
        "content = ''",
        "content_hash = 'short'",
        "kind = 'exe'",
        "pages_without_text = NULL",
        "pages_from_images = NULL",
        "status = 'lost'",
        "status = 'ready'",
        "status = 'failed'",
        "status = 'processing'",
        "error = 'no_text'",
    ],
)
async def test_the_database_rejects_inconsistent_documents(
    app: FastAPI, client: AsyncClient, url: str, change: str
) -> None:
    await send(client, url, "rules.pdf", PDF)

    async with app.state.session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(text(f"UPDATE documents SET {change}"))
