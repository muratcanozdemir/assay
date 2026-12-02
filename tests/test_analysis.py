"""Analysis layer, on a small synthetic dataset with hand-computed answers."""

import csv

import pytest

from assay.analysis.published import find, load
from assay.analysis.reanalysis import analyse, summarise
from assay.analysis.replication import Claim, Interval, evaluate, mean_nr_interval, nr_interval
from assay.gates import Verdict
from assay.sources.cellgemma_report import FIELDS

ROLES = {"CG": "candidate", "Rhaist": "competitor", "TxPert": "competitor",
         "MS": "reference", "UB": "reference", "CC": "reference"}

# metric "m" (higher is better), two settings:
#   S1: Rhaister runs (seen-perturbation); S2: it does not.
CELLS = {
    ("S1", "CG"): (0.60, 0.01, "***"), ("S1", "Rhaist"): (0.58, 0.01, ""), ("S1", "TxPert"): (0.40, 0.01, ""),
    ("S1", "MS"): (0.50, 0.01, ""), ("S1", "UB"): (1.00, 0.0, ""), ("S1", "CC"): (0.00, 0.0, ""),
    ("S2", "CG"): (0.30, 0.01, "ns"), ("S2", "Rhaist"): None, ("S2", "TxPert"): (0.10, 0.01, ""),
    ("S2", "MS"): (0.31, 0.01, ""), ("S2", "UB"): (0.90, 0.0, ""), ("S2", "CC"): (0.10, 0.0, ""),
}


@pytest.fixture
def tables(tmp_path):
    path = tmp_path / "data.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for (split, method), cell in CELLS.items():
            w.writerow({
                "table": "X", "metric": "m", "param": "", "higher_is_better": "true",
                "modality": "chemical", "dataset": "D", "split": split, "method": method,
                "method_name": method, "role": ROLES[method],
                "status": "value" if cell else "not_applicable",
                "mean": "" if not cell else repr(cell[0]), "sem": "" if not cell else repr(cell[1]),
                "mark": "" if not cell else cell[2],
            })
    return load(path)


def test_normalized_recovery(tables):
    t = find(tables, "m")
    s1, s2 = t.settings
    assert t.nr(s1, "CG") == pytest.approx(0.60)
    assert t.nr(s2, "CG") == pytest.approx((0.30 - 0.10) / (0.90 - 0.10))
    assert t.mean_nr("CG") == pytest.approx((0.60 + 0.25) / 2)
    assert t.mean_nr("Rhaist") == pytest.approx(0.58)  # only where it ran


def test_benchmark_score_counts_unsupported_as_zero(tables):
    t = find(tables, "m")
    assert t.benchmark_score("Rhaist") == pytest.approx(0.58 / 2)


def test_strongest_competitor_respects_direction(tables):
    t = find(tables, "m")
    s1, s2 = t.settings
    assert t.strongest_competitor(s1) == "Rhaist"
    assert t.strongest_competitor(s2) == "TxPert"


def test_nr_interval_brackets_point_and_widens_with_rounding(tables):
    t = find(tables, "m")
    s1 = t.settings[0]
    iv = nr_interval(t, s1, "CG")
    assert iv.lo < iv.point < iv.hi
    # (0.6005 - (-0.0005)) / (0.9995 - (-0.0005)) is the corner maximum
    assert iv.hi == pytest.approx(0.601 / 1.0)
    whole = mean_nr_interval(t, "CG", list(t.settings))
    assert whole.lo <= t.mean_nr("CG") <= whole.hi


@pytest.mark.parametrize(("published", "decimals", "ok"), [
    (0.425, 3, True),   # inside the recomputed range
    (0.43, 2, True),    # 0.425..0.435 meets it
    (0.44, 3, False),   # 0.4395..0.4405 misses it
])
def test_claim_replicates_only_when_intervals_meet(tables, published, decimals, ok):
    claim = Claim("c", "here", "q", published, decimals, lambda ts: Interval(0.425, 0.423, 0.427))
    assert evaluate(claim, tables).replicates is ok


def test_baseline_verdicts_and_regimes(tables):
    t = find(tables, "m")
    r1, r2 = analyse(t)
    assert r1.regime == "seen-perturbation" and r2.regime == "other"
    # S1: 0.60 vs MS 0.50 separates; vs Rhaister 0.58 overlaps (gap 0.02 < 2*1.96*0.01).
    assert r1.vs_ms is Verdict.BETTER and r1.competitor == "Rhaist" and r1.vs_comp is Verdict.OVERLAP
    # S2: 0.30 vs MS 0.31: behind on the mean, intervals overlap.
    assert r2.vs_ms is Verdict.OVERLAP and not r2.ms_raw_win
    s = summarise([r1, r2])
    assert (s.ms_raw_wins, s.ms[Verdict.BETTER], s.report_significant) == (1, 1, 1)


def test_summary_guard_refuses_false_sentences():
    from assay.analysis.report import ClaimNoLongerHolds, _require

    _require(True, "fine")
    with pytest.raises(ClaimNoLongerHolds, match="no longer holds"):
        _require(False, "CellGemma is never clearly worse")
