import pytest

from assay.gates import (
    Estimate,
    GateFailed,
    GateResult,
    Verdict,
    baseline_gate,
    budget_gate,
    compare,
    enforce,
)


def test_enforce_passes_when_all_pass():
    results = [GateResult("a", True, ""), GateResult("b", True, "")]
    assert enforce(results) == results


def test_enforce_raises_listing_every_failure():
    with pytest.raises(GateFailed) as info:
        enforce([GateResult("a", False, "x"), GateResult("b", True, ""), GateResult("c", False, "y")])
    assert [r.gate for r in info.value.failures] == ["a", "c"]


def test_enforce_fails_closed_on_no_results():
    with pytest.raises(GateFailed):
        enforce([])


@pytest.mark.parametrize(
    ("estimate", "remaining", "passed"),
    [(1.0, 2.0, True), (2.0, 2.0, True), (2.01, 2.0, False), (-1.0, 2.0, False), (1.0, -2.0, False)],
)
def test_budget_gate(estimate, remaining, passed):
    assert budget_gate(estimate, remaining).passed is passed


# 95% CI half-width is 1.96 * sem; with sem = 0.01 that is ~0.0196.
@pytest.mark.parametrize(
    ("cand", "base", "higher", "verdict"),
    [
        (0.60, 0.50, True, Verdict.BETTER),
        (0.50, 0.60, True, Verdict.WORSE),
        (0.53, 0.50, True, Verdict.OVERLAP),  # gap 0.03 < 2 * 0.0196
        (0.50, 0.60, False, Verdict.BETTER),  # lower is better
        (0.60, 0.50, False, Verdict.WORSE),
        (0.50, 0.53, False, Verdict.OVERLAP),
    ],
)
def test_compare(cand, base, higher, verdict):
    assert compare(Estimate(cand, 0.01), Estimate(base, 0.01), higher) is verdict


def test_baseline_gate_passes_only_on_better():
    assert baseline_gate(Estimate(0.6, 0.01), Estimate(0.5, 0.01), True, "x").passed
    assert not baseline_gate(Estimate(0.53, 0.01), Estimate(0.5, 0.01), True, "x").passed
    assert not baseline_gate(Estimate(0.4, 0.01), Estimate(0.5, 0.01), True, "x").passed
