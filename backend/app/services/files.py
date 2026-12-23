"""Decides if a received file is what it claims to be. Nothing here trusts the sender."""

import io
import unicodedata
import zipfile
from pathlib import PurePosixPath
from typing import get_args

from app.models.document import DocumentKind

MAX_NAME_LENGTH = 200
KINDS: tuple[DocumentKind, ...] = get_args(DocumentKind)
OTHER_EXTENSIONS: dict[str, DocumentKind] = {"jpeg": "jpg"}


class UnsupportedFileError(Exception):
    """Not one of the kinds we can read."""


class EmptyFileError(Exception):
    """There is nothing inside."""


class WrongContentError(Exception):
    """The content does not match the extension, or the file is damaged."""


def clean_name(name: str) -> str:
    """Keep only what is good to show: no folders, no invisible characters."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    # A Mac sends "ã" as two characters, and the same name would look different in a search
    name = unicodedata.normalize("NFC", name)
    # Category C: line breaks, null and the marks that write "fdp.exe" as "exe.pdf"
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C").strip()
    path = PurePosixPath(name)
    return path.stem[: MAX_NAME_LENGTH - len(path.suffix)] + path.suffix if name else ""


def find_kind(name: str) -> DocumentKind:
    extension = PurePosixPath(name).suffix.lower().removeprefix(".")
    if extension in OTHER_EXTENSIONS:
        return OTHER_EXTENSIONS[extension]
    for kind in KINDS:
        if extension == kind:
            return kind
    raise UnsupportedFileError


def _is_docx(content: bytes) -> bool:
    """A .docx is a zip with fixed names inside. Only the list of names is read here."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as package:
            return "word/document.xml" in package.namelist()
    # A damaged zip can fail in several ways, and all of them mean the same to us
    except Exception:
        return False


def check_content(kind: DocumentKind, content: bytes) -> None:
    if not content.strip():
        raise EmptyFileError
    match kind:
        case "pdf":
            # The format allows some garbage before the signature
            valid = b"%PDF-" in content[:1024]
        case "docx":
            valid = _is_docx(content)
        case "jpg":
            valid = content.startswith(b"\xff\xd8\xff")
        case "png":
            valid = content.startswith(b"\x89PNG\r\n\x1a\n")
        case "txt" | "md":
            # Text has no null byte. Images, programs and zips almost always do
            valid = b"\x00" not in content
    if not valid:
        raise WrongContentError
