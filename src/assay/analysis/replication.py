"""Replication gate: recompute the report's stated aggregates from its tables.

Each claim quotes a number from the report's text. We recompute it from the
per-setting appendix tables. Table values are printed to 3 decimals, so each
is uncertain by ±0.0005; propagating that with interval arithmetic gives a
guaranteed [lo, hi] for the recomputed aggregate. The published number is
itself rounded, so it stands for an interval too. A claim replicates when
the two intervals intersect. No tolerance is chosen by hand.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass

from assay.analysis.published import CONTROL, UPPER, MetricTable, Setting, find
from assay.gates import GateResult

TABLE_HALF_UNIT = 0.0005  # appendix values are printed to 3 decimals


@dataclass(frozen=True)
class Interval:
    point: float
    lo: float
    hi: float


def nr_interval(t: MetricTable, s: Setting, method: str) -> Interval:
    """Normalized Recovery with every input widened by its rounding error.

    NR = (v - cc) / (ub - cc) is monotone in each argument separately, so
    its extremes over the box lie at the box's corners.
    """
    v, cc, ub = (t.cells[(s, m)].mean for m in (method, CONTROL, UPPER))
    h = TABLE_HALF_UNIT
    corners = [
        (vv - cc_) / (ub_ - cc_)
        for vv, cc_, ub_ in itertools.product((v - h, v + h), (cc - h, cc + h), (ub - h, ub + h))
        if ub_ != cc_
    ]
    return Interval((v - cc) / (ub - cc), min(corners), max(corners))


def mean_nr_interval(t: MetricTable, method: str, settings: list[Setting]) -> Interval:
    parts = [nr_interval(t, s, method) for s in settings]
    n = len(parts)
    return Interval(sum(p.point for p in parts) / n, sum(p.lo for p in parts) / n,
                    sum(p.hi for p in parts) / n)


def benchmark_score_interval(t: MetricTable, method: str) -> Interval:
    point = t.benchmark_score(method)
    spread = TABLE_HALF_UNIT * len(t.applicable(method)) / len(t.settings)
    return Interval(point, point - spread, point + spread)


@dataclass(frozen=True)
class Claim:
    id: str
    where: str  # location in the report
    quote: str  # the report's words, abbreviated
    published: float
    decimals: int  # precision the report printed it at
    compute: Callable[[list[MetricTable]], Interval]


@dataclass(frozen=True)
class Outcome:
    claim: Claim
    recomputed: Interval
    replicates: bool

    @property
    def gap(self) -> float:
        return self.recomputed.point - self.claim.published


def evaluate(claim: Claim, tables: list[MetricTable]) -> Outcome:
    got = claim.compute(tables)
    half = 0.5 * 10 ** -claim.decimals
    replicates = got.lo <= claim.published + half and got.hi >= claim.published - half
    return Outcome(claim, got, replicates)


def gate(outcome: Outcome) -> GateResult:
    c, r = outcome.claim, outcome.recomputed
    return GateResult(
        "replication",
        outcome.replicates,
        f"{c.id}: published {c.published:.{c.decimals}f}, recomputed {r.point:.4f} "
        f"[{r.lo:.4f}, {r.hi:.4f}]",
    )


# --- The report's claims --------------------------------------------------

CYTOKINE_SIX = {("Parse PBMC", s) for s in ("Unseen pert./cell", "Unseen donor", "Unseen cell type")} | {
    ("Dong PBMC", s) for s in ("Unseen pert./cell", "Unseen donor", "Unseen cell type")
}


def _cytokine_six(t: MetricTable) -> list[Setting]:
    chosen = [s for s in t.settings if (s.dataset, s.split) in CYTOKINE_SIX]
    if len(chosen) != 6:
        raise ValueError(f"expected 6 cytokine settings, found {len(chosen)}")
    return chosen


def _nr(metric: str, param: str, method: str, on: str | None = None) -> Callable[[list[MetricTable]], Interval]:
    """Mean NR of `method`; over its own settings, or over those of method `on`."""
    def compute(tables: list[MetricTable]) -> Interval:
        t = find(tables, metric, param)
        settings = t.applicable(on or method)
        return mean_nr_interval(t, method, settings)
    return compute


def _nr_cyto(method: str) -> Callable[[list[MetricTable]], Interval]:
    def compute(tables: list[MetricTable]) -> Interval:
        t = find(tables, "pearson_delta")
        return mean_nr_interval(t, method, _cytokine_six(t))
    return compute


def _bench(metric: str, param: str, method: str) -> Callable[[list[MetricTable]], Interval]:
    return lambda tables: benchmark_score_interval(find(tables, metric, param), method)


def _count(kind: str) -> Callable[[list[MetricTable]], Interval]:
    """Wins / ties / losses of CellGemma vs Rhaister on raw Pearson Δ as displayed."""
    def compute(tables: list[MetricTable]) -> Interval:
        t = find(tables, "pearson_delta")
        n = 0
        for s in t.applicable("Rhaist"):
            a, b = t.cells[(s, "CG")].mean, t.cells[(s, "Rhaist")].mean
            n += {"wins": a > b, "ties": a == b, "losses": a < b}[kind]
        return Interval(n, n, n)
    return compute


def _pairwise_wins(tables: list[MetricTable]) -> Interval:
    """CellGemma's NR above each neural/foundation baseline, per shared setting."""
    t = find(tables, "pearson_delta")
    neural = [m for m in t.methods if t.roles[m] == "competitor" and m != "Rhaist"]
    pairs = [(s, m) for m in neural for s in t.applicable(m)]
    wins = sum(t.nr(s, "CG") > t.nr(s, m) for s, m in pairs)
    return Interval(wins, wins, wins)


CLAIMS: tuple[Claim, ...] = (
    Claim("abstract.cg_nr", "Abstract", "recovers 49% of the achievable biological signal",
          0.49, 2, _nr("pearson_delta", "", "CG")),
    Claim("abstract.ms_nr", "Abstract", "compared with 33% for a population-mean baseline",
          0.33, 2, _nr("pearson_delta", "", "MS")),
    Claim("abstract.txpert_nr", "Abstract", "and 31% for the best broad-coverage published model",
          0.31, 2, _nr("pearson_delta", "", "TxPert")),
    Claim("s2.3.cg_nr_full", "§2.3 Data scaling", "to 0.489 (Benchmark Score 0.426)",
          0.489, 3, _nr("pearson_delta", "", "CG")),
    Claim("s2.3.cg_bench", "§2.3 Data scaling", "Benchmark Score 0.426",
          0.426, 3, _bench("pearson_delta", "", "CG")),
    Claim("s2.3.rhaister_nr", "§2.3 Data scaling", "Rhaister (Normalized Recovery 0.429 across its 13 ...)",
          0.429, 3, _nr("pearson_delta", "", "Rhaist")),
    Claim("s2.3.txpert_bench", "§2.3 Data scaling", "TxPert (Benchmark Score 0.250)",
          0.250, 3, _bench("pearson_delta", "", "TxPert")),
    Claim("s2.2.pairwise_wins", "§2.2", "1.00 pairwise win rate across 146 comparisons",
          146, 0, _pairwise_wins),
    Claim("s2.2.rh_wins", "§2.2", "Against Rhaister ... CellGemma wins 10", 10, 0, _count("wins")),
    Claim("s2.2.rh_ties", "§2.2", "ties 1 (Parse PBMC unseen donor)", 1, 0, _count("ties")),
    Claim("s2.2.rh_losses", "§2.2", "and trails on 2 seen-perturbation interpolation splits",
          2, 0, _count("losses")),
    Claim("s2.2.cg_on_rh_set", "§2.2", "leading Rhaister overall on this subset (50.5% vs. 42.9%)",
          0.505, 3, _nr("pearson_delta", "", "CG", on="Rhaist")),
    Claim("s2.2.rh_on_rh_set", "§2.2", "leading Rhaister overall on this subset (50.5% vs. 42.9%)",
          0.429, 3, _nr("pearson_delta", "", "Rhaist")),
    Claim("s2.2.cyto_cg", "§2.2", "CellGemma recovers 48.7% of achievable signal", 0.487, 3, _nr_cyto("CG")),
    Claim("s2.2.cyto_rh", "§2.2", "surpassing Rhaister (44.7%)", 0.447, 3, _nr_cyto("Rhaist")),
    Claim("s2.2.cyto_ms", "§2.2", "mean shift (37.5%)", 0.375, 3, _nr_cyto("MS")),
    Claim("s2.2.cyto_txpert", "§2.2", "none of which exceeds 32.5% (TxPert)", 0.325, 3, _nr_cyto("TxPert")),
    Claim("s2.2.deg20_cg", "§2.2", "CellGemma's 32-setting global averages of 0.466 [k=20]",
          0.466, 3, _nr("deg_r2", "k=20", "CG")),
    Claim("s2.2.deg100_cg", "§2.2", "... and 0.390 [k=100]", 0.390, 3, _nr("deg_r2", "k=100", "CG")),
    Claim("s2.2.deg20_rh", "§2.2", "Rhaister reaches ... 0.516 at k = 20", 0.516, 3, _nr("deg_r2", "k=20", "Rhaist")),
    Claim("s2.2.deg100_rh", "§2.2", "and 0.448 at k = 100", 0.448, 3, _nr("deg_r2", "k=100", "Rhaist")),
    Claim("s2.2.deg20_cg_on_rh", "§2.2", "CellGemma outperforms Rhaister on those matched settings (0.563 vs. 0.516 at k = 20",
          0.563, 3, _nr("deg_r2", "k=20", "CG", on="Rhaist")),
    Claim("s2.2.deg100_cg_on_rh", "§2.2", "and 0.501 vs. 0.448 at k = 100)",
          0.501, 3, _nr("deg_r2", "k=100", "CG", on="Rhaist")),
    Claim("s2.2.deg20_bench", "§2.2", "full 32-setting Benchmark Score (0.818 vs. 0.334 at k = 20",
          0.818, 3, _bench("deg_r2", "k=20", "CG")),
    Claim("s2.2.deg20_bench_rh", "§2.2", "(0.818 vs. 0.334 at k = 20", 0.334, 3, _bench("deg_r2", "k=20", "Rhaist")),
    Claim("s2.2.deg100_bench", "§2.2", "0.865 vs. 0.350 at k = 100)", 0.865, 3, _bench("deg_r2", "k=100", "CG")),
    Claim("s2.2.deg100_bench_rh", "§2.2", "0.865 vs. 0.350 at k = 100)", 0.350, 3, _bench("deg_r2", "k=100", "Rhaist")),
)
