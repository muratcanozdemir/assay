"""Baseline gate applied to the published per-setting results.

For each metric and setting, CellGemma is compared with (a) the mean-shift
reference and (b) the strongest competitor in that setting, using the
charter's rule: an improvement counts only when the 95% confidence intervals
(mean ± 1.96 s.e.m.) separate.

The report's s.e.m. is over held-out perturbation–cell line pairs, and its own
significance marks come from a paired Wilcoxon test, which can detect a
consistent paired advantage that unpaired intervals cannot. So "overlap" here
means the claim does not survive the charter's conservative rule, not that the
report's paired test is wrong.

Regimes are taken from the data, not judged: the report calls the 13 settings
Rhaister can run "seen-perturbation interpolation splits". The other 19 are a
mix (unseen perturbations and mechanisms, genetic screens, clinical cohorts),
so they are labelled "other" rather than given a name they do not all earn.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from assay.analysis.published import CANDIDATE, MEAN_SHIFT, MetricTable, Setting
from assay.gates import Verdict, compare

INTERPOLATION_MARKER = "Rhaist"  # runs only where the perturbation was seen
SIGNIFICANT = {"*", "**", "***"}


@dataclass(frozen=True)
class SettingResult:
    metric: str
    setting: Setting
    regime: str  # "seen-perturbation" | "other"
    cg_mean: float
    cg_sem: float
    ms_mean: float
    ms_sem: float
    vs_ms: Verdict
    ms_raw_win: bool  # CellGemma's mean is better, ignoring uncertainty
    competitor: str | None
    comp_mean: float | None
    comp_sem: float | None
    vs_comp: Verdict | None
    comp_raw_win: bool | None
    report_mark: str


def _better(a: float, b: float, higher: bool) -> bool:
    return a > b if higher else a < b


def analyse(t: MetricTable) -> list[SettingResult]:
    seen = set(t.applicable(INTERPOLATION_MARKER))
    out: list[SettingResult] = []
    for s in t.settings:
        cg, ms = t.cells[(s, CANDIDATE)], t.cells[(s, MEAN_SHIFT)]
        comp = t.strongest_competitor(s)
        ce = t.cells[(s, comp)] if comp else None
        out.append(SettingResult(
            metric=t.label,
            setting=s,
            regime="seen-perturbation" if s in seen else "other",
            cg_mean=cg.mean, cg_sem=cg.sem, ms_mean=ms.mean, ms_sem=ms.sem,
            vs_ms=compare(cg, ms, t.higher_is_better),
            ms_raw_win=_better(cg.mean, ms.mean, t.higher_is_better),
            competitor=comp,
            comp_mean=ce.mean if ce else None,
            comp_sem=ce.sem if ce else None,
            vs_comp=compare(cg, ce, t.higher_is_better) if ce else None,
            comp_raw_win=_better(cg.mean, ce.mean, t.higher_is_better) if ce else None,
            report_mark=t.marks.get(s, ""),
        ))
    return out


@dataclass(frozen=True)
class Summary:
    metric: str
    regime: str
    n: int
    ms_raw_wins: int
    ms: Counter[Verdict]
    comp_n: int
    comp_raw_wins: int
    comp: Counter[Verdict]
    report_significant: int  # settings the report marks */**/*** vs strongest competitor


def summarise(results: list[SettingResult], regime: str | None = None) -> Summary:
    rs = [r for r in results if regime is None or r.regime == regime]
    with_comp = [r for r in rs if r.vs_comp is not None]
    return Summary(
        metric=rs[0].metric if rs else "",
        regime=regime or "all",
        n=len(rs),
        ms_raw_wins=sum(r.ms_raw_win for r in rs),
        ms=Counter(r.vs_ms for r in rs),
        comp_n=len(with_comp),
        comp_raw_wins=sum(bool(r.comp_raw_win) for r in with_comp),
        comp=Counter(r.vs_comp for r in with_comp if r.vs_comp is not None),
        report_significant=sum(r.report_mark in SIGNIFICANT for r in rs),
    )
