import random
from itertools import pairwise

import pytest

from app.services.chunking import Chunk, split_sections, split_text
from app.services.extraction import Section


def split(text: str, limit: int, overlap: int = 0) -> list[str]:
    return [text[start:end] for start, end in split_text(text, limit, overlap)]


def test_a_short_text_is_one_chunk() -> None:
    text = "Rule one.\n\nRule two."

    assert split(text, len(text)) == [text]


def test_the_cut_prefers_the_end_of_a_paragraph() -> None:
    assert split("One. Two.\n\nThree. Four.\n\nFive.", 22) == ["One. Two.", "Three. Four.\n\nFive."]


def test_a_long_paragraph_is_cut_between_sentences() -> None:
    assert split("Pets are welcome. Really? Yes! Call us.", 26) == [
        "Pets are welcome. Really?",
        "Yes! Call us.",
    ]


def test_a_sentence_broken_in_two_lines_stays_together() -> None:
    # how the text of a PDF looks
    assert split("Pets are\nwelcome. Call\nus before.", 18) == [
        "Pets are\nwelcome.",
        "Call\nus before.",
    ]


@pytest.mark.parametrize(
    ("text", "chunks"),
    [
        ("aa bb\ncc dd ee\nff", ["aa bb", "cc dd ee", "ff"]),  # lines
        ("aaa bbb ccc ddd", ["aaa bbb", "ccc ddd"]),  # words
        ("a" * 25, ["a" * 10, "a" * 10, "a" * 5]),  # nothing better to do
    ],
)
def test_without_sentences_it_uses_the_next_best_place(text: str, chunks: list[str]) -> None:
    assert split(text, 10) == chunks


def test_the_overlap_repeats_only_whole_pieces() -> None:
    text = "One is here. Two is here. Six is here. Ten is here."

    assert split(text, 26, overlap=12) == [
        "One is here. Two is here.",
        "Two is here. Six is here.",
        "Six is here. Ten is here.",
    ]
    # 11 characters would cut a sentence in the middle, so nothing is repeated
    assert split(text, 26, overlap=11) == [
        "One is here. Two is here.",
        "Six is here. Ten is here.",
    ]


def test_the_overlap_never_pushes_a_chunk_over_the_limit() -> None:
    assert split("aaaa bbbb cccccccc", 10, overlap=5) == ["aaaa bbbb", "cccccccc"]


def test_nothing_is_lost_in_any_text() -> None:
    """Hundreds of random texts: the rules are the same whatever the content."""
    dice = random.Random(7)
    parts = ["a", "word", "Olá", ".", "!", " ", " ", "\n", "\n\n", "x" * 30, " | "]
    for _ in range(500):
        text = "".join(dice.choices(parts, k=dice.randint(1, 80)))
        limit = dice.randint(5, 60)
        overlap = dice.randint(0, limit // 2)
        spans = list(split_text(text, limit, overlap))

        covered: set[int] = set()
        for start, end in spans:
            assert 0 < end - start <= limit
            covered.update(range(start, end))
        missing = [text[i] for i in range(len(text)) if i not in covered]
        assert not "".join(missing).strip()
        for (start, end), (next_start, next_end) in pairwise(spans):
            assert start < next_start and end < next_end
            assert end - next_start <= overlap


def test_two_headings_never_share_a_chunk() -> None:
    sections = [Section("Small pets.", headings=["Pets"]), Section("2 pm.", headings=["Hours"])]

    assert split_sections(sections) == [Chunk("Small pets.", ["Pets"]), Chunk("2 pm.", ["Hours"])]


def test_a_sentence_can_continue_on_the_next_page() -> None:
    sections = [
        Section("Intro here. Pets are", page=1),
        Section("welcome. The end.", page=2),
        Section("Appendix.", page=4),
    ]

    assert split_sections(sections, limit=20, overlap=0) == [
        Chunk("Intro here.", first_page=1, last_page=1),
        Chunk("Pets are\nwelcome.", first_page=1, last_page=2),
        Chunk("The end.\nAppendix.", first_page=2, last_page=4),
    ]
