# Charter amendments

Scope changes to [`charter.md`](charter.md), named as the charter requires.

## 2026-12-02

**Substrate: CellGemma only.** The DNA track (BEND, GUE) and the mRNA track (CodonBERT, UTR-LM)
are out. Split check: of 32 settings, 3 are fully specified (TISCH2
cohort partition in report Table A.1; the public VCC and Norman splits). The others are described by
rule only; per-entity membership and seeds are not released. DNA stays available as a fallback,
since BEND and GUE release their splits.

**Compute: Google Colab.** Colab is driven through the official `google-colab-cli`. CellGemma (8B,
bf16) needs at least an L4 (24 GB); a T4 cannot hold it without quantization, which would perturb
replicated numbers. Estimated cost of one setting: 2–7 L4-hours (9.3 × 10¹² FLOPs per cell, report Table A.3),
so all 32 settings would take 70–230 L4-hours. Full re-evaluation is out of budget.

**Phases reordered.**

| Phase | Work | GPU |
|---|---|---|
| 1 | Parse the report's per-setting tables; replication gate on its stated aggregates; baseline gate on every setting | 0 (done) |
| 2 | Cost probe: one setting, ~100 cells, measured throughput | ~1 h |
| 3 | Replication on the fully specified cell-line splits (VCC, Norman), scoped by Phase 2's measurement | budgeted |
| 4 | Train an ExpressionDecoder on a held-out dataset; backbone frozen | small |

No money is spent before Phase 2 measures real throughput.

**Gate 2 narrowed.** Replication means (a) the report's stated aggregates recomputed from its tables,
and (b) the exactly specified cell-line splits, VCC and Norman. Full 32-setting replication is out.

**TISCH2 excluded from Phase 3.** TISCH2 is fully specified, but it is patient tumour biopsy data,
which the charter places out of scope. Its published numbers stay in the Phase 1 re-analysis, which
uses only reported aggregates and no patient-level data.

**Tests use pytest**, not stdlib unittest.
