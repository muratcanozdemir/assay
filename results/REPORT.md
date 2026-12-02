# Does CellGemma beat its baselines? A re-analysis of the published results

**Report version 1.2** (2026-12-02). Executive summary: §5. Version history: §6.

Phase 1 of `assay`. No GPU: every number comes from the per-setting appendix tables (A.9–A.20) of the CellGemma technical report, parsed and pinned by content hash.

## Provenance

- Report PDF: sha256 `2bc6a2c2274f14bbab0afdad8dfdecb010e6844645d7f0885d92acf4bac69df8`
- Word extraction (`pdftotext version 24.02.0` `-bbox`): sha256 `da6b5673b6239a782a5f8acc78512f56df19be214e549547e783a23accd8eb50`
- Parsed dataset `cellgemma_report.csv`: sha256 `07756248beb854dc2138e41001bb9883d8d895bf138ebc7c1ffe37433fd870f5`
- 19 metric tables × 32 settings × 12 methods; rebuild with `python -m assay.sources.cellgemma_report data/published`.

## 1. Replication gate: do the report's own numbers add up?

The report's text states aggregate scores. Recomputed from its tables, **24 of 27 replicate**. Table values are printed to 3 decimals; the recomputed range propagates that ±0.0005 through every formula by interval arithmetic, and a claim replicates when that range meets the published number's own rounding interval. No tolerance was chosen by hand.

**Claims that do not replicate:**

| Claim | Report says | Recomputed from the report's tables | Guaranteed range |
|---|---|---|---|
| §2.2: “leading Rhaister overall on this subset (50.5% vs. 42.9%)” | 0.505 | 0.5113 | [0.5101, 0.5126] |
| §2.2: “mean shift (37.5%)” | 0.375 | 0.3810 | [0.3798, 0.3822] |
| §2.2: “and 0.501 vs. 0.448 at k = 100)” | 0.501 | 0.4381 | [0.4308, 0.4455] |

The DEG R² (k = 100) case changes a conclusion. The text says CellGemma beats Rhaister on Rhaister's settings, 0.501 vs. 0.448. Rhaister's side reproduces (0.4485); CellGemma's, from Table A.10 itself, is 0.4381, and cannot exceed 0.4455 even with every rounding error in its favour. That puts it level with Rhaister at best (Rhaister's range is [0.4412, 0.4558]), and behind on the printed figures. No other metric table yields 0.501 for this comparison, so a mislabelled k does not explain it. From outside we cannot tell whether text and tables came from different runs; the claim is not reproducible from the published tables.

All claims, with the passing ones, are in `replication.csv`.

## 2. Baseline gate on the headline metric (Pearson Δ)

The charter's rule: an improvement counts only when the 95% confidence intervals (mean ± 1.96 s.e.m.) separate. The report's headline is a win count: CellGemma is “the only model to beat the population average across all 32 evaluations.”

- **vs. mean shift:** mean ahead in 32 of 32; intervals separate in **23**; overlap in 9; significantly worse in 0.
- **vs. the strongest competitor in each setting:** mean ahead in 29 of 32; separate in **20**; overlap in 12; worse in 0.

**Where the margins are thin.** Splitting by the report's own regime definition:

- On Rhaister's 13 seen-perturbation settings, CellGemma separates from the best competitor in **4 of 13**. Rhaister is an additive linear model.
- On the other 19 (8 genetic, 7 chemical, 2 cytokine, 2 clinical), it separates in **16 of 19**.
- On the chemical unseen-drug splits (unseen perturbation, unseen mechanism), it separates from mean shift in **7 of 7**.
- Dong PBMC, the smallest screen, overlaps the best competitor in 4 of 4 settings; its s.e.m. reaches ±0.095.

**This corrects the charter.** The charter predicted noise-level gains on the generalization splits that matter for an unseen drug, from five rows of the model card. The full tables do not support that: the gains on unseen drugs are clear, and the thin margins sit where a linear model is competitive and where the data are small.

| Setting | Regime | CellGemma | Mean shift | vs MS | Strongest competitor | vs it | Report |
|---|---|---|---|---|---|---|---|
| Tahoe-100M / Unseen pert./cell | seen-perturbation | 0.759 ± 0.012 | 0.564 ± 0.010 | better | Rhaister 0.654 ± 0.018 | better | *** |
| Tahoe-100M / Unseen pert. | other | 0.561 ± 0.018 | 0.265 ± 0.013 | better | TxPert 0.398 ± 0.023 | better | *** |
| Tahoe-100M / Unseen mechanism | other | 0.556 ± 0.014 | 0.293 ± 0.011 | better | TxPert 0.454 ± 0.016 | better | *** |
| Tahoe-100M / Unseen cell line | seen-perturbation | 0.734 ± 0.011 | 0.594 ± 0.012 | better | Rhaister 0.699 ± 0.013 | overlap | *** |
| EmeraldBay / Unseen pert./cell | seen-perturbation | 0.483 ± 0.017 | 0.300 ± 0.019 | better | Rhaister 0.312 ± 0.021 | better | *** |
| EmeraldBay / Unseen pert. | other | 0.246 ± 0.011 | 0.046 ± 0.010 | better | TxPert 0.160 ± 0.012 | better | *** |
| EmeraldBay / Unseen mechanism | other | 0.336 ± 0.016 | 0.084 ± 0.013 | better | TxPert 0.282 ± 0.018 | overlap | ** |
| EmeraldBay / Unseen cell line | seen-perturbation | 0.433 ± 0.015 | 0.252 ± 0.016 | better | Rhaister 0.253 ± 0.021 | better | *** |
| SciPlex / Unseen pert./cell | seen-perturbation | 0.229 ± 0.020 | 0.082 ± 0.011 | better | STATE-SE 600M 0.069 ± 0.009 | better | *** |
| SciPlex / Unseen pert. | other | 0.276 ± 0.018 | 0.088 ± 0.009 | better | TxPert 0.072 ± 0.007 | better | *** |
| SciPlex / Unseen mechanism | other | 0.236 ± 0.037 | 0.091 ± 0.019 | better | TxPert 0.074 ± 0.014 | better | *** |
| L1000 / Unseen pert./cell | seen-perturbation | 0.375 ± 0.008 | 0.267 ± 0.006 | better | Rhaister 0.392 ± 0.009 | overlap | ns |
| L1000 / Unseen pert. | other | 0.337 ± 0.010 | 0.146 ± 0.007 | better | TxPert 0.167 ± 0.007 | better | *** |
| L1000 / Unseen cell line | seen-perturbation | 0.146 ± 0.012 | 0.128 ± 0.008 | overlap | Rhaister 0.135 ± 0.012 | overlap | *** |
| Nadig/Repl. / HepG2 | other | 0.569 ± 0.013 | 0.481 ± 0.010 | better | GEARS 0.388 ± 0.010 | better | *** |
| Nadig/Repl. / Jurkat | other | 0.448 ± 0.018 | 0.348 ± 0.010 | better | TxPert 0.260 ± 0.011 | better | *** |
| Nadig/Repl. / K562 | other | 0.453 ± 0.016 | 0.337 ± 0.009 | better | GEARS 0.253 ± 0.012 | better | *** |
| Nadig/Repl. / RPE1 | other | 0.605 ± 0.016 | 0.557 ± 0.011 | overlap | GEARS 0.420 ± 0.012 | better | *** |
| VCC / Unseen gene KD | other | 0.156 ± 0.016 | 0.108 ± 0.008 | better | GEARS 0.052 ± 0.006 | better | *** |
| Norman / Both genes seen | other | 0.740 ± 0.022 | 0.529 ± 0.036 | better | TxPert 0.467 ± 0.043 | better | *** |
| Norman / One gene seen | other | 0.493 ± 0.020 | 0.454 ± 0.015 | overlap | GEARS 0.381 ± 0.019 | better | *** |
| Norman / Both genes unseen | other | 0.550 ± 0.025 | 0.492 ± 0.030 | overlap | GEARS 0.471 ± 0.031 | overlap | ** |
| Parse PBMC / Unseen pert./cell | seen-perturbation | 0.295 ± 0.013 | 0.201 ± 0.009 | better | Rhaister 0.334 ± 0.019 | overlap | ns |
| Parse PBMC / Unseen pert. | other | 0.156 ± 0.012 | 0.060 ± 0.005 | better | TxPert 0.081 ± 0.008 | better | *** |
| Parse PBMC / Unseen donor | seen-perturbation | 0.200 ± 0.017 | 0.159 ± 0.010 | overlap | Rhaister 0.200 ± 0.016 | overlap | ns |
| Parse PBMC / Unseen cell type | seen-perturbation | 0.293 ± 0.015 | 0.210 ± 0.010 | better | Rhaister 0.248 ± 0.015 | overlap | *** |
| Dong PBMC / Unseen pert./cell | seen-perturbation | 0.558 ± 0.095 | 0.391 ± 0.080 | overlap | TxPert 0.462 ± 0.081 | overlap | * |
| Dong PBMC / Unseen pert. | other | 0.474 ± 0.063 | 0.345 ± 0.040 | overlap | TxPert 0.353 ± 0.027 | overlap | ns |
| Dong PBMC / Unseen donor | seen-perturbation | 0.582 ± 0.048 | 0.469 ± 0.039 | overlap | Rhaister 0.536 ± 0.052 | overlap | * |
| Dong PBMC / Unseen cell type | seen-perturbation | 0.529 ± 0.058 | 0.502 ± 0.043 | overlap | Rhaister 0.522 ± 0.061 | overlap | ns |
| TISCH2 / Within study | other | 0.530 ± 0.011 | 0.225 ± 0.007 | better | C2S-Scale 27B 0.240 ± 0.007 | better | *** |
| TISCH2 / Cross study | other | 0.283 ± 0.019 | 0.048 ± 0.006 | better | C2S-Scale 27B 0.201 ± 0.007 | better | ns |

## 3. Every metric

The report says magnitude and ranking metrics diverge. Counted:

| Metric | Regime | n | vs MS: mean ahead | separated | overlap | worse | vs best competitor: mean ahead | separated | overlap | worse | report marks *, **, *** |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pearson_delta | all | 32 | 32 | 23 | 9 | 0 | 29/32 | 20 | 12 | 0 | 26 |
| deg_r2 k=10 | all | 32 | 24 | 4 | 26 | 2 | 24/32 | 8 | 23 | 1 | 16 |
| deg_r2 k=20 | all | 32 | 23 | 4 | 27 | 1 | 25/32 | 6 | 25 | 1 | 16 |
| deg_r2 k=50 | all | 32 | 23 | 6 | 24 | 2 | 24/32 | 8 | 22 | 2 | 17 |
| deg_r2 k=100 | all | 32 | 23 | 4 | 26 | 2 | 27/32 | 9 | 21 | 2 | 18 |
| deg_overlap n=50 | all | 32 | 21 | 11 | 17 | 4 | 19/32 | 16 | 12 | 4 | 16 |
| deg_overlap n=100 | all | 32 | 21 | 7 | 18 | 7 | 18/32 | 9 | 19 | 4 | 15 |
| deg_overlap n=200 | all | 32 | 21 | 5 | 24 | 3 | 18/32 | 7 | 21 | 4 | 10 |
| deg_overlap n=500 | all | 32 | 19 | 2 | 27 | 3 | 15/32 | 3 | 22 | 7 | 6 |
| deg_overlap n=N | all | 32 | 17 | 1 | 30 | 1 | 1/32 | 0 | 11 | 21 | 0 |
| pr_auc | all | 32 | 20 | 0 | 32 | 0 | 2/32 | 0 | 15 | 17 | 1 |
| roc_auc | all | 32 | 23 | 10 | 17 | 5 | 3/32 | 1 | 6 | 25 | 1 |
| de_direction_match | all | 32 | 31 | 21 | 11 | 0 | 29/32 | 16 | 16 | 0 | 23 |
| de_sig_recall | all | 32 | 30 | 22 | 9 | 1 | 2/32 | 2 | 4 | 26 | 2 |
| de_spearman_lfc | all | 32 | 31 | 21 | 11 | 0 | 22/32 | 11 | 20 | 1 | 13 |
| deg_mmd k=20 | all | 32 | 24 | 3 | 29 | 0 | 25/32 | 14 | 17 | 1 | 20 |
| deg_mmd k=100 | all | 32 | 26 | 3 | 29 | 0 | 25/32 | 14 | 17 | 1 | 21 |
| deg_w1 k=20 | all | 32 | 27 | 4 | 25 | 3 | 27/32 | 5 | 24 | 3 | 18 |
| deg_w1 k=100 | all | 32 | 20 | 5 | 25 | 2 | 9/32 | 5 | 21 | 6 | 7 |

Where CellGemma is significantly *worse* than the strongest competitor in at least 5 settings, and which competitors win:

| Metric | Settings worse | Winning competitors |
|---|---|---|
| deg_overlap n=500 | 7 of 32 | scGPT 5, MLP 2 |
| deg_overlap n=N | 21 of 32 | scGPT 12, C2S-Scale 27B 6, TxPert 2, Tx1-3B 1 |
| pr_auc | 17 of 32 | C2S-Scale 27B 9, scGPT 6, STATE-SE 600M 1, Tx1-3B 1 |
| roc_auc | 25 of 32 | scGPT 9, C2S-Scale 27B 8, MLP 4, Tx1-3B 3, STATE-SE 600M 1 |
| de_sig_recall | 26 of 32 | TxPert 12, scGPT 10, GEARS 3, MLP 1 |
| deg_w1 k=100 | 6 of 32 | TxPert 3, MLP 2, Rhaister 1 |

The winners differ from setting to setting, and are often the methods that do worst on Pearson Δ. The tables cannot say why; a per-cell analysis could.

Per-regime counts for every metric are in `verdicts.csv`.

## 4. What this analysis cannot say

- **The s.e.m. is over held-out perturbation–cell line pairs, not over training seeds.** The report publishes no seed variance, so the intervals here understate total uncertainty.
- **This gate and the report's test answer different questions.** The report's marks come from a paired Wilcoxon test against the strongest competitor (Benjamini–Hochberg corrected). On Pearson Δ they disagree in both directions: the report finds significance where intervals overlap in 7 settings (Tahoe-100M / Unseen cell line, EmeraldBay / Unseen mechanism, L1000 / Unseen cell line, Norman / Both genes unseen, Parse PBMC / Unseen cell type, Dong PBMC / Unseen pert./cell, Dong PBMC / Unseen donor), and intervals separate where the report says not significant in 1 (TISCH2 / Cross study). A paired test can detect a consistent per-pair advantage that unpaired intervals hide; with few pairs it can also lack power. Settling either needs the per-pair predictions, which are not released.
- **Strongest competitor is chosen per setting by its raw mean,** which slightly favours the competitor when several are close.
- **Splits cannot be rebuilt exactly.** The report specifies 3 of 32 settings fully (TISCH2 cohorts, VCC, Norman); for the rest, per-entity membership and seeds are not released. TISCH2 is patient tumour biopsy data, which the charter excludes, so Phase 3 replication is limited to VCC and Norman. This analysis uses only TISCH2's published aggregate numbers.

## 5. Executive summary

**Question.** Google DeepMind reports that CellGemma is the only model to beat a simple population-average baseline in all 32 of its benchmark settings. Does that hold under the stricter standard in our charter? Answered without any GPU, from the paper's published tables alone.

**Findings**

1. **The paper's own numbers mostly check out.** 24 of its 27 stated summary figures match its tables. 3 do not. One of them undoes a claim: the text says CellGemma beats a simple linear model (Rhaister) on one metric, but the paper's own table puts it level at best, and slightly behind on the printed figures. Probably a reporting error, but readers relying on the text would be misled.

2. **“Wins all 32” is weaker than it sounds.** CellGemma's average is higher in 32 of 32 settings. The gap is larger than the uncertainty in **23**. In the other 9 it is within the error bars, too small to call a win. It is never clearly worse.

3. **The gains are real where they matter most.** For drugs the model never saw in training, CellGemma clearly beats the baseline in 7 of 7 settings. The thin margins are elsewhere:
   - in the 13 settings where a simple linear model can run, CellGemma clearly beats the best competitor in only 4;
   - on the smallest dataset (Dong PBMC), where no comparison is clear in any of its 4 settings.

4. **It is a specialist, not an all-rounder.** On measures of whether the model ranks the right genes as changed, CellGemma loses to other models in most settings: 26 of 32 on one measure, 25 of 32 on another.

**Our own prediction was wrong.** The project charter expected the gains to vanish on unseen drugs. They don't. We say so.

**Bottom line.** CellGemma's main claim holds in substance, but the “32 of 32” framing overstates it. The supportable version: a clear advantage on unseen drugs, a marginal one where simple models already do well, and worse performance on gene-ranking metrics.

**Limits.** We can't tell whether apparent wins hold up across retraining runs, because the paper doesn't report that. Only 3 of the 32 test splits can be rebuilt exactly.

**Cost so far:** $0, no GPU. **Next:** a ~1 GPU-hour test (about $10 of Colab credit) to measure real running cost before anything bigger is budgeted.

## 6. Version history

| Version | Date | Change |
|---|---|---|
| 1.2 | 2026-12-02 | Phase 3 scope corrected in §4: TISCH2 is patient data, out of the charter's scope, so replication is limited to VCC and Norman. |
| 1.1 | 2026-12-02 | Executive summary appended (§5), generated from the data with each qualitative claim asserted at build time. |
| 1.0 | 2026-12-02 | Replication gate, baseline gate on all 19 metric tables, caveats. |
