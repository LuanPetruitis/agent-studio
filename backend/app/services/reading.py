"""Reads files in another process, with limits of time and memory.

A thread would not be enough: Python cannot stop one, and a file that takes all the memory
would take the whole API with it.
"""

import resource
import sys
from collections.abc import Callable
from dataclasses import replace

import anyio
from anyio import BrokenWorkerProcess, CapacityLimiter, to_process

from app.models.document import DocumentKind
from app.services.extraction import (
    MAX_CHARACTERS,
    Extraction,
    NoTextError,
    Section,
    TooComplexError,
    UnreadableFileError,
    clean,
    extract,
)
from app.services.ocr import ImageTooLargeError, draw_page, open_image, read_image

TIME_LIMIT_SECONDS = 30.0
# For each page that has to be seen. It usually takes from 1 to 3 seconds
SEE_LIMIT_SECONDS = 60.0
# Others wait in the queue: after this, the pages that are left are counted as not read
SEE_TOTAL_SECONDS = 15 * 60.0
MAX_PAGES_TO_SEE = 200
# The OCR uses less than 1 GB, but reserves up to 2.2 GB, measured in the container
MEMORY_LIMIT_BYTES = 3 * 1024 * 1024 * 1024
MAX_AT_ONCE = 2

_turn = CapacityLimiter(MAX_AT_ONCE)


def _limit_memory() -> None:
    # macOS does not support this limit. The containers, where the system runs, are Linux.
    # AS, another option, also counts addresses that are never used: 3.5 GB for the OCR
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_DATA, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))


def _extract_with_limits(kind: DocumentKind, content: bytes) -> Extraction:
    _limit_memory()
    return extract(kind, content)


def _see_with_limits(kind: DocumentKind, content: bytes, page: int) -> str:
    _limit_memory()
    try:
        image = draw_page(content, page) if kind == "pdf" else open_image(content)
    except (ImageTooLargeError, MemoryError):
        raise TooComplexError from None
    except Exception as error:
        raise UnreadableFileError(type(error).__name__) from None
    # A mistake here is ours, and not of the file: it goes up, to be logged and tried again
    return clean(read_image(image))


async def _run[*Args, T](seconds: float, function: Callable[[*Args], T], *args: *Args) -> T:
    # The clock starts only after our turn: waiting in line is not the fault of the file
    async with _turn:
        try:
            with anyio.fail_after(seconds):
                # cancellable: when the time is over, the process is killed
                return await to_process.run_sync(function, *args, cancellable=True)
        except (TimeoutError, BrokenWorkerProcess):
            raise TooComplexError from None


async def read_file(kind: DocumentKind, content: bytes) -> Extraction:
    extraction = await _run(TIME_LIMIT_SECONDS, _extract_with_limits, kind, content)
    if not extraction.pages_to_see:
        return extraction
    if kind != "pdf":
        text = await _run(SEE_LIMIT_SECONDS, _see_with_limits, kind, content, 1)
        if not text.strip():
            raise NoTextError
        return Extraction([Section(text)], pages_from_images=1)
    return await _see_pages(content, extraction)


async def _see_pages(content: bytes, extraction: Extraction) -> Extraction:
    pages = {section.page: section for section in extraction.sections}
    seen = 0
    with anyio.move_on_after(SEE_TOTAL_SECONDS):
        for number in extraction.pages_to_see[:MAX_PAGES_TO_SEE]:
            try:
                text = await _run(SEE_LIMIT_SECONDS, _see_with_limits, "pdf", content, number)
            except (TooComplexError, UnreadableFileError):
                # One bad page does not cost the others: it is counted below
                continue
            # Real text has no reading mistakes: it is replaced only if it was just a stamp
            if text.strip() and (number not in pages or len(text) > 2 * len(pages[number].text)):
                pages[number] = Section(text, page=number)
                seen += 1
    sections = sorted(pages.values(), key=lambda section: section.page or 0)
    if not sections:
        raise NoTextError
    if sum(len(section.text) for section in sections) > MAX_CHARACTERS:
        raise TooComplexError
    return replace(
        extraction,
        sections=sections,
        pages_to_see=[],
        pages_without_text=sum(number not in pages for number in extraction.pages_to_see),
        pages_from_images=seen,
    )
