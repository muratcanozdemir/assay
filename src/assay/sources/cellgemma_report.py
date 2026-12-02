"""Published per-setting results from the CellGemma technical report.

Source: "Predicting Transcriptional Responses to Diverse Perturbations with
CellGemma", appendix Tables A.9–A.20: every model, every one of the 32
benchmark settings, every metric, as mean and s.e.m. over held-out
perturbation–cell line pairs.

Build:  ASSAY_CACHE_DIR=... python -m assay.sources.cellgemma_report OUT_DIR

The PDF is pinned by SHA-256. Words and their coordinates come from poppler's
`pdftotext -bbox`, whose output can change across poppler versions, so its
version is recorded in the manifest and the extraction is content-addressed.
"""

from __future__ import annotations

import csv
import io
import platform
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from assay import layout_table, pdf_words
from assay.cache import Store, sha256
from assay.layout_table import ParseError
from assay.manifest import Manifest
from assay.pdf_words import Page, Word

PDF_URL = "https://storage.googleapis.com/deepmind-media/gemma/cellgemma-report.pdf"
PDF_SHA256 = "2bc6a2c2274f14bbab0afdad8dfdecb010e6844645d7f0885d92acf4bac69df8"

CANDIDATE = "CG"

# Header abbreviation -> (canonical name, role). Order must match the tables.
METHODS: dict[str, tuple[str, str]] = {
    "CG": ("CellGemma", "candidate"),
    "TxPert": ("TxPert", "competitor"),
    "GEARS": ("GEARS", "competitor"),
    "scGPT": ("scGPT", "competitor"),
    "Tx1-3B": ("Tx1-3B", "competitor"),
    "SE600M": ("STATE-SE 600M", "competitor"),
    "Rhaist": ("Rhaister", "competitor"),
    "MLP": ("MLP", "competitor"),
    "C2S": ("C2S-Scale 27B", "competitor"),
    "MS": ("mean shift", "reference"),
    "UB": ("upper bound", "reference"),
    "CC": ("control cell", "reference"),
}

DATASETS: dict[str, str] = {
    "Tahoe-100M": "chemical",
    "EmeraldBay": "chemical",
    "SciPlex": "chemical",
    "L1000": "chemical",
    "Nadig/Repl.": "genetic",
    "VCC": "genetic",
    "Norman": "genetic",
    "Parse PBMC": "cytokine",
    "Dong PBMC": "cytokine",
    "TISCH2": "clinical",
}

N_SETTINGS = 32


@dataclass(frozen=True)
class TableSpec:
    table: str
    caption: str  # exact start of the caption line
    metric: str
    param: str  # e.g. "k=20", "" when the metric has none
    higher_is_better: bool


TABLES: tuple[TableSpec, ...] = (
    TableSpec("A.9", "Table A.9 | Pearson Δ across all benchmark settings.", "pearson_delta", "", True),
    TableSpec("A.10", "Table A.10 | DEG 𝑅2 (𝑘 = 10) across all", "deg_r2", "k=10", True),
    TableSpec("A.10", "Table A.10 | DEG 𝑅2 , continued. 𝑘 = 20.", "deg_r2", "k=20", True),
    TableSpec("A.10", "Table A.10 | DEG 𝑅2 , continued. 𝑘 = 50.", "deg_r2", "k=50", True),
    TableSpec("A.10", "Table A.10 | DEG 𝑅2 , continued. 𝑘 = 100.", "deg_r2", "k=100", True),
    TableSpec("A.11", "Table A.11 | DEG overlap (𝑛 = 50) across all", "deg_overlap", "n=50", True),
    TableSpec("A.11", "Table A.11 | DEG overlap, continued. 𝑛 = 100.", "deg_overlap", "n=100", True),
    TableSpec("A.11", "Table A.11 | DEG overlap, continued. 𝑛 = 200.", "deg_overlap", "n=200", True),
    TableSpec("A.11", "Table A.11 | DEG overlap, continued. 𝑛 = 500.", "deg_overlap", "n=500", True),
    TableSpec("A.11", "Table A.11 | DEG overlap, continued. 𝑛 = 𝑁 .", "deg_overlap", "n=N", True),
    TableSpec("A.12", "Table A.12 | PR-AUC across all", "pr_auc", "", True),
    TableSpec("A.13", "Table A.13 | ROC-AUC across all", "roc_auc", "", True),
    TableSpec("A.14", "Table A.14 | DE direction match across all", "de_direction_match", "", True),
    TableSpec("A.15", "Table A.15 | DE significant-gene recall across all", "de_sig_recall", "", True),
    TableSpec("A.16", "Table A.16 | DE Spearman LFC across all", "de_spearman_lfc", "", True),
    TableSpec("A.17", "Table A.17 | DEG MMD (𝑘 = 20) across all", "deg_mmd", "k=20", False),
    TableSpec("A.18", "Table A.18 | DEG MMD (𝑘 = 100) across all", "deg_mmd", "k=100", False),
    TableSpec("A.19", "Table A.19 | DEG 1-Wasserstein distance (𝑘 = 20) across all", "deg_w1", "k=20", False),
    TableSpec("A.20", "Table A.20 | DEG 1-Wasserstein distance (𝑘 = 100) across all", "deg_w1", "k=100", False),
)

FIELDS: tuple[str, ...] = (
    "table", "metric", "param", "higher_is_better", "modality", "dataset",
    "split", "method", "method_name", "role", "status", "mean", "sem", "mark",
)

PAGE_NUMBER = re.compile(r"^\d+$")


def _squash(text: str) -> str:
    return "".join(text.split())


def _locate(pages: list[Page], spec: TableSpec) -> tuple[list[Word], list[list[Word]]]:
    """Return (header line, body lines) of the table captioned `spec.caption`.

    The body runs from below the header to the page number, or to the next
    caption if one starts on the same page.
    """
    key = _squash(spec.caption)
    hits: list[tuple[Page, list[list[Word]], int]] = []
    for page in pages:
        ls = pdf_words.lines(page.words)
        for i, line in enumerate(ls):
            if _squash(pdf_words.line_text(line)).startswith(key):
                hits.append((page, ls, i))
    if len(hits) != 1:
        raise ParseError(f"{spec.table} {spec.param}: caption found {len(hits)} times")
    page, ls, start = hits[0]
    header = next((i for i in range(start + 1, len(ls))
                   if {"Dataset", "Split"} <= {w.text for w in ls[i]}), None)
    if header is None:
        raise ParseError(f"{spec.table} {spec.param}: no header on page {page.number}")
    end = header + 1
    while end < len(ls):
        text = pdf_words.line_text(ls[end])
        if PAGE_NUMBER.match(text) or text.startswith(("Table ", "Figure ")):
            break
        end += 1
    # Regroup only the words inside the table region. Rotated margin labels
    # ("Chemical", "Clinical") are tall and would otherwise capture a
    # neighbouring row's superscripts into a line of their own.
    top = max(w.y1 for w in ls[header])
    bottom = min(w.y0 for w in ls[end]) if end < len(ls) else float("inf")
    left = ls[header][0].x0 - 1.0
    region = [w for w in page.words if top < w.yc < bottom and w.x0 >= left]
    return ls[header], pdf_words.lines(region)


def _split_label(label: str, previous: str | None) -> tuple[str, str]:
    words = label.split()
    found: list[tuple[str, int]] = []
    for name in DATASETS:
        n = name.split()
        for i in range(len(words) - len(n) + 1):
            if words[i : i + len(n)] == n:
                found.append((name, i))
    if len(found) > 1:
        raise ParseError(f"label {label!r} names several datasets")
    if found:
        name, i = found[0]
        rest = words[:i] + words[i + len(name.split()) :]
        dataset = name
    else:
        if previous is None:
            raise ParseError(f"first row has no dataset in {label!r}")
        rest, dataset = words, previous
    if not rest:
        raise ParseError(f"label {label!r} has no split")
    return dataset, " ".join(rest)


def parse_bbox(html: str) -> list[dict[str, str]]:
    pages = pdf_words.parse_bbox(html)
    records: list[dict[str, str]] = []
    reference_settings: list[tuple[str, str]] | None = None
    expected_columns = tuple(METHODS)

    for spec in TABLES:
        header, body = _locate(pages, spec)
        try:
            table = layout_table.parse(header, body, CANDIDATE)
        except ParseError as e:
            raise ParseError(f"Table {spec.table} {spec.param}: {e}") from e
        if table.columns != expected_columns:
            raise ParseError(f"{spec.table} {spec.param}: columns {table.columns}")

        settings: list[tuple[str, str]] = []
        previous: str | None = None
        for row in table.rows:
            dataset, split = _split_label(row.label, previous)
            previous = dataset
            settings.append((dataset, split))
            for abbr, cell in zip(table.columns, row.cells):
                if cell.mark is not None and abbr != CANDIDATE:
                    raise ParseError(f"{dataset} {split}: significance mark on {abbr}")
                name, role = METHODS[abbr]
                records.append({
                    "table": spec.table,
                    "metric": spec.metric,
                    "param": spec.param,
                    "higher_is_better": str(spec.higher_is_better).lower(),
                    "modality": DATASETS[dataset],
                    "dataset": dataset,
                    "split": split,
                    "method": abbr,
                    "method_name": name,
                    "role": role,
                    "status": cell.status.value,
                    "mean": "" if cell.mean is None else repr(cell.mean),
                    "sem": "" if cell.sem is None else repr(cell.sem),
                    "mark": cell.mark or "",
                })

        if len(settings) != N_SETTINGS or len(set(settings)) != N_SETTINGS:
            raise ParseError(f"{spec.table} {spec.param}: {len(settings)} rows, "
                             f"{len(set(settings))} distinct; expected {N_SETTINGS}")
        if reference_settings is None:
            reference_settings = settings
        elif settings != reference_settings:
            diff = sorted(set(settings) ^ set(reference_settings))
            raise ParseError(f"{spec.table} {spec.param}: settings differ from A.9: {diff}")

    return records


def to_csv(records: list[dict[str, str]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return buf.getvalue()


def build(store: Store, out_dir: Path) -> Manifest:
    store.fetch(PDF_URL, PDF_SHA256)
    html = pdf_words.extract(store.path(PDF_SHA256))
    bbox_digest = store.put(html.encode("utf-8"))
    data = to_csv(parse_bbox(html)).encode("utf-8")

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_name = "cellgemma_report.csv"
    (out_dir / csv_name).write_bytes(data)
    manifest = Manifest(
        name="cellgemma_report",
        inputs={"pdf": PDF_SHA256, "pdftotext_bbox": bbox_digest},
        tools={"pdftotext": pdf_words.version(), "python": platform.python_version()},
        outputs={csv_name: sha256(data)},
    )
    manifest.write(out_dir / "cellgemma_report.manifest.json")
    return manifest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m assay.sources.cellgemma_report OUT_DIR")
    print(build(Store.from_env(), Path(sys.argv[1])).to_json(), end="")
