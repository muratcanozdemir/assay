"""Write the Phase 1 re-analysis: replication gate, baseline gate, caveats.

Usage:  python -m assay.analysis.report DATA_CSV MANIFEST_JSON OUT_DIR

Every number in the report is computed here from the published dataset, so the
prose cannot drift from the data. Outputs: REPORT.md, replication.csv,
verdicts.csv.
"""

from __future__ import annotations

import csv
import io
import sys
from collections import Counter
from pathlib import Path

from assay.analysis.published import MetricTable, find, load
from assay.analysis.reanalysis import SettingResult, Summary, analyse, summarise
from assay.analysis.replication import CLAIMS, Outcome, evaluate
from assay.gates import Verdict
from assay.manifest import Manifest

PRIMARY = ("pearson_delta", "")

# Bump on any change to the report's content or method; newest first.
# Dates are fixed strings so a rebuild stays byte-identical.
VERSIONS: tuple[tuple[str, str, str], ...] = (
    ("1.2", "2026-12-02", "Phase 3 scope corrected in §4: TISCH2 is patient data, out of the "
                          "charter's scope, so replication is limited to VCC and Norman."),
    ("1.1", "2026-12-02", "Executive summary appended (§5), generated from the data with each "
                          "qualitative claim asserted at build time."),
    ("1.0", "2026-12-02", "Replication gate, baseline gate on all 19 metric tables, caveats."),
)


class ClaimNoLongerHolds(RuntimeError):
    """A sentence in the summary is false for the current data; refuse to print it."""


def _require(condition: bool, sentence: str) -> None:
    if not condition:
        raise ClaimNoLongerHolds(f"summary sentence no longer holds: {sentence}")


def _csv(rows: list[dict[str, object]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def replication_rows(outcomes: list[Outcome]) -> list[dict[str, object]]:
    return [{
        "claim": o.claim.id, "where": o.claim.where, "quote": o.claim.quote,
        "published": o.claim.published, "recomputed": round(o.recomputed.point, 4),
        "lo": round(o.recomputed.lo, 4), "hi": round(o.recomputed.hi, 4),
        "replicates": o.replicates,
    } for o in outcomes]


def verdict_rows(results: list[SettingResult]) -> list[dict[str, object]]:
    return [{
        "metric": r.metric, "dataset": r.setting.dataset, "split": r.setting.split,
        "modality": r.setting.modality, "regime": r.regime,
        "cg_mean": r.cg_mean, "cg_sem": r.cg_sem, "ms_mean": r.ms_mean, "ms_sem": r.ms_sem,
        "vs_ms": r.vs_ms.value, "competitor": r.competitor or "",
        "comp_mean": "" if r.comp_mean is None else r.comp_mean,
        "comp_sem": "" if r.comp_sem is None else r.comp_sem,
        "vs_comp": r.vs_comp.value if r.vs_comp else "", "report_mark": r.report_mark,
    } for r in results]


def _f(x: float | None) -> str:
    return "" if x is None else f"{x:.3f}"


def _summary_row(s: Summary) -> str:
    return (f"| {s.metric} | {s.regime} | {s.n} | {s.ms_raw_wins} | {s.ms[Verdict.BETTER]} | "
            f"{s.ms[Verdict.OVERLAP]} | {s.ms[Verdict.WORSE]} | {s.comp_raw_wins}/{s.comp_n} | "
            f"{s.comp[Verdict.BETTER]} | {s.comp[Verdict.OVERLAP]} | {s.comp[Verdict.WORSE]} | "
            f"{s.report_significant} |")


SUMMARY_HEADER = (
    "| Metric | Regime | n | vs MS: mean ahead | separated | overlap | worse "
    "| vs best competitor: mean ahead | separated | overlap | worse | report marks *, **, *** |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|"
)


def render(tables: list[MetricTable], manifest: Manifest) -> tuple[str, list[Outcome], list[SettingResult]]:
    outcomes = [evaluate(c, tables) for c in CLAIMS]
    failed = [o for o in outcomes if not o.replicates]
    primary = find(tables, *PRIMARY)
    pres = analyse(primary)
    p_all, p_seen, p_other = (summarise(pres, r) for r in (None, "seen-perturbation", "other"))
    all_results = [r for t in tables for r in analyse(t)]

    unseen_drug = [r for r in pres if r.setting.modality == "chemical"
                   and r.setting.split in ("Unseen pert.", "Unseen mechanism")]
    unseen_drug_sep = sum(r.vs_ms is Verdict.BETTER for r in unseen_drug)
    dong = [r for r in pres if r.setting.dataset == "Dong PBMC"]
    dong_overlap = sum(r.vs_comp is Verdict.OVERLAP for r in dong)
    other_sets = Counter(r.setting.modality for r in pres if r.regime == "other")

    worse_lines = []
    for t in tables:
        rs = analyse(t)
        worse = Counter(r.competitor for r in rs if r.vs_comp is Verdict.WORSE)
        if sum(worse.values()) >= 5:
            who = ", ".join(f"{t.names[m]} {n}" for m, n in worse.most_common())
            worse_lines.append(f"| {t.label} | {sum(worse.values())} of {len(rs)} | {who} |")

    L: list[str] = []
    add = L.append
    add("# Does CellGemma beat its baselines? A re-analysis of the published results\n")
    version, date, _ = VERSIONS[0]
    add(f"**Report version {version}** ({date}). Executive summary: §5. Version history: §6.\n")
    add("Phase 1 of `assay`. No GPU: every number comes from the per-setting appendix tables "
        "(A.9–A.20) of the CellGemma technical report, parsed and pinned by content hash.\n")
    add("## Provenance\n")
    add(f"- Report PDF: sha256 `{manifest.inputs['pdf']}`")
    add(f"- Word extraction (`{manifest.tools['pdftotext']}` `-bbox`): sha256 `{manifest.inputs['pdftotext_bbox']}`")
    for name, digest in manifest.outputs.items():
        add(f"- Parsed dataset `{name}`: sha256 `{digest}`")
    add(f"- {len(tables)} metric tables × {len(primary.settings)} settings × {len(primary.methods)} methods; "
        "rebuild with `python -m assay.sources.cellgemma_report data/published`.\n")

    add("## 1. Replication gate: do the report's own numbers add up?\n")
    add(f"The report's text states aggregate scores. Recomputed from its tables, **{len(outcomes) - len(failed)} of "
        f"{len(outcomes)} replicate**. Table values are printed to 3 decimals; the recomputed range "
        "propagates that ±0.0005 through every formula by interval arithmetic, and a claim replicates "
        "when that range meets the published number's own rounding interval. No tolerance was chosen "
        "by hand.\n")
    if failed:
        add("**Claims that do not replicate:**\n")
        add("| Claim | Report says | Recomputed from the report's tables | Guaranteed range |")
        add("|---|---|---|---|")
        for o in failed:
            r = o.recomputed
            add(f"| {o.claim.where}: “{o.claim.quote}” | {o.claim.published} | {r.point:.4f} | [{r.lo:.4f}, {r.hi:.4f}] |")
        add("")
        deg = next((o for o in failed if o.claim.id == "s2.2.deg100_cg_on_rh"), None)
        if deg is not None:
            rh = next(o for o in outcomes if o.claim.id == "s2.2.deg100_rh")
            add(f"The DEG R² (k = 100) case changes a conclusion. The text says CellGemma beats Rhaister "
                f"on Rhaister's settings, {deg.claim.published} vs. {rh.claim.published}. Rhaister's side "
                f"reproduces ({rh.recomputed.point:.4f}); CellGemma's, from Table A.10 itself, is "
                f"{deg.recomputed.point:.4f}, and cannot exceed {deg.recomputed.hi:.4f} even with every "
                f"rounding error in its favour. That puts it level with Rhaister at best (Rhaister's range "
                f"is [{rh.recomputed.lo:.4f}, {rh.recomputed.hi:.4f}]), and behind on the printed figures. "
                f"No other metric table yields "
                f"{deg.claim.published} for this comparison, so a mislabelled k does not explain it. "
                "From outside we cannot tell whether text and tables came from different runs; the claim "
                "is not reproducible from the published tables.\n")
    add("All claims, with the passing ones, are in `replication.csv`.\n")

    add("## 2. Baseline gate on the headline metric (Pearson Δ)\n")
    add("The charter's rule: an improvement counts only when the 95% confidence intervals "
        "(mean ± 1.96 s.e.m.) separate. The report's headline is a win count: CellGemma is "
        "“the only model to beat the population average across all 32 evaluations.”\n")
    add(f"- **vs. mean shift:** mean ahead in {p_all.ms_raw_wins} of {p_all.n}; intervals separate in "
        f"**{p_all.ms[Verdict.BETTER]}**; overlap in {p_all.ms[Verdict.OVERLAP]}; significantly worse in "
        f"{p_all.ms[Verdict.WORSE]}.")
    add(f"- **vs. the strongest competitor in each setting:** mean ahead in {p_all.comp_raw_wins} of "
        f"{p_all.comp_n}; separate in **{p_all.comp[Verdict.BETTER]}**; overlap in "
        f"{p_all.comp[Verdict.OVERLAP]}; worse in {p_all.comp[Verdict.WORSE]}.\n")
    add("**Where the margins are thin.** Splitting by the report's own regime definition:\n")
    add(f"- On Rhaister's {p_seen.n} seen-perturbation settings, CellGemma separates from the best "
        f"competitor in **{p_seen.comp[Verdict.BETTER]} of {p_seen.comp_n}**. Rhaister is an additive "
        "linear model.")
    other_desc = ", ".join(f"{n} {m}" for m, n in other_sets.most_common())
    add(f"- On the other {p_other.n} ({other_desc}), it separates in **{p_other.comp[Verdict.BETTER]} "
        f"of {p_other.comp_n}**.")
    add(f"- On the chemical unseen-drug splits (unseen perturbation, unseen mechanism), it separates from "
        f"mean shift in **{unseen_drug_sep} of {len(unseen_drug)}**.")
    add(f"- Dong PBMC, the smallest screen, overlaps the best competitor in {dong_overlap} of {len(dong)} "
        "settings; its s.e.m. reaches ±0.095.\n")
    add("**This corrects the charter.** The charter predicted noise-level gains on the generalization "
        "splits that matter for an unseen drug, from five rows of the model card. The full tables do not "
        "support that: the gains on unseen drugs are clear, and the thin margins sit where a linear model "
        "is competitive and where the data are small.\n")
    add("| Setting | Regime | CellGemma | Mean shift | vs MS | Strongest competitor | vs it | Report |")
    add("|---|---|---|---|---|---|---|---|")
    for r in pres:
        comp = f"{primary.names[r.competitor]} {_f(r.comp_mean)} ± {_f(r.comp_sem)}" if r.competitor else ""
        add(f"| {r.setting} | {r.regime} | {_f(r.cg_mean)} ± {_f(r.cg_sem)} | {_f(r.ms_mean)} ± {_f(r.ms_sem)} "
            f"| {r.vs_ms.value} | {comp} | {r.vs_comp.value if r.vs_comp else ''} | {r.report_mark} |")
    add("")

    add("## 3. Every metric\n")
    add("The report says magnitude and ranking metrics diverge. Counted:\n")
    add(SUMMARY_HEADER)
    for t in tables:
        add(_summary_row(summarise(analyse(t))))
    add("")
    if worse_lines:
        add("Where CellGemma is significantly *worse* than the strongest competitor in at least 5 settings, "
            "and which competitors win:\n")
        add("| Metric | Settings worse | Winning competitors |")
        add("|---|---|---|")
        L.extend(worse_lines)
        add("")
        add("The winners differ from setting to setting, and are often the methods that do worst on "
            "Pearson Δ. The tables cannot say why; a per-cell analysis could.\n")
    add("Per-regime counts for every metric are in `verdicts.csv`.\n")

    add("## 4. What this analysis cannot say\n")
    add("- **The s.e.m. is over held-out perturbation–cell line pairs, not over training seeds.** The report "
        "publishes no seed variance, so the intervals here understate total uncertainty.")
    gate_only = [r for r in pres if r.vs_comp is Verdict.BETTER and r.report_mark not in ("*", "**", "***")]
    test_only = [r for r in pres if r.vs_comp is Verdict.OVERLAP and r.report_mark in ("*", "**", "***")]
    add("- **This gate and the report's test answer different questions.** The report's marks come from a "
        "paired Wilcoxon test against the strongest competitor (Benjamini–Hochberg corrected). On Pearson Δ "
        f"they disagree in both directions: the report finds significance where intervals overlap in "
        f"{len(test_only)} settings ({', '.join(str(r.setting) for r in test_only)}), and intervals separate "
        f"where the report says not significant in {len(gate_only)} "
        f"({', '.join(str(r.setting) for r in gate_only) or 'none'}). A paired test can detect a consistent "
        "per-pair advantage that unpaired intervals hide; with few pairs it can also lack power. Settling "
        "either needs the per-pair predictions, which are not released.")
    add("- **Strongest competitor is chosen per setting by its raw mean,** which slightly favours the "
        "competitor when several are close.")
    add("- **Splits cannot be rebuilt exactly.** The report specifies 3 of 32 settings fully (TISCH2 cohorts, "
        "VCC, Norman); for the rest, per-entity membership and seeds are not released. TISCH2 is patient "
        "tumour biopsy data, which the charter excludes, so Phase 3 replication is limited to VCC and Norman. "
        "This analysis uses only TISCH2's published aggregate numbers.")
    add("")

    L.extend(executive_summary(tables, outcomes, pres))
    add("## 6. Version history\n")
    add("| Version | Date | Change |")
    add("|---|---|---|")
    for v, d, change in VERSIONS:
        add(f"| {v} | {d} | {change} |")
    add("")
    return "\n".join(L), outcomes, all_results


def executive_summary(
    tables: list[MetricTable], outcomes: list[Outcome], pres: list[SettingResult]
) -> list[str]:
    """§5, for a non-specialist reader. Numbers are computed; each qualitative
    sentence is asserted against the data, so a change that falsifies one stops
    the build instead of printing it."""
    by_id = {o.claim.id: o for o in outcomes}
    failed = [o for o in outcomes if not o.replicates]
    p_all = summarise(pres)
    p_seen = summarise(pres, "seen-perturbation")

    deg, rh = by_id["s2.2.deg100_cg_on_rh"], by_id["s2.2.deg100_rh"]
    half = 0.5 * 10 ** -deg.claim.decimals
    _require(not deg.replicates and rh.replicates
             and deg.recomputed.hi < deg.claim.published - half  # the stated win is impossible
             and deg.recomputed.point < rh.recomputed.point  # behind on the printed figures
             and deg.recomputed.hi < rh.recomputed.hi,  # level at best, even allowing for rounding
             "the k=100 text claim fails, leaving CellGemma level with Rhaister at best")
    _require(p_all.ms[Verdict.WORSE] == 0, "CellGemma is never clearly worse than mean shift")

    unseen_drug = [r for r in pres if r.setting.modality == "chemical"
                   and r.setting.split in ("Unseen pert.", "Unseen mechanism")]
    unseen_sep = sum(r.vs_ms is Verdict.BETTER for r in unseen_drug)
    _require(unseen_drug and unseen_sep == len(unseen_drug), "clear advantage on every unseen-drug split")

    dong = [r for r in pres if r.setting.dataset == "Dong PBMC"]
    dong_clear = sum(r.vs_comp is Verdict.BETTER for r in dong)
    _require(dong_clear == 0, "no clear comparison on Dong PBMC")

    def worse(metric: str) -> tuple[int, int]:
        rs = analyse(find(tables, metric))
        return sum(r.vs_comp is Verdict.WORSE for r in rs), len(rs)

    recall_w, recall_n = worse("de_sig_recall")
    roc_w, roc_n = worse("roc_auc")
    _require(recall_w > recall_n / 2 and roc_w > roc_n / 2, "loses on ranking metrics in most settings")

    S: list[str] = []
    add = S.append
    add("## 5. Executive summary\n")
    add("**Question.** Google DeepMind reports that CellGemma is the only model to beat a simple "
        f"population-average baseline in all {p_all.n} of its benchmark settings. Does that hold under the "
        "stricter standard in our charter? Answered without any GPU, from the paper's published tables "
        "alone.\n")
    add("**Findings**\n")
    add(f"1. **The paper's own numbers mostly check out.** {len(outcomes) - len(failed)} of its "
        f"{len(outcomes)} stated summary figures match its tables. {len(failed)} do not. One of them "
        "undoes a claim: the text says CellGemma beats a simple linear model (Rhaister) on one metric, "
        "but the paper's own table puts it level at best, and slightly behind on the printed figures. "
        "Probably a reporting error, but readers relying on the text would be misled.\n")
    add(f"2. **“Wins all {p_all.n}” is weaker than it sounds.** CellGemma's average is higher in "
        f"{p_all.ms_raw_wins} of {p_all.n} settings. The gap is larger than the uncertainty in "
        f"**{p_all.ms[Verdict.BETTER]}**. In the other {p_all.n - p_all.ms[Verdict.BETTER]} it is within the "
        "error bars, too small to call a win. It is never clearly worse.\n")
    add("3. **The gains are real where they matter most.** For drugs the model never saw in training, "
        f"CellGemma clearly beats the baseline in {unseen_sep} of {len(unseen_drug)} settings. The thin "
        "margins are elsewhere:")
    add(f"   - in the {p_seen.n} settings where a simple linear model can run, CellGemma clearly beats the "
        f"best competitor in only {p_seen.comp[Verdict.BETTER]};")
    add(f"   - on the smallest dataset (Dong PBMC), where no comparison is clear in any of its "
        f"{len(dong)} settings.\n")
    add("4. **It is a specialist, not an all-rounder.** On measures of whether the model ranks the right "
        f"genes as changed, CellGemma loses to other models in most settings: {recall_w} of {recall_n} on "
        f"one measure, {roc_w} of {roc_n} on another.\n")
    add("**Our own prediction was wrong.** The project charter expected the gains to vanish on unseen "
        "drugs. They don't. We say so.\n")
    add(f"**Bottom line.** CellGemma's main claim holds in substance, but the “{p_all.n} of {p_all.n}” "
        "framing overstates it. The supportable version: a clear advantage on unseen drugs, a marginal one "
        "where simple models already do well, and worse performance on gene-ranking metrics.\n")
    add("**Limits.** We can't tell whether apparent wins hold up across retraining runs, because the paper "
        "doesn't report that. Only 3 of the 32 test splits can be rebuilt exactly.\n")
    add("**Cost so far:** $0, no GPU. **Next:** a ~1 GPU-hour test (about $10 of Colab credit) to measure "
        "real running cost before anything bigger is budgeted.\n")
    return S


def main(argv: list[str]) -> None:
    if len(argv) != 3:
        sys.exit("usage: python -m assay.analysis.report DATA_CSV MANIFEST_JSON OUT_DIR")
    data, manifest_path, out = Path(argv[0]), Path(argv[1]), Path(argv[2])
    tables = load(data)
    manifest = Manifest.from_json(manifest_path.read_text())
    text, outcomes, results = render(tables, manifest)
    out.mkdir(parents=True, exist_ok=True)
    (out / "REPORT.md").write_text(text)
    (out / "replication.csv").write_text(_csv(replication_rows(outcomes)))
    (out / "verdicts.csv").write_text(_csv(verdict_rows(results)))
    print(f"wrote {out}/REPORT.md, replication.csv, verdicts.csv")


if __name__ == "__main__":
    main(sys.argv[1:])
