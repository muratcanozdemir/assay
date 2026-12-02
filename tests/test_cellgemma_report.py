"""Tests for the CellGemma report source.

The end-to-end test needs the pinned PDF in ASSAY_CACHE_DIR and poppler's
pdftotext; it is skipped when either is missing.
"""

import csv
import io
import os
import shutil
from pathlib import Path

import pytest

from assay.cache import Store
from assay.layout_table import ParseError
from assay.manifest import Manifest
from assay.sources import cellgemma_report as cr

REPO = Path(__file__).resolve().parents[1]
COMMITTED = REPO / "data" / "published"


@pytest.mark.parametrize(
    ("label", "previous", "expected"),
    [
        ("Tahoe-100M Unseen pert./cell", None, ("Tahoe-100M", "Unseen pert./cell")),
        ("Dong PBMC Unseen donor", None, ("Dong PBMC", "Unseen donor")),
        ("Within study TISCH2", None, ("TISCH2", "Within study")),
        ("Unseen pert.", "SciPlex", ("SciPlex", "Unseen pert.")),
        ("Nadig/Repl. HepG2", None, ("Nadig/Repl.", "HepG2")),
    ],
)
def test_split_label(label, previous, expected):
    assert cr._split_label(label, previous) == expected


def test_split_label_fails_closed():
    with pytest.raises(ParseError):
        cr._split_label("Unseen pert.", None)  # no dataset to carry forward
    with pytest.raises(ParseError):
        cr._split_label("VCC", None)  # dataset but no split


def _cache() -> Store | None:
    root = os.environ.get("ASSAY_CACHE_DIR")
    if not root or shutil.which("pdftotext") is None:
        return None
    store = Store(Path(root))
    return store if cr.PDF_SHA256 in store else None


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    store = _cache()
    if store is None:
        pytest.skip("pinned PDF not in ASSAY_CACHE_DIR, or pdftotext missing")
    out = tmp_path_factory.mktemp("published")
    manifest = cr.build(store, out)
    return manifest, list(csv.DictReader(io.StringIO((out / "cellgemma_report.csv").read_text())))


def test_build_reproduces_committed_dataset(built):
    manifest, _ = built
    committed = Manifest.from_json((COMMITTED / "cellgemma_report.manifest.json").read_text())
    assert manifest.inputs["pdf"] == committed.inputs["pdf"]
    if manifest.tools["pdftotext"] != committed.tools["pdftotext"]:
        pytest.skip("different poppler version; extraction may legitimately differ")
    assert manifest.outputs == committed.outputs


def test_dataset_shape(built):
    _, rows = built
    assert len(rows) == len(cr.TABLES) * cr.N_SETTINGS * len(cr.METHODS)
    assert len({(r["dataset"], r["split"]) for r in rows}) == cr.N_SETTINGS


# Values read by eye from the PDF. The SciPlex row is one that
# `pdftotext -layout` squeezed into the wrong columns.
@pytest.mark.parametrize(
    ("dataset", "split", "method", "mean", "sem", "mark"),
    [
        ("Tahoe-100M", "Unseen pert./cell", "CG", 0.759, 0.012, "***"),
        ("Tahoe-100M", "Unseen pert.", "MS", 0.265, 0.013, ""),
        ("L1000", "Unseen pert./cell", "CG", 0.375, 0.008, "ns"),
        ("L1000", "Unseen pert./cell", "CC", -0.062, 0.006, ""),
        ("SciPlex", "Unseen mechanism", "C2S", -0.017, 0.013, ""),
        ("SciPlex", "Unseen mechanism", "MS", 0.091, 0.019, ""),
        ("SciPlex", "Unseen mechanism", "UB", 0.825, 0.014, ""),
        ("TISCH2", "Within study", "C2S", 0.240, 0.007, ""),
        ("TISCH2", "Cross study", "CG", 0.283, 0.019, "ns"),
    ],
)
def test_pearson_delta_values(built, dataset, split, method, mean, sem, mark):
    _, rows = built
    (r,) = [r for r in rows if r["metric"] == "pearson_delta" and r["dataset"] == dataset
            and r["split"] == split and r["method"] == method]
    assert (float(r["mean"]), float(r["sem"]), r["mark"]) == (mean, sem, mark)


def test_empty_cells_keep_their_reason(built):
    _, rows = built
    status = {r["method"]: r["status"] for r in rows
              if r["metric"] == "pearson_delta" and r["split"] == "Within study"}
    assert status["TxPert"] == "not_applicable"
    assert status["MLP"] == "not_supported"


def test_replication_gate_outcome_is_stable(built, tmp_path):
    """The three claims that fail are a finding; a parser change must not move them silently."""
    from assay.analysis.published import load
    from assay.analysis.replication import CLAIMS, evaluate

    _, rows = built
    path = tmp_path / "data.csv"
    path.write_text(cr.to_csv(rows))
    failed = {c.id for c in CLAIMS if not evaluate(c, load(path)).replicates}
    assert failed == {"s2.2.cg_on_rh_set", "s2.2.cyto_ms", "s2.2.deg100_cg_on_rh"}


def test_committed_report_matches_generator(built, tmp_path):
    """REPORT.md is generated; a hand edit or a stale copy fails here."""
    from assay.analysis.published import load
    from assay.analysis.report import render

    manifest, rows = built
    path = tmp_path / "data.csv"
    path.write_text(cr.to_csv(rows))
    text, _, _ = render(load(path), manifest)
    assert (REPO / "results" / "REPORT.md").read_text() == text
