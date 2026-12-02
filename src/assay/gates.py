"""Fail-closed gates.

A gate is a deterministic check that returns a GateResult. `enforce` raises
if any result failed; there is no override flag and no model judgment.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

Z_95 = 1.959963984540054  # two-sided 95% normal quantile


@dataclass(frozen=True)
class GateResult:
    gate: str
    passed: bool
    detail: str


class GateFailed(Exception):
    def __init__(self, failures: list[GateResult]) -> None:
        self.failures = failures
        lines = "\n".join(f"  [{r.gate}] {r.detail}" for r in failures)
        super().__init__(f"{len(failures)} gate(s) failed:\n{lines}")


def enforce(results: Iterable[GateResult]) -> list[GateResult]:
    results = list(results)
    if not results:
        raise GateFailed([GateResult("enforce", False, "no gate results supplied")])
    failures = [r for r in results if not r.passed]
    if failures:
        raise GateFailed(failures)
    return results


# --- Budget gate ---------------------------------------------------------


def budget_gate(estimated_gpu_hours: float, remaining_gpu_hours: float) -> GateResult:
    """Refuse a run whose estimate exceeds the remaining quota."""
    if estimated_gpu_hours < 0 or remaining_gpu_hours < 0:
        return GateResult("budget", False, "negative hours are invalid")
    ok = estimated_gpu_hours <= remaining_gpu_hours
    return GateResult(
        "budget",
        ok,
        f"estimate {estimated_gpu_hours:.2f} h vs remaining {remaining_gpu_hours:.2f} h",
    )


# --- Baseline gate -------------------------------------------------------


@dataclass(frozen=True)
class Estimate:
    mean: float
    sem: float

    def ci(self, z: float = Z_95) -> tuple[float, float]:
        return (self.mean - z * self.sem, self.mean + z * self.sem)


class Verdict(StrEnum):
    BETTER = "better"  # intervals separate, candidate ahead
    WORSE = "worse"  # intervals separate, baseline ahead
    OVERLAP = "overlap"  # intervals overlap: no claim either way


def compare(candidate: Estimate, baseline: Estimate, higher_is_better: bool) -> Verdict:
    c_lo, c_hi = candidate.ci()
    b_lo, b_hi = baseline.ci()
    if higher_is_better:
        if c_lo > b_hi:
            return Verdict.BETTER
        if c_hi < b_lo:
            return Verdict.WORSE
    else:
        if c_hi < b_lo:
            return Verdict.BETTER
        if c_lo > b_hi:
            return Verdict.WORSE
    return Verdict.OVERLAP


def baseline_gate(
    candidate: Estimate, baseline: Estimate, higher_is_better: bool, label: str
) -> GateResult:
    """Pass only when the candidate beats the baseline with separated 95% CIs."""
    verdict = compare(candidate, baseline, higher_is_better)
    return GateResult("baseline", verdict is Verdict.BETTER, f"{label}: {verdict}")
