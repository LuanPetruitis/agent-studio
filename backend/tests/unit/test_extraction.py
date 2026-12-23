import io
import zipfile
import zlib

import docx
import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from app.models.document import DocumentKind
from app.services import extraction
from app.services.extraction import (
    Extraction,
    ProtectedFileError,
    Section,
    TooComplexError,
    UnreadableFileError,
    extract,
)
from tests.helpers import DOCX, build_docx, build_pdf, save_image


def save(document: "docx.document.Document") -> bytes:
    file = io.BytesIO()
    document.save(file)
    return file.getvalue()


def protect(content: bytes, password: str) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(content)))
    writer.encrypt(password, owner_password="owner", algorithm="AES-256")
    file = io.BytesIO()
    writer.write(file)
    return file.getvalue()


def test_a_pdf_keeps_the_page_numbers() -> None:
    assert extract("pdf", build_pdf("Olá, hóspede", "", "Check-in")) == Extraction(
        [Section("Olá, hóspede", page=1), Section("Check-in", page=3)], pages_to_see=[2]
    )


def test_images_are_left_for_the_ocr() -> None:
    assert extract("pdf", build_pdf("", "")) == Extraction([], pages_to_see=[1, 2])
    assert extract("jpg", b"") == Extraction([], pages_to_see=[1])


@pytest.mark.parametrize(
    ("text", "size", "see"),
    [
        ("Scanned with an app", (600, 800), [2]),
        ("Scanned with an app", (200, 200), []),  # a logo, and not a photo of the page
        ("The photo is only the background. " * 10, (600, 800), []),
    ],
)
def test_a_stamp_over_a_photo_is_not_the_text_of_the_page(
    text: str, size: tuple[int, int], see: list[int]
) -> None:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(build_pdf("First page", text))))
    photo = Image.new("RGB", size, "white")
    writer.pages[1].merge_page(PdfReader(io.BytesIO(save_image(photo, "PDF"))).pages[0])
    file = io.BytesIO()
    writer.write(file)

    result = extract("pdf", file.getvalue())

    assert result.pages_to_see == see
    assert result.sections[1].text.startswith(text[:10])


def test_only_a_pdf_that_really_needs_the_password_is_refused() -> None:
    pdf = build_pdf("Pets are welcome")

    # forbids copying, but anyone can open it
    assert extract("pdf", protect(pdf, "")).sections == [Section("Pets are welcome", page=1)]
    with pytest.raises(ProtectedFileError):
        extract("pdf", protect(pdf, "secret"))


def test_a_docx_keeps_headings_and_tables() -> None:
    document = docx.Document()
    document.add_paragraph("Welcome")
    document.add_heading("Rules", 1)
    document.add_heading("Pets", 2)
    document.add_paragraph("Small pets.")
    document.add_paragraph("No parrots.")
    table = document.add_table(2, 3)
    for cell, text in zip(
        [*table.rows[0].cells, *table.rows[1].cells], ["Item", "", "", "Fee", "R$ 40", "night"]
    , strict=True):  # fmt: skip
        cell.text = text
    table.cell(0, 1).merge(table.cell(0, 2)).text = "Price"
    document.add_heading("Hours", 1)
    document.add_paragraph("From 2 pm.")

    assert extract("docx", save(document)).sections == [
        Section("Welcome"),
        Section(
            "Small pets.\n\nNo parrots.\n\nItem | Price\nFee | R$ 40 | night",
            headings=["Rules", "Pets"],
        ),
        Section("From 2 pm.", headings=["Hours"]),
    ]


def test_markdown_headings_outside_code() -> None:
    text = "Intro\n# Rules #\n## Pets\nYes\n```\n# not a heading\n```\n# Hours\n#tag\n"

    assert extract("md", text.encode()).sections == [
        Section("Intro"),
        Section("Yes\n```\n# not a heading\n```", headings=["Rules", "Pets"]),
        Section("#tag", headings=["Hours"]),
    ]


def test_a_heading_with_nothing_below_is_not_lost() -> None:
    text = "# Contact\n## Phone: 9999\n## Email\na@b.c\n# The end"

    assert extract("md", text.encode()).sections == [
        Section("Phone: 9999", headings=["Contact"]),
        Section("a@b.c", headings=["Contact", "Email"]),
        Section("The end"),
    ]


def test_an_empty_heading_does_not_repeat_the_one_above() -> None:
    # common in Word: an empty line that kept the style of a heading
    assert extract("md", b"# Rules\nBe kind\n## \n# Hours\n2 pm").sections == [
        Section("Be kind", headings=["Rules"]),
        Section("2 pm", headings=["Hours"]),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_accents_survive_old_encodings(encoding: str) -> None:
    assert extract("txt", "Diária: R$ 250 € café".encode(encoding)).sections == [
        Section("Diária: R$ 250 € café")
    ]


def test_the_text_is_cleaned_but_keeps_its_shape() -> None:
    assert extract("txt", b"\n\n  Item 1   \r\n\r\n\r\n\r\nItem\x00 2\r").sections == [
        Section("  Item 1\n\nItem 2")
    ]


@pytest.mark.parametrize(("kind", "content"), [("pdf", b"%PDF-1.7 broken"), ("docx", DOCX[:-30])])
def test_a_damaged_file_is_refused(kind: DocumentKind, content: bytes) -> None:
    with pytest.raises(UnreadableFileError):
        extract(kind, content)


def test_the_error_does_not_show_what_was_in_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: object) -> None:
        raise ValueError("unexpected token: my secret")

    monkeypatch.setattr(extraction, "PdfReader", fail)

    with pytest.raises(UnreadableFileError) as error:
        extract("pdf", b"%PDF-1.7")

    assert str(error.value) == "ValueError"
    assert error.value.__suppress_context__


def test_a_zip_bomb_is_refused_before_being_opened() -> None:
    file = io.BytesIO(DOCX)
    with zipfile.ZipFile(file, "a", zipfile.ZIP_DEFLATED) as package:
        package.writestr("word/media/bomb.xml", b"0" * 60 * 1024 * 1024)
    assert len(file.getvalue()) < 200_000

    with pytest.raises(TooComplexError):
        extract("docx", file.getvalue())


def test_a_pdf_bomb_is_refused() -> None:
    bomb = build_pdf("", compressed=zlib.compress(b"\n" * 200 * 1024 * 1024))
    assert len(bomb) < 300_000

    with pytest.raises(TooComplexError):
        extract("pdf", bomb)


def test_too_many_pages_or_too_much_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(extraction, "MAX_PAGES", 2)
    monkeypatch.setattr(extraction, "MAX_CHARACTERS", 10)

    assert extract("pdf", build_pdf("12345", "67890"))
    for kind, content in [
        ("pdf", build_pdf("1", "2", "3")),
        ("pdf", build_pdf("123456", "78901")),
        ("txt", b"12345678901"),
        ("docx", build_docx("12345678901")),
    ]:
        with pytest.raises(TooComplexError):
            extract(kind, content)  # type: ignore[arg-type]
