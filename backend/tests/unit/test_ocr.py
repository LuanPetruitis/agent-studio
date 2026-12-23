"""These use the real models, which come inside the package."""

from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import ocr
from app.services.ocr import (
    MAX_PIXELS,
    ImageTooLargeError,
    _widen,
    draw_page,
    open_image,
    read_image,
)
from tests.helpers import build_pdf, build_scan, draw_paper, save_image

LINES = [
    "A room costs R$ 389,90 and small pets are",
    "welcome for R$ 40,00 a night. Bookings by",
    "phone, from 8 am to 9 pm: (12) 3892-4471.",
]


@pytest.mark.parametrize("degrees", [0, 4, 90, 176, 270])
def test_the_page_can_be_in_any_direction(degrees: int) -> None:
    paper = draw_paper(*LINES).rotate(degrees, expand=True, fillcolor="white")

    assert read_image(paper).split() == " ".join(LINES).split()


def test_a_price_alone_is_not_upside_down() -> None:
    paper = Image.new("RGB", (1000, 900), "white")
    pen, font = ImageDraw.Draw(paper), ImageFont.load_default(16)
    # the engine, when it can choose for each line, reads 06'9 and 80'8
    prices = ["0,00", "0,60", "9,00", "8,08", "6,90", "0,80", "88,00", "0,90", "60,00", "1,00"]
    for number, price in enumerate(prices):
        pen.text((60, 40 + 70 * number), f"Item number {number} of the list", 0, font)
        pen.text((700, 40 + 70 * number), price, 0, font)

    rows = [row for row in read_image(paper).split("\n") if row]

    assert [row.split(" | ")[-1] for row in rows] == prices


def test_portuguese_accents() -> None:
    text = "Não há devolução: a diária é às 14h, e o avô põe três maçãs."

    assert read_image(draw_page(build_pdf(text), 1)) == text


def test_an_empty_page_has_no_text() -> None:
    assert read_image(draw_paper()) == ""


def test_the_note_of_the_phone_about_the_direction_is_followed() -> None:
    photo = Image.new("RGB", (40, 20))
    exif = Image.Exif()
    exif[0x0112] = 6  # the camera was on its side

    assert open_image(save_image(photo, "JPEG", exif=exif)).size == (20, 40)


def test_what_is_transparent_is_white() -> None:
    assert open_image(save_image(Image.new("RGBA", (9, 9)))).getpixel((0, 0)) == (255, 255, 255)


def test_large_images_are_reduced_and_gigantic_ones_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    large = open_image(save_image(Image.new("L", (4000, 2000))))
    assert 0.99 * MAX_PIXELS < large.width * large.height < 1.01 * MAX_PIXELS
    assert large.width / large.height == pytest.approx(2, rel=0.01)

    monkeypatch.setattr(ocr, "MAX_ORIGINAL_PIXELS", 99)
    with pytest.raises(ImageTooLargeError):
        open_image(save_image(Image.new("L", (10, 10))))


@pytest.mark.parametrize("size", [(1, 4000), (30_000, 20), (3, 3000), (1000, 900)])
def test_a_strip_is_not_enlarged_until_the_memory_ends(size: tuple[int, int]) -> None:
    paper = _widen(Image.new("RGB", size, "red"))

    # the engine makes the shorter side 736
    scale = max(1.0, 736 / min(paper.size))
    assert paper.width * paper.height * scale**2 < 2 * MAX_PIXELS
    assert paper.getpixel((0, 0)) == (255, 0, 0)


def test_the_engine_never_receives_a_strip(monkeypatch: pytest.MonkeyPatch) -> None:
    received = []

    def engine(pixels: Any, **_: bool) -> Any:
        received.append(pixels.shape)
        return SimpleNamespace(boxes=None)

    monkeypatch.setattr(ocr, "_engine", lambda: engine)

    assert read_image(Image.new("RGB", (1, 4000))) == ""
    assert received == [(4000, 500, 3)]


def test_a_strip_of_text_is_read() -> None:
    strip = draw_paper("Check-in at 2 pm costs R$ 40,00").crop((60, 95, 660, 145))

    text = read_image(strip)

    assert text.startswith("Check-in at 2")
    assert text.endswith("R$ 40,00")


def test_other_formats_are_not_opened() -> None:
    with pytest.raises(OSError):
        open_image(save_image(Image.new("L", (9, 9)), "GIF"))


def test_the_right_page_of_the_pdf_is_drawn() -> None:
    scan = build_scan(Image.new("RGB", (100, 200), "red"), Image.new("RGB", (100, 200), "blue"))

    page = draw_page(scan, 2)

    red, _, blue = page.getpixel((page.width // 2, page.height // 2))  # type: ignore[misc]
    assert blue > 200 > red
    normal = draw_page(build_pdf("Pets"), 1)
    assert normal.width * normal.height == pytest.approx(MAX_PIXELS, rel=0.01)
