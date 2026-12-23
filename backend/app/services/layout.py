"""Puts the lines found in an image in the order in which a person reads them.

The OCR says what is written and where. Read from top to bottom, two columns would become
nonsense, and the price of a table would be far from the product.
"""

from dataclasses import dataclass
from statistics import median

# Below it, a "column" is the column of a table, whose rows must stay together
PROSE_CHARACTERS = 20
PROSE_LINES = 3
# How many lines, like titles, may cross the space between two columns
MAX_CROSSING = 0.3


@dataclass(frozen=True)
class Line:
    text: str
    left: float
    top: float
    right: float
    bottom: float

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def height(self) -> float:
        return self.bottom - self.top


def arrange(lines: list[Line]) -> str:
    """The text of the page. Expects lines that are already horizontal."""
    if not lines:
        return ""
    space = _find_space_between_columns(lines)
    if space is None:
        return _join_rows(lines)

    left, right, crossing = _divide(lines, space)
    blocks = []
    # A title that crosses the page separates what is above from what is below it
    limits = [*sorted(line.middle for line in crossing), float("inf")]
    above = float("-inf")
    for limit in limits:
        for side in (left, right):
            blocks.append(arrange([line for line in side if above < line.middle <= limit]))
        blocks.append(_join_rows([line for line in crossing if line.middle == limit]))
        above = limit
    return "\n\n".join(block for block in blocks if block)


def _divide(lines: list[Line], space: float) -> tuple[list[Line], list[Line], list[Line]]:
    left = [line for line in lines if line.right <= space]
    right = [line for line in lines if line.left >= space]
    crossing = [line for line in lines if line.left < space < line.right]
    return left, right, crossing


def _find_space_between_columns(lines: list[Line]) -> float | None:
    best: tuple[int, float] | None = None
    for candidate in {line.left for line in lines}:
        left, right, crossing = _divide(lines, candidate)
        if (
            _is_prose(left)
            and _is_prose(right)
            and len(crossing) <= MAX_CROSSING * len(lines)
            and (best is None or (len(crossing), candidate) < best)
        ):
            best = (len(crossing), candidate)
    return best[1] if best else None


def _is_prose(lines: list[Line]) -> bool:
    return (
        len(lines) >= PROSE_LINES and median(len(line.text) for line in lines) >= PROSE_CHARACTERS
    )


def _join_rows(lines: list[Line]) -> str:
    """One line for each row, so that a value stays next to its name."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda line: line.middle):
        previous = rows[-1] if rows else []
        if previous and line.middle - previous[0].middle < 0.5 * min(
            line.height, previous[0].height
        ):
            previous.append(line)
        else:
            rows.append([line])

    text = ""
    for number, row in enumerate(rows):
        row.sort(key=lambda line: line.left)
        if number > 0:
            space = min(line.top for line in row) - max(line.bottom for line in rows[number - 1])
            # A bigger space is a new paragraph: the text will be cut there
            text += "\n\n" if space > 0.8 * row[0].height else "\n"
        for position, line in enumerate(row):
            if position > 0:
                distance = line.left - row[position - 1].right
                text += " | " if distance > line.height else " "
            text += line.text
    return text
