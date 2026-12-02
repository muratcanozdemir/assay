# Charter: assay

**assay** is a leak-gated evaluation harness for biological sequence and perturbation models.

Baseline: 2026-12-02. Scope changes are named in [`amendments.md`](amendments.md).

## Objective

Answer one question reproducibly: does a pre-trained model beat a tuned baseline under identical
splits and a fixed compute budget, by a margin the uncertainty supports? Report the answer either
way. A negative result is a deliverable, not a failure.

## Substrate

**CellGemma**, a perturbation-response model on a Gemma 4 backbone, released under Apache 2.0. Its
technical report publishes per-setting results for 32 held-out settings across 10 datasets, against
eight competing methods and a mean-shift baseline. Those tables are what the harness is validated
against.

The project was first scoped around DNA language models (BEND and GUE benchmarks, with DNABERT-2,
HyenaDNA and a one-hot CNN baseline). It was narrowed to CellGemma because CellGemma ships published
numbers that serve as both the validation target and the application. DNA stays the fallback, since
BEND and GUE release their splits.

## Hypothesis under test

From the model card's summary table: CellGemma's gains over mean shift are large on in-distribution
splits and noise-level on the generalization splits that matter for an unseen drug. The win-count
framing ("beats the baseline in all 32 settings") would hide this.

## Gates: fail-closed, no model judgment

1. **Leakage.** Where the harness builds splits, test and train must not share entities above a
   threshold. Where a benchmark supplies the splits, the gate verifies that the published definitions
   are complete enough to rebuild them. A failure stops the run before any GPU is allocated.
2. **Replication.** The harness must reproduce published numbers within a tolerance derived from
   their stated precision. Until it does, no result counts as a claim.
3. **Baseline.** A model counts as an improvement only when it beats the baseline with non-overlapping
   95% confidence intervals on the same splits.
4. **Budget.** GPU hours are estimated before launch, and the run is refused when the estimate exceeds
   the remaining quota.

## Scope

**In:** a content-addressed data layer with deterministic splits and versioned manifests; the four
gates; replication of published results; one small trained component (an expression decoder on a
frozen backbone); a write-up that states negative results plainly.

**Out:**
- pre-training any model;
- new architectures;
- human or patient sequence data of any kind (genetic data is GDPR Article 9 special-category data);
- anything that needs more than the available GPU budget.

## Constraints

- Public datasets only.
- Licences must permit the use. Nucleotide Transformer v2 (cc-by-nc-sa-4.0) is excluded.
- Python standard library first, newest stable Python; every dependency justified.
- Configuration comes from environment variables set in the shell.

## Deliverables

- This repository: the harness, gates, split logic and test suite.
- A results table across models and settings.
- A write-up with negative results stated plainly.
- A talk: how to tell whether a foundation model earns its GPU time.

## Risks

- **The harness reproduces nothing**, and the replication gate blocks every claim. Mitigation: start
  from published numbers that are exact and splits that are released.
- **The pre-trained model loses to the baseline.** This is a possible outcome and is reported as such.
- **Compute is too small** for the full model. Fallback: analyse published results, and run only what
  the budget gate admits.
