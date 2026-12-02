"""Words with their PDF coordinates, via poppler's `pdftotext -bbox`.

`pdftotext -layout` approximates geometry with character columns and can
squeeze a row locally, shifting values into a neighbouring column. The bbox
output carries each word's real position in points, which is what a table
parser needs.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path

TOUCH_GAP = 0.5  # pt: words this close on one line are one token (".759" + "***")
LINE_GAP = 3.0  # pt: words whose vertical centers differ less share a line


@dataclass(frozen=True)
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    # The original words, left to right, when this word was merged from
    # touching pieces (".759" + "***"); empty for an unmerged word.
    parts: tuple[Word, ...] = ()

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass(frozen=True)
class Page:
    number: int  # 1-based
    words: tuple[Word, ...]


class _BboxParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.pages: list[list[Word]] = []
        self._attrs: dict[str, str] | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "page":
            self.pages.append([])
        elif tag == "word":
            self._attrs = {k: v or "" for k, v in attrs}
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._attrs is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "word" and self._attrs is not None:
            a = self._attrs
            if not self.pages:
                raise ValueError("word outside any page")
            self.pages[-1].append(Word(
                float(a["xmin"]), float(a["ymin"]), float(a["xmax"]), float(a["ymax"]),
                "".join(self._text),
            ))
            self._attrs = None


def parse_bbox(html: str) -> list[Page]:
    p = _BboxParser()
    p.feed(html)
    p.close()
    return [Page(i + 1, tuple(ws)) for i, ws in enumerate(p.pages)]


def extract(pdf_path: Path) -> str:
    out = subprocess.run(
        ["pdftotext", "-bbox", "-enc", "UTF-8", str(pdf_path), "-"],
        check=True, capture_output=True,
    )
    return out.stdout.decode("utf-8")


def version() -> str:
    out = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    return (out.stderr or out.stdout).splitlines()[0].strip()


def lines(words: tuple[Word, ...] | list[Word]) -> list[list[Word]]:
    """Group words into visual lines, top to bottom, each sorted left to right.

    Touching words on a line are merged into one token, so a value and its
    superscript, or `±` and its number, become a single cell.
    """
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.yc, w.x0)):
        if rows and abs(w.yc - rows[-1][0].yc) < LINE_GAP:
            rows[-1].append(w)
        else:
            rows.append([w])
    merged: list[list[Word]] = []
    for row in rows:
        out: list[Word] = []
        for w in sorted(row, key=lambda w: w.x0):
            # Touching boxes can overlap by float noise, so the gap may be
            # a hair negative.
            if out and abs(w.x0 - out[-1].x1) < TOUCH_GAP:
                prev = out[-1]
                out[-1] = replace(
                    prev, x1=w.x1, y0=min(prev.y0, w.y0), y1=max(prev.y1, w.y1),
                    text=prev.text + w.text, parts=(prev.parts or (prev,)) + (w,),
                )
            else:
                out.append(w)
        merged.append(out)
    return merged


def line_text(line: list[Word]) -> str:
    return " ".join(w.text for w in line)
