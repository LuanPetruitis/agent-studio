import asyncio
import io
import json
import os
import resource
import time
import zlib
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any

import docx
from fastapi import FastAPI
from httpx import AsyncClient, Response
from PIL import Image, ImageDraw, ImageFont
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.outbound import create_outbound, get_outbound
from app.llm.base import (
    LLMClient,
    LLMEvent,
    LLMRequest,
    LLMResponse,
    LLMStarted,
    TextDelta,
    ToolCall,
)
from app.llm.connect import get_connector
from app.models.provider_key import Provider
from app.services.embeddings import DIMENSIONS
from app.services.extraction import UnreadableFileError
from app.services.processing import process_next
from app.services.reading import _extract_with_limits


def build_pdf(*pages: str, compressed: bytes = b"") -> bytes:
    """One line of text per page. An empty page is like a scanned one: nothing to read.

    With compressed, every page has this content instead, as it is.
    """
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [%s] >>"
        % (len(pages), b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages)))),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, text in enumerate(pages):
        drawing = b"BT /F1 12 Tf 50 700 Td (%s) Tj ET" % text.encode("cp1252")
        objects += [
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >> >> >>" % (5 + 2 * i),
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream"
            % (len(compressed or zlib.compress(drawing)), compressed or zlib.compress(drawing)),
        ]
    file, positions = b"%PDF-1.7\n", []
    for number, body in enumerate(objects, start=1):
        positions.append(len(file))
        file += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % position for position in positions)
    size = len(objects) + 1
    return file + (
        b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\n"
        b"startxref\n%d\n%%%%EOF\n" % (size, table, size, len(file))
    )


def build_docx(*paragraphs: str) -> bytes:
    document = docx.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    file = io.BytesIO()
    document.save(file)
    return file.getvalue()


def draw_paper(*lines: str) -> Image.Image:
    """A photo of a page, with these lines written on it."""
    paper = Image.new("RGB", (1000, 1400), "white")
    pen = ImageDraw.Draw(paper)
    for number, line in enumerate(lines):
        pen.text((80, 100 + 60 * number), line, fill="black", font=ImageFont.load_default(30))
    return paper


def save_image(image: Image.Image, format: str = "PNG", **options: Any) -> bytes:
    file = io.BytesIO()
    image.save(file, format, **options)
    return file.getvalue()


def build_scan(*papers: Image.Image) -> bytes:
    """A PDF that only has photos of the pages."""
    return save_image(papers[0], "PDF", save_all=True, append_images=papers[1:])


PDF = build_pdf("Pets are welcome")
DOCX = build_docx("Pets are welcome")


class FakeEmbedder:
    """Points each text in a direction that depends only on its content, and remembers it."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.texts += texts
        directions = [zlib.crc32(text.encode()) % DIMENSIONS for text in texts]
        return [[float(i == direction) for i in range(DIMENSIONS)] for direction in directions]


# These run in the process that reads files, which finds them by name
def never_ends(*_: object) -> None:
    time.sleep(10)


def crash(*_: object) -> None:
    os._exit(1)


def see_only_page_2(_: object, __: object, page: int) -> str:
    if page == 1:
        os._exit(1)
    if page == 3:
        raise UnreadableFileError
    return "Seen"


def memory_limit_after_reading() -> int:
    _extract_with_limits("txt", b"text")
    return resource.getrlimit(resource.RLIMIT_DATA)[0]


class FakeLLM:
    """Stands in for the provider: instant, free and always the same answer."""

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []
        self.pieces = ["Hel", "lo!"]
        # What to answer before the result, in order: one for each request
        self.script: list[LLMResponse] = []
        self.result: LLMResponse | Exception = LLMResponse(
            text="Hello!",
            outcome="complete",
            model="claude-opus-5-6",
            input_tokens=100,
            output_tokens=20,
            cost_usd=Decimal("0.0008"),
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMEvent]:
        self.requests.append(request)
        yield LLMStarted(model="claude-opus-5-6", input_tokens=100)
        if self.script:
            step = self.script.pop(0)
            if step.text:
                yield TextDelta(step.text)
            yield step
            return
        for piece in self.pieces:
            yield TextDelta(piece)
        if isinstance(self.result, Exception):
            raise self.result
        yield self.result


def use_llm(app: FastAPI, llm: LLMClient) -> list[tuple[str, str]]:
    """Answer with this one instead of a real provider. Returns the provider and key of each use."""
    used: list[tuple[str, str]] = []

    @asynccontextmanager
    async def connect(provider: Provider, key: SecretStr) -> AsyncIterator[LLMClient]:
        used.append((provider, key.get_secret_value()))
        yield llm

    app.dependency_overrides[get_connector] = lambda: connect
    return used


async def run_worker(app: FastAPI) -> None:
    """Do what the worker does, until the queue is empty."""
    while await process_next(app.state.session_factory, app.state.embedder):
        pass


async def create_agent(
    client: AsyncClient, name: str = "Support", **config: object
) -> dict[str, Any]:
    body = {"name": name, "config": {"system_prompt": "You are a support agent.", **config}}
    response = await client.post("/agents", json=body)
    assert response.status_code == 201, response.text
    agent: dict[str, Any] = response.json()
    return agent


def parse_events(response: Response) -> list[tuple[str, dict[str, Any]]]:
    """Read a finished event stream as (event name, data) pairs."""
    assert response.status_code == 200, response.text
    events = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def asks_for(*calls: tuple[str, dict[str, Any]], text: str = "") -> LLMResponse:
    """The model stops to wait for these tools."""
    return LLMResponse(
        text=text,
        outcome="complete",
        model="claude-opus-5-6",
        input_tokens=100,
        output_tokens=20,
        cost_usd=Decimal("0.0008"),
        calls=[ToolCall(f"call_{i}", *call) for i, call in enumerate(calls)],
        turn=["opaque", *calls],
    )


@asynccontextmanager
async def outside_api(app: FastAPI, answer: bytes) -> AsyncIterator[tuple[str, list[str]]]:
    """A server on this machine, in the place of the demo API, which is the only one allowed."""
    requests: list[str] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        requests.append((await reader.readuntil(b"\r\n\r\n")).decode())
        # While the API works, no connection to the database is waiting for it
        requests.append(str(app.state.session_factory.kw["bind"].pool.checkedout()))
        writer.write(answer)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    origin = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    settings = get_settings().model_copy(update={"demo_api_url": origin})
    app.dependency_overrides[get_settings] = lambda: settings
    pool = create_outbound(settings)
    app.dependency_overrides[get_outbound] = lambda: pool
    try:
        yield origin, requests
    finally:
        await pool.aclose()
        server.close()
