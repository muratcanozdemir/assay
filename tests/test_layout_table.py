import pytest

from assay.layout_table import CellStatus, ParseError, parse
from assay.pdf_words import Word, lines

COLS = {"CG": 100.0, "A": 150.0, "B": 200.0}  # column -> center x


def word(xc: float, y: float, text: str, width: float = 12.0) -> Word:
    return Word(xc - width / 2, y, xc + width / 2, y + 6, text)


def header(y: float = 0.0) -> list[Word]:
    return [word(20, y, "Dataset"), word(50, y, "Split")] + [word(x, y, n, 8) for n, x in COLS.items()]


def row(y: float, label: str, cells: dict[str, str]) -> list[Word]:
    out = [word(20 + 12 * i, y, t, 10) for i, t in enumerate(label.split())]
    return out + [word(COLS[c], y, t) for c, t in cells.items()]


def marked(xc: float, y: float, number: str, mark: str, centered_on_number: bool) -> list[Word]:
    """A value plus a touching superscript, centered either way."""
    nw, mw = 14.0, 8.0
    if centered_on_number:
        x0 = xc - nw / 2
    else:
        x0 = xc - (nw + mw) / 2
    return [Word(x0, y, x0 + nw, y + 6, number), Word(x0 + nw, y - 1, x0 + nw + mw, y + 4, mark)]


def table(body_words: list[Word]):
    return parse(header(), lines(body_words), "CG")


def test_parses_values_errors_and_empty_cells():
    t = table(
        row(20, "Tahoe Unseen", {"CG": ".759", "A": "–", "B": "−.017"})
        + row(28, "", {"CG": "±.012", "B": "±.013"})
    )
    assert t.columns == ("CG", "A", "B")
    (r,) = t.rows
    assert r.label == "Tahoe Unseen"
    cg, a, b = r.cells
    assert (cg.status, cg.mean, cg.sem) == (CellStatus.VALUE, 0.759, 0.012)
    assert a.status is CellStatus.NOT_APPLICABLE and a.mean is None
    assert (b.mean, b.sem) == (-0.017, 0.013)


@pytest.mark.parametrize("centered_on_number", [True, False])
def test_marked_value_aligns_under_either_convention(centered_on_number):
    body = (
        row(20, "X Y", {"A": "·", "B": ".5"})
        + marked(COLS["CG"], 20, ".759", "***", centered_on_number)
        + row(28, "", {"CG": "±.012", "B": "±.01"})
    )
    cg = table(body).rows[0].cells[0]
    assert (cg.mean, cg.mark) == (0.759, "***")
    assert table(body).rows[0].cells[1].status is CellStatus.NOT_SUPPORTED


def test_row_split_across_lines_is_joined():
    body = (
        row(20, "Within study", {"CG": ".530", "A": "–"})
        + row(23.5, "TISCH2", {"B": ".240"})  # same row, next visual line
        + row(30, "", {"CG": "±.011", "B": "±.007"})
    )
    lines_ = lines(body)
    assert len(lines_) == 3
    r = parse(header(), lines_, "CG").rows[0]
    assert r.label == "Within study TISCH2"
    assert r.cells[2].mean == 0.24


def test_token_off_every_column_fails():
    body = row(20, "X Y", {"CG": ".1", "A": ".2"}) + [word(175, 20, ".3")] + row(28, "", {"CG": "±.1", "A": "±.1"})
    with pytest.raises(ParseError, match="fits no column"):
        table(body)


def test_missing_cell_fails():
    body = row(20, "X Y", {"CG": ".1", "A": ".2"}) + row(28, "", {"CG": "±.1", "A": "±.1"})
    with pytest.raises(ParseError, match="missing cells"):
        table(body)


def test_two_cells_in_one_column_fail():
    body = (
        row(20, "X Y", {"CG": ".1", "A": ".2", "B": ".3"})
        + row(23.5, "", {"B": ".4"})
        + row(30, "", {"CG": "±.1", "A": "±.1", "B": "±.1"})
    )
    with pytest.raises(ParseError, match="two cells"):
        table(body)


def test_value_without_error_fails():
    body = row(20, "X Y", {"CG": ".1", "A": ".2", "B": ".3"}) + row(28, "", {"CG": "±.1", "A": "±.1"})
    with pytest.raises(ParseError, match="has no error"):
        table(body)


def test_error_under_empty_cell_fails():
    body = row(20, "X Y", {"CG": ".1", "A": "–", "B": ".3"}) + row(28, "", {"CG": "±.1", "A": "±.1", "B": "±.1"})
    with pytest.raises(ParseError, match="under empty"):
        table(body)


def test_row_without_error_line_fails():
    with pytest.raises(ParseError, match="without a ± line"):
        table(row(20, "X Y", {"CG": ".1", "A": ".2", "B": ".3"}))


def test_margin_labels_are_ignored():
    body = (
        [Word(0, 10, 6, 40, "Chemical")]  # rotated, left of the Dataset column
        + row(20, "X Y", {"CG": ".1", "A": ".2", "B": ".3"})
        + row(28, "", {"CG": "±.1", "A": "±.1", "B": "±.1"})
    )
    assert table(body).rows[0].label == "X Y"


def test_header_without_first_column_fails():
    with pytest.raises(ParseError, match="lacks"):
        parse(header(), [], "ZZ")
