"""Turns a file into text that remembers where it came from.

Runs in a separate process (see reading.py): these libraries open files written by strangers.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field

import docx
import pypdfium2
from docx.table import Table
from pypdf import PdfReader
from pypdf.errors import LimitReachedError

from app.models.document import DocumentKind

MEGABYTE = 1024 * 1024
MAX_PAGES = 2_000
MAX_CHARACTERS = 3_000_000  # about 1,000 pages full of text
MAX_UNZIPPED_BYTES = 50 * MEGABYTE
# Apps that scan leave a line of real text, like "Scanned with ...", over the photo of the page
STAMP_CHARACTERS = 300
PHOTO_PART = 0.5

MARKDOWN_HEADING = re.compile(r" {0,3}(#{1,6})\s+(.*?)\s*#*\s*")
CODE_FENCE = re.compile(r" {0,3}(```|~~~)")
# The styles are called this in the file even when Word shows "Título 1"
WORD_HEADING = re.compile(r"Heading ([1-9])")
# Postgres refuses the null character, and half of a character cannot be encoded
UNSTORABLE = re.compile(r"[\x00\ud800-\udfff]")


class NoTextError(Exception):
    """The file opens, but there is nothing to read."""


class ProtectedFileError(Exception):
    """The file needs a password."""


class UnreadableFileError(Exception):
    """The file is damaged."""


class TooComplexError(Exception):
    """Reading it would take too much time, memory or text."""


@dataclass(frozen=True)
class Section:
    """A piece of the document. Citations will show the page or the headings."""

    text: str
    page: int | None = None
    # From the most general to the most specific: ["Rules", "Pets"]
    headings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Extraction:
    sections: list[Section]
    # Only the OCR can say what is written in them. See reading.py
    pages_to_see: list[int] = field(default_factory=list)
    pages_without_text: int = 0
    pages_from_images: int = 0


def clean(text: str) -> str:
    """Remove what does not carry meaning: spaces at the end of lines and extra blank lines."""
    text = UNSTORABLE.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    lines = [line.rstrip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")


def last_used(sections: list[Section]) -> list[str]:
    return sections[-1].headings if sections else []


def split_by_headings(items: Iterator[tuple[int, str]]) -> list[Section]:
    """Group lines under their headings. Level 0 is ordinary text."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []

    def close(next_level: int) -> None:
        text = clean("\n".join(lines))
        headings = [title for _, title in path]
        if text:
            sections.append(Section(text, headings=headings))
        elif path and next_level <= path[-1][0] and headings != last_used(sections):
            # A heading with nothing below, like "Phone: 9999", is the information itself
            sections.append(Section(headings[-1], headings=headings[:-1]))
        lines.clear()

    for level, text in items:
        if level == 0:
            lines.append(text)
            continue
        close(level)
        # A heading ends the ones of the same level or deeper
        path = [(above, title) for above, title in path if above < level]
        if title := clean(text).strip():
            path.append((level, title))
    close(0)
    return sections


def decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Old Windows files. A few bytes have no meaning there, and become a visible mark
        return content.decode("cp1252", errors="replace")


def read_markdown(text: str) -> Iterator[tuple[int, str]]:
    fence = ""
    for line in text.splitlines():
        if mark := CODE_FENCE.match(line):
            # Inside a block of code, "# text" is a comment and not a heading
            if not fence:
                fence = mark[1]
            elif fence == mark[1]:
                fence = ""
        heading = None if fence else MARKDOWN_HEADING.fullmatch(line)
        yield (len(heading[1]), heading[2]) if heading else (0, line)


def read_table(table: Table) -> str:
    """One line per row, so that a value stays next to its name."""
    lines = []
    for row in table.rows:
        cells: list[str] = []
        previous = None
        for cell in row.cells:
            # A merged cell is returned once for each column that it takes
            if cell._tc is not previous:
                cells.append(" ".join(cell.text.split()))
            previous = cell._tc
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def read_docx(content: bytes) -> Iterator[tuple[int, str]]:
    with zipfile.ZipFile(io.BytesIO(content)) as package:
        # A small zip can become gigabytes. Python never reads more than what is declared here
        if sum(item.file_size for item in package.infolist()) > MAX_UNZIPPED_BYTES:
            raise TooComplexError
    for block in docx.Document(io.BytesIO(content)).iter_inner_content():
        if isinstance(block, Table):
            yield 0, f"\n{read_table(block)}\n"
            continue
        heading = WORD_HEADING.fullmatch(block.style.name or "") if block.style else None
        # The blank line keeps paragraphs apart: the text will be cut there
        yield (int(heading[1]), block.text) if heading else (0, f"{block.text}\n")


def extract_pdf(content: bytes) -> Extraction:
    reader = PdfReader(io.BytesIO(content))
    # Many files only forbid printing or copying, and open with an empty password
    if reader.is_encrypted and not reader.decrypt(""):
        raise ProtectedFileError
    if len(reader.pages) > MAX_PAGES:
        raise TooComplexError

    sections: list[Section] = []
    to_see: list[int] = []
    short: list[int] = []
    for number, page in enumerate(reader.pages, start=1):
        text = clean(page.extract_text())
        if text.strip():
            sections.append(Section(text, page=number))
        if not text.strip():
            to_see.append(number)
        elif len(text) < STAMP_CHARACTERS:
            short.append(number)
    return Extraction(sections, sorted(to_see + find_photos(content, short)))


def find_photos(content: bytes, page_numbers: list[int]) -> list[int]:
    """The pages in which one image takes most of the space."""
    if not page_numbers:
        return []
    # Opened only once: a file can have thousands of short pages
    document = pypdfium2.PdfDocument(content)
    try:
        return [number for number in page_numbers if is_photo(document[number - 1])]
    finally:
        document.close()


def is_photo(page: pypdfium2.PdfPage) -> bool:
    area = page.get_width() * page.get_height()
    for item in page.get_objects(filter=[pypdfium2.raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = item.get_bounds()
        if (right - left) * (top - bottom) >= PHOTO_PART * area:
            return True
    return False


def extract(kind: DocumentKind, content: bytes) -> Extraction:
    try:
        match kind:
            case "pdf":
                extraction = extract_pdf(content)
            case "docx":
                extraction = Extraction(split_by_headings(read_docx(content)))
            case "md":
                extraction = Extraction(split_by_headings(read_markdown(decode(content))))
            case "txt":
                text = clean(decode(content))
                extraction = Extraction([Section(text)] if text.strip() else [])
            case "jpg" | "png":
                extraction = Extraction([], pages_to_see=[1])
    except (ProtectedFileError, TooComplexError):
        raise
    # pypdf has its own limits, for a small file that becomes gigabytes
    except (MemoryError, LimitReachedError):
        raise TooComplexError from None
    except Exception as error:
        # The libraries fail in many ways, and the message may contain part of the document
        raise UnreadableFileError(type(error).__name__) from None

    if not extraction.sections and not extraction.pages_to_see:
        raise NoTextError
    if sum(len(section.text) for section in extraction.sections) > MAX_CHARACTERS:
        raise TooComplexError
    return extraction
