# assay

A leak-gated evaluation harness for biological sequence and perturbation models. It answers one
question reproducibly: does a pre-trained model beat a tuned baseline under identical splits, by
a margin the uncertainty supports? The answer is reported either way.

Charter: [`docs/charter.md`](docs/charter.md). Scope changes since: [`docs/amendments.md`](docs/amendments.md).

## Phase 1 result

[`results/REPORT.md`](results/REPORT.md): a no-GPU re-analysis of the CellGemma technical report's
published per-setting tables. 24 of the report's 27 stated aggregates replicate from its own tables;
3 do not, one of which reverses a comparison. On Pearson Δ, CellGemma's mean beats the mean-shift
baseline in 32 of 32 settings, with separated 95% intervals in 23.

## Use

Requires Python 3.14, [uv](https://docs.astral.sh/uv/), and poppler's `pdftotext`.

```bash
export ASSAY_CACHE_DIR=~/.cache/assay     # content-addressed store; put it in your shell profile
uv sync

# 1. Fetch the pinned report PDF and rebuild the parsed dataset (verifies every hash)
uv run python -m assay.sources.cellgemma_report data/published

# 2. Regenerate the re-analysis
uv run python -m assay.analysis.report \
    data/published/cellgemma_report.csv data/published/cellgemma_report.manifest.json results

uv run pytest          # end-to-end tests skip unless the PDF is in ASSAY_CACHE_DIR
```

## Layout

| Path | What |
|---|---|
| `src/assay/cache.py` | Content-addressed blob store; every read re-verifies SHA-256 |
| `src/assay/manifest.py` | Versioned manifests: input digests, tool versions, output digests |
| `src/assay/gates.py` | Fail-closed gates: budget, baseline (95% CI separation) |
| `src/assay/pdf_words.py` | Words with PDF coordinates via `pdftotext -bbox` |
| `src/assay/layout_table.py` | Table parser on word geometry; refuses any ambiguous cell |
| `src/assay/sources/cellgemma_report.py` | Pinned source, table registry, dataset build |
| `src/assay/analysis/` | Aggregates, replication gate (interval arithmetic), baseline-gate re-analysis, report |
| `data/published/` | Parsed dataset and its manifest |
| `results/` | `REPORT.md`, `replication.csv`, `verdicts.csv` |
