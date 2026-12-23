"""Reads the text of an image: a photo, or a page that was scanned.

Runs in a separate process (see reading.py). The models come inside the package: nothing is
downloaded and nothing leaves this computer. See docs/decisoes/014 for the comparison.
"""

import io
import math
import os
from functools import cache
from typing import Any

import numpy as np
import pypdfium2
from PIL import Image, ImageOps

# First, because it turns off the telemetry of the library that rapidocr uses
from app.core.onnx import onnxruntime  # noqa: F401
from app.services.layout import Line, arrange

# The number that decides time and memory. An A4 page has 170 dots per inch with it
MAX_PIXELS = 3_000_000
# Larger than the photos of any phone. A small file can declare a gigantic image
MAX_ORIGINAL_PIXELS = 60_000_000
# The engine enlarges the shorter side to 736: a strip of 1 x 4,000 would become 2 billion pixels
MAX_PROPORTION = 8
# Lines used to know which side of the page is up
SAMPLE_LINES = 5
# Less than this makes no difference, and turning an image costs a little sharpness
STRAIGHT_DEGREES = 0.3


class ImageTooLargeError(Exception):
    """Opening it would take too much memory."""


@cache
def _engine() -> Any:
    # Loading takes longer than importing everything else, and only some files need it
    from rapidocr import RapidOCR

    return RapidOCR(
        params={
            "Global.log_level": "error",
            # Our own limit counts pixels: the paper of a receipt is long and narrow
            "Global.max_side_len": 20_000,
            "EngineConfig.onnxruntime.intra_op_num_threads": min(4, os.cpu_count() or 1),
        }
    )


def open_image(content: bytes) -> Image.Image:
    image: Image.Image = Image.open(io.BytesIO(content), formats=("JPEG", "PNG"))
    if image.width * image.height > MAX_ORIGINAL_PIXELS:
        raise ImageTooLargeError
    # Phones save the photo lying down, with a note that says how to turn it
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        # What is transparent would become black, and hide black letters
        image = image.convert("RGBA")
        paper = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(paper, image)
    scale = math.sqrt(MAX_PIXELS / (image.width * image.height))
    if scale < 1:
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    return image.convert("RGB")


def draw_page(content: bytes, page_number: int) -> Image.Image:
    """The page of a PDF as a person sees it."""
    document = pypdfium2.PdfDocument(content)
    try:
        page = document[page_number - 1]
        scale = math.sqrt(MAX_PIXELS / (page.get_width() * page.get_height()))
        # At most 300 dots per inch: a tiny page does not get better by being larger
        image: Image.Image = page.render(scale=min(scale, 300 / 72)).to_pil()
        return image.convert("RGB")
    finally:
        document.close()


def _widen(image: Image.Image) -> Image.Image:
    """Put a strip on a wider white paper, instead of letting it be enlarged."""
    if min(image.size) * MAX_PROPORTION >= max(image.size):
        return image
    # The paper has to respect the limit of pixels too
    longest = int(math.sqrt(MAX_PIXELS * MAX_PROPORTION))
    if max(image.size) > longest:
        scale = longest / max(image.size)
        image = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        )
    shortest = math.ceil(max(image.size) / MAX_PROPORTION)
    paper = Image.new("RGB", (max(image.width, shortest), max(image.height, shortest)), "white")
    paper.paste(image)
    return paper


def read_image(image: Image.Image) -> str:
    image = _widen(image)
    # Every option each time, because the engine remembers the ones of the last call
    found = _engine()(np.asarray(image), use_det=True, use_cls=False, use_rec=False)
    if found.boxes is None:
        return ""
    angle = _find_angle(image, np.asarray(found.boxes, dtype=float))
    if abs(angle) > STRAIGHT_DEGREES:
        image = image.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor="white")
    # use_cls would ask again for each line, and it takes a "0,00" alone for upside down
    found = _engine()(np.asarray(image), use_det=True, use_cls=False, use_rec=True)
    if not found.txts:
        return ""
    return arrange(
        [
            Line(text.strip(), *box.min(axis=0).tolist(), *box.max(axis=0).tolist())
            for text, box in zip(found.txts, np.asarray(found.boxes, dtype=float), strict=True)
        ]
    )


def _find_angle(image: Image.Image, corners: np.ndarray) -> float:
    """How many degrees the page was turned: 0 is upright, and 180 is upside down.

    corners has the four corners of each line, clockwise, as (x, y).
    """
    lengths = np.hypot(*(corners[:, 1:3] - corners[:, 0:2]).transpose(2, 0, 1)).max(axis=1)
    directions = []
    for line in np.argsort(lengths)[::-1][:SAMPLE_LINES]:
        top_left, top_right, bottom_right, bottom_left = corners[line]
        across, down = top_right - top_left, bottom_left - top_left
        size = (max(1, round(math.hypot(*across))), max(1, round(math.hypot(*down))))
        outline = [*top_left, *bottom_left, *bottom_right, *top_right]
        piece = np.asarray(
            image.transform(size, Image.Transform.QUAD, outline, Image.Resampling.BICUBIC)
        )
        direction = across
        if size[1] >= 1.5 * size[0]:
            # The same as the engine does: a tall piece is a line that goes up or down
            piece, direction = np.ascontiguousarray(np.rot90(piece)), down
        side = _engine()(piece, use_det=False, use_cls=True, use_rec=False).cls_res[0][0]
        if "180" in side:
            direction = -direction
        directions.append(direction / max(1.0, float(np.hypot(*direction))))
    # The one that agrees the most with the others: a mistake in one line changes nothing
    votes = np.array(directions)
    x, y = votes[(votes @ votes.T).sum(axis=1).argmax()]
    return math.degrees(math.atan2(y, x))
