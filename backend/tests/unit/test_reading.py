import io
import sys
import time

import pytest
from anyio import to_process
from pypdf import PdfReader, PdfWriter

from app.services import reading
from app.services.extraction import (
    Extraction,
    NoTextError,
    Section,
    TooComplexError,
    UnreadableFileError,
)
from app.services.reading import MEMORY_LIMIT_BYTES, read_file
from tests.helpers import (
    build_pdf,
    build_scan,
    crash,
    draw_paper,
    memory_limit_after_reading,
    never_ends,
    save_image,
    see_only_page_2,
)


async def test_results_and_errors_come_back_from_the_other_process() -> None:
    assert (await read_file("txt", b"Hello")).sections == [Section("Hello")]
    with pytest.raises(NoTextError):
        await read_file("pdf", build_pdf(""))


async def test_a_file_that_never_ends_is_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "TIME_LIMIT_SECONDS", 0.5)
    monkeypatch.setattr(reading, "_extract_with_limits", never_ends)
    start = time.monotonic()

    with pytest.raises(TooComplexError):
        await read_file("txt", b"Hello")

    assert time.monotonic() - start < 5


async def test_a_crash_does_not_affect_the_next_file(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(reading, "_extract_with_limits", crash)
        with pytest.raises(TooComplexError):
            await read_file("txt", b"Hello")

    assert (await read_file("txt", b"Hello")).sections == [Section("Hello")]


@pytest.mark.skipif(sys.platform != "linux", reason="macOS does not support this limit")
async def test_the_process_has_a_memory_limit() -> None:
    assert await to_process.run_sync(memory_limit_after_reading) == MEMORY_LIMIT_BYTES


async def test_scanned_pages_are_read_among_the_others() -> None:
    scan = PdfReader(io.BytesIO(build_scan(draw_paper("Check-in at 2 pm"), draw_paper())))
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(build_pdf("Pets are welcome"))))
    writer.insert_page(scan.pages[0], 0)
    writer.add_page(scan.pages[1])
    file = io.BytesIO()
    writer.write(file)

    assert await read_file("pdf", file.getvalue()) == Extraction(
        [Section("Check-in at 2 pm", page=1), Section("Pets are welcome", page=2)],
        pages_without_text=1,
        pages_from_images=1,
    )


async def test_a_photo_is_read() -> None:
    photo = draw_paper("Check-in at 2 pm")

    for kind, content in (("jpg", save_image(photo, "JPEG")), ("png", save_image(photo))):
        assert await read_file(kind, content) == Extraction(  # type: ignore[arg-type]
            [Section("Check-in at 2 pm")], pages_from_images=1
        )
    with pytest.raises(NoTextError):
        await read_file("png", save_image(draw_paper()))
    with pytest.raises(UnreadableFileError):
        await read_file("png", save_image(photo)[:2000])


async def test_one_bad_page_does_not_cost_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "_see_with_limits", see_only_page_2)
    monkeypatch.setattr(reading, "MAX_PAGES_TO_SEE", 3)

    # 1 crashes, 3 is damaged and 4 is over the limit
    assert await read_file("pdf", build_pdf("", "", "", "")) == Extraction(
        [Section("Seen", page=2)], pages_without_text=3, pages_from_images=1
    )


async def test_the_pages_after_the_total_time_are_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "_see_with_limits", never_ends)
    monkeypatch.setattr(reading, "SEE_TOTAL_SECONDS", 0.5)
    start = time.monotonic()

    result = await read_file("pdf", build_pdf("Pets", "", ""))

    assert (result.pages_without_text, result.pages_from_images) == (2, 0)
    assert time.monotonic() - start < 5


@pytest.mark.parametrize(("seen", "kept"), [("Stamp", "Stamp!"), ("Stamp and a lot more", None)])
async def test_a_stamp_gives_place_only_to_more_text(
    monkeypatch: pytest.MonkeyPatch, seen: str, kept: str | None
) -> None:
    async def run(_: float, function: object, *args: object) -> object:
        if function is reading._extract_with_limits:
            return Extraction([Section("Stamp!", page=1)], pages_to_see=[1])
        return seen

    monkeypatch.setattr(reading, "_run", run)

    result = await read_file("pdf", b"")

    assert result.sections == [Section(kept or seen, page=1)]
    assert result.pages_from_images == (0 if kept else 1)
    assert result.pages_without_text == 0
