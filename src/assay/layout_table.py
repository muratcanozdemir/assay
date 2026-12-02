"""Parse a results table from positioned words (see `assay.pdf_words`).

Columns are centered, and the header labels are centered on their columns, so
each header word's center is that column's anchor. Every cell token is
assigned to its nearest anchor. A row's standard errors sit on the `±` line
that follows it.

Every ambiguity raises ParseError: a token far from all anchors, two tokens in
one column, a value without its error, an error under an empty cell, a missing
cell. A table that parses is one whose every cell was accounted for.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from assay.pdf_words import Word

VALUE = re.compile(r"^([−-]?)(\d*\.\d+|\d+)(\*{1,3}|ns)?$")
SEM = re.compile(r"^±(\d*\.\d+|\d+)$")
MARK = re.compile(r"^(\*{1,3}|ns)$")
NOT_APPLICABLE = "–"
NOT_SUPPORTED = "·"

ANCHOR_TOLERANCE = 3.0  # pt between a token's center and its column anchor


class ParseError(Exception):
    pass


class CellStatus(StrEnum):
    VALUE = "value"
    NOT_APPLICABLE = "not_applicable"  # –: not applicable to the architecture
    NOT_SUPPORTED = "not_supported"  # ·: perturbation modality not supported


@dataclass(frozen=True)
class Cell:
    status: CellStatus
    mean: float | None = None
    sem: float | None = None
    mark: str | None = None  # significance superscript: "***", "**", "*", "ns"


@dataclass(frozen=True)
class Row:
    label: str  # label text of the row, in reading order
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    anchors: tuple[float, ...]
    rows: tuple[Row, ...]


def _match(pattern: re.Pattern[str], text: str) -> re.Match[str]:
    m = pattern.match(text)
    if m is None:
        raise ParseError(f"{text!r} does not match {pattern.pattern}")
    return m


def _is_cell(text: str) -> bool:
    return text in (NOT_APPLICABLE, NOT_SUPPORTED) or VALUE.match(text) is not None


def _centers(w: Word) -> list[float]:
    """Candidate alignment centers for a token.

    Tables differ in whether a column centers a value together with its
    significance mark or the number alone, so a marked value offers both.
    """
    centers = [w.xc]
    if len(w.parts) > 1 and MARK.match(w.parts[-1].text):
        number = w.parts[:-1]
        centers.append((number[0].x0 + number[-1].x1) / 2)
    return centers


def _where(line: list[Word]) -> str:
    return f"y={line[0].yc:.1f} {' '.join(w.text for w in line)[:60]!r}"


def parse(header: list[Word], body: list[list[Word]], first_column: str) -> Table:
    """Parse a table from its header line and the body lines below it.

    `first_column` names the header word where the data columns start;
    words left of it are label columns. Body words left of the header's first
    word (margin labels such as a rotated "Chemical") are ignored.
    """
    names = [w.text for w in header]
    if first_column not in names:
        raise ParseError(f"header {names} lacks {first_column!r}")
    data = header[names.index(first_column) :]
    columns = tuple(w.text for w in data)
    anchors = tuple(w.xc for w in data)
    n = len(columns)
    if any(b - a <= 2 * ANCHOR_TOLERANCE for a, b in zip(anchors, anchors[1:])):
        raise ParseError(f"header columns too close to separate: {anchors}")
    margin_x = header[0].x0 - 1.0
    label_x = data[0].x0 - ANCHOR_TOLERANCE  # labels end left of the first column

    def column_of(w: Word, line: list[Word]) -> int:
        fits = {c for x in _centers(w) for c in range(n)
                if abs(x - anchors[c]) <= ANCHOR_TOLERANCE}
        if len(fits) != 1:
            problem = "fits no column" if not fits else "fits several columns"
            raise ParseError(f"{w.text!r} at x={w.xc:.1f} {problem}: {_where(line)}")
        return fits.pop()

    # Group lines into rows: a row ends at its ± line.
    groups: list[tuple[list[list[Word]], list[Word]]] = []
    pending: list[list[Word]] = []
    for raw in body:
        line = [w for w in raw if w.x0 >= margin_x]
        if not line:
            continue
        sems = [SEM.match(w.text) is not None for w in line]
        if all(sems):
            if not pending:
                raise ParseError(f"± line with no row above it: {_where(line)}")
            groups.append((pending, line))
            pending = []
        elif any(sems):
            raise ParseError(f"± values mixed with other text: {_where(line)}")
        else:
            pending.append(line)
    if pending:
        raise ParseError(f"row without a ± line: {_where(pending[0])}")

    rows: list[Row] = []
    for value_lines, sem_line in groups:
        label: list[str] = []
        slots: dict[int, str] = {}
        for line in value_lines:
            for w in line:
                if w.x1 <= label_x:
                    if _is_cell(w.text):
                        raise ParseError(f"cell {w.text!r} in label area: {_where(line)}")
                    label.append(w.text)
                    continue
                if not _is_cell(w.text):
                    raise ParseError(f"unexpected token {w.text!r}: {_where(line)}")
                col = column_of(w, line)
                if col in slots:
                    raise ParseError(f"two cells in column {columns[col]}: {_where(line)}")
                slots[col] = w.text
        where = _where(value_lines[0])
        if len(slots) != n:
            missing = [columns[c] for c in range(n) if c not in slots]
            raise ParseError(f"missing cells {missing}: {where}")
        if not label:
            raise ParseError(f"row has no label: {where}")

        errs: dict[int, float] = {}
        for w in sem_line:
            col = column_of(w, sem_line)
            if col in errs:
                raise ParseError(f"two errors in column {columns[col]}: {where}")
            errs[col] = float(_match(SEM, w.text).group(1))

        cells: list[Cell] = []
        for c in range(n):
            text = slots[c]
            if text in (NOT_APPLICABLE, NOT_SUPPORTED):
                if c in errs:
                    raise ParseError(f"error under empty {columns[c]}: {where}")
                status = (CellStatus.NOT_APPLICABLE if text == NOT_APPLICABLE
                          else CellStatus.NOT_SUPPORTED)
                cells.append(Cell(status))
                continue
            if c not in errs:
                raise ParseError(f"{columns[c]} value has no error: {where}")
            sign, digits, mark = _match(VALUE, text).groups()
            mean = -float(digits) if sign else float(digits)
            cells.append(Cell(CellStatus.VALUE, mean, errs[c], mark))
        rows.append(Row(" ".join(label), tuple(cells)))

    return Table(columns, anchors, tuple(rows))
