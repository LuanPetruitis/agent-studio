"""Cuts the text of a document into pieces small enough to be searched and sent to the model.

Every chunk is an exact slice of the text, so a citation can show the original words.
"""

import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import groupby

from app.services.extraction import Section

# In characters: 150 to 300 tokens in Portuguese.
# Measured with evals/measure_search.py: with 1,600, a chunk mixed several subjects and was
# harder to find. With 400 the result was similar, but each chunk says too little by itself
MAX_CHARACTERS = 800
OVERLAP_CHARACTERS = 100

# From the best place to cut to the worst. A piece is only cut again if it is still too big
SEPARATORS = [
    re.compile(r"\n\s*\n"),  # paragraphs
    re.compile(r"(?<=[.!?…])\s+"),  # sentences
    re.compile(r"\n"),  # lines, for lists and tables without punctuation
    re.compile(r"\s+"),  # words
]

Span = tuple[int, int]


@dataclass(frozen=True)
class Chunk:
    text: str
    headings: list[str] = field(default_factory=list)
    first_page: int | None = None
    last_page: int | None = None


def find_pieces(text: str, start: int, end: int, limit: int, level: int = 0) -> Iterator[Span]:
    """Divide text[start:end] in the best places, until every piece fits in the limit."""
    if end - start <= limit:
        if text[start:end].strip():
            yield start, end
        return
    if level == len(SEPARATORS):
        # One enormous word, like an address or an image written as text
        for position in range(start, end, limit):
            yield position, min(position + limit, end)
        return
    position = start
    for separator in SEPARATORS[level].finditer(text, start, end):
        yield from find_pieces(text, position, separator.start(), limit, level + 1)
        position = separator.end()
    yield from find_pieces(text, position, end, limit, level + 1)


def join_pieces(pieces: list[Span], limit: int, overlap: int) -> Iterator[Span]:
    """Put neighbors together while they fit. Each chunk may repeat the end of the previous one."""
    first = 0
    while first < len(pieces):
        after = first + 1
        while after < len(pieces) and pieces[after][1] - pieces[first][0] <= limit:
            after += 1
        end = pieces[after - 1][1]
        yield pieces[first][0], end
        if after == len(pieces):
            return
        # Go back over whole pieces only, and never so much that the next one does not fit.
        # That also guarantees progress: from the first piece it did not fit
        following = after
        while (
            end - pieces[following - 1][0] <= overlap
            and pieces[after][1] - pieces[following - 1][0] <= limit
        ):
            following -= 1
        first = following


def split_text(text: str, limit: int, overlap: int) -> Iterator[Span]:
    return join_pieces(list(find_pieces(text, 0, len(text), limit)), limit, overlap)


def split_sections(
    sections: list[Section],
    limit: int = MAX_CHARACTERS,
    overlap: int = OVERLAP_CHARACTERS,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for has_pages, group in groupby(sections, key=lambda section: section.page is not None):
        if not has_pages:
            # A chunk never mixes two headings: they are different subjects
            for section in group:
                chunks += [
                    Chunk(section.text[start:end], section.headings)
                    for start, end in split_text(section.text, limit, overlap)
                ]
            continue
        # A page is not a subject: sentences continue on the next one, so join them all
        pages = list(group)
        starts, text = [], ""
        for page in pages:
            starts.append(len(text))
            text += page.text + "\n"
        for start, end in split_text(text, limit, overlap):
            chunks.append(
                Chunk(
                    text[start:end],
                    first_page=pages[bisect_right(starts, start) - 1].page,
                    last_page=pages[bisect_right(starts, end - 1) - 1].page,
                )
            )
    return chunks
