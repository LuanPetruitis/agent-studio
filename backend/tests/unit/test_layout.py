from app.services.layout import Line, arrange


def line(text: str, left: float, row: float, width: float = 300) -> Line:
    """Each row has 20 of height, and there are 10 between them."""
    return Line(text, left, row * 30, left + width, row * 30 + 20)


def column(name: str, left: float, first_row: float = 0) -> list[Line]:
    return [line(f"{name} has a long line number {i}", left, first_row + i) for i in range(3)]


def test_nothing_gives_nothing() -> None:
    assert arrange([]) == ""


def test_a_row_of_a_table_stays_together() -> None:
    cells = [line("R$ 40,00", 500, 0.2, 80), line("Pets", 0, 0, 60), line("Free", 500, 1, 50)]

    assert arrange([*cells, line("Kids", 0, 1, 60)]) == "Pets | R$ 40,00\nKids | Free"


def test_pieces_of_the_same_sentence_are_joined_by_a_space() -> None:
    assert arrange([line("are welcome", 310, 0), line("Pets", 0, 0)]) == "Pets are welcome"


def test_a_bigger_space_is_a_new_paragraph() -> None:
    assert arrange([line("a", 0, 0), line("b", 0, 1), line("c", 0, 3)]) == "a\nb\n\nc"


def test_columns_are_read_one_after_the_other() -> None:
    lines = [*column("Right", 400), *column("Left", 0)]

    text = arrange(sorted(lines, key=lambda line: line.top)).split("\n")

    assert [row.split()[0] for row in text if row] == ["Left"] * 3 + ["Right"] * 3


def test_a_title_separates_what_is_above_from_what_is_below() -> None:
    lines = [
        *(column("A", 0) + column("B", 400)),
        line("A title in the middle of the page", 0, 4, 700),
        *(column("C", 0, 6) + column("D", 400, 6)),
    ]

    text = [row for row in arrange(lines).split("\n") if row]

    assert "".join(row[0] for row in text) == "AAABBB" + "A" + "CCCDDD"
    assert text[6] == "A title in the middle of the page"


def test_a_table_with_long_names_is_not_two_columns() -> None:
    lines = [line(f"A product with a long name {i}", 0, i) for i in range(5)]
    lines += [line(f"R$ {i},00", 500, i, 60) for i in range(5)]

    assert arrange(lines).split("\n")[1] == "A product with a long name 1 | R$ 1,00"
