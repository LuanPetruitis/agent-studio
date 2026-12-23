import io
import zipfile

import pytest
from PIL import Image

from app.models.document import DocumentKind
from app.services.files import (
    EmptyFileError,
    UnsupportedFileError,
    WrongContentError,
    check_content,
    clean_name,
    find_kind,
)
from tests.helpers import DOCX, PDF, save_image


@pytest.mark.parametrize(
    ("sent", "shown"),
    [
        ("rules.pdf", "rules.pdf"),
        ("../../etc/passwd.txt", "passwd.txt"),
        ("C:\\Users\\ana\\rules.pdf", "rules.pdf"),
        ("  rules\r\n\x00.pdf ", "rules.pdf"),
        ("invoice\u202efdp.txt", "invoicefdp.txt"),  # would be shown as "invoicetxt.pdf"
        ("cafe\u0301.md", "caf\u00e9.md"),
        ("a" * 300 + ".pdf", "a" * 196 + ".pdf"),
        ("folder/", ""),
    ],
)
def test_the_name_is_only_something_to_show(sent: str, shown: str) -> None:
    assert clean_name(sent) == shown


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("a.pdf", "pdf"),
        ("A.B.DOCX", "docx"),
        ("a.txt", "txt"),
        ("a.md", "md"),
        ("a.jpg", "jpg"),
        ("a.JPEG", "jpg"),
        ("a.png", "png"),
    ],
)
def test_the_extension_decides_the_kind(name: str, kind: str) -> None:
    assert find_kind(name) == kind


@pytest.mark.parametrize("name", ["", "pdf", ".pdf", "a.pdf.exe", "a.doc", "a.html"])
def test_other_extensions_are_not_supported(name: str) -> None:
    with pytest.raises(UnsupportedFileError):
        find_kind(name)


def zip_with(name: str) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as package:
        package.writestr(name, "x")
    return file.getvalue()


@pytest.mark.parametrize(
    ("kind", "content"),
    [
        ("pdf", PDF),
        ("pdf", b"\n\n" + PDF),
        ("docx", DOCX),
        ("txt", "Olá".encode()),
        ("txt", "Olá".encode("cp1252")),  # the old Windows encoding is still text
        ("md", b"# Title"),
        ("jpg", save_image(Image.new("L", (9, 9)), "JPEG")),
        ("png", save_image(Image.new("L", (9, 9)))),
    ],
)
def test_real_files_are_accepted(kind: DocumentKind, content: bytes) -> None:
    check_content(kind, content)


@pytest.mark.parametrize(
    ("kind", "content"),
    [
        ("pdf", b"MZ this is a program"),
        ("pdf", b"x" * 2000 + PDF),
        ("docx", PDF),
        ("docx", zip_with("xl/workbook.xml")),  # a spreadsheet is a zip too
        ("docx", DOCX[:-30]),  # cut in the middle
        ("txt", b"\x89PNG\x00\x00"),
        ("md", DOCX),
        ("jpg", save_image(Image.new("L", (9, 9)))),
        ("png", save_image(Image.new("L", (9, 9)), "JPEG")),
        ("png", PDF),
    ],
)
def test_a_file_that_is_something_else_is_refused(kind: DocumentKind, content: bytes) -> None:
    with pytest.raises(WrongContentError):
        check_content(kind, content)


@pytest.mark.parametrize("content", [b"", b" \r\n\t "])
def test_an_empty_file_is_refused(content: bytes) -> None:
    with pytest.raises(EmptyFileError):
        check_content("txt", content)
