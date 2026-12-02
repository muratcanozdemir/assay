"""Load the published per-setting results and compute the paper's aggregates.

Normalized Recovery (report eq. M.13) rescales a raw score between the
unperturbed control (0) and the split-half replicate upper bound (1):

    NR(m, s) = (v[m, s] - v[CC, s]) / (v[UB, s] - v[CC, s])

For lower-is-better metrics the report negates numerator and denominator
together, which cancels, so the formula is the same for every metric.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from assay.gates import Estimate

CANDIDATE = "CG"
CONTROL = "CC"
UPPER = "UB"
MEAN_SHIFT = "MS"


@dataclass(frozen=True)
class Setting:
    dataset: str
    split: str
    modality: str

    def __str__(self) -> str:
        return f"{self.dataset} / {self.split}"


@dataclass(frozen=True)
class MetricTable:
    metric: str
    param: str
    higher_is_better: bool
    settings: tuple[Setting, ...]  # in the report's row order
    methods: tuple[str, ...]  # in the report's column order
    roles: dict[str, str]  # method -> candidate | competitor | reference
    names: dict[str, str]  # method -> display name
    cells: dict[tuple[Setting, str], Estimate]  # only cells with a value
    marks: dict[Setting, str]  # the report's significance mark on CG

    @property
    def label(self) -> str:
        return f"{self.metric} {self.param}".strip()

    def has(self, setting: Setting, method: str) -> bool:
        return (setting, method) in self.cells

    def applicable(self, method: str) -> list[Setting]:
        return [s for s in self.settings if self.has(s, method)]

    def nr(self, setting: Setting, method: str) -> float:
        v = self.cells[(setting, method)].mean
        cc = self.cells[(setting, CONTROL)].mean
        ub = self.cells[(setting, UPPER)].mean
        return (v - cc) / (ub - cc)

    def mean_nr(self, method: str, settings: Iterable[Setting] | None = None) -> float:
        chosen = list(self.applicable(method) if settings is None else settings)
        if not chosen:
            raise ValueError(f"{method}: no settings")
        return sum(self.nr(s, method) for s in chosen) / len(chosen)

    def benchmark_score(self, method: str) -> float:
        """Report eq. M.14: raw values averaged over all settings, 0 where unsupported."""
        return sum(self.cells[(s, method)].mean for s in self.applicable(method)) / len(self.settings)

    def strongest_competitor(self, setting: Setting) -> str | None:
        """The competitor with the best raw mean in this setting, if any ran."""
        ran = [m for m in self.methods if self.roles[m] == "competitor" and self.has(setting, m)]
        if not ran:
            return None
        sign = 1 if self.higher_is_better else -1
        return max(ran, key=lambda m: sign * self.cells[(setting, m)].mean)


def load(path: Path) -> list[MetricTable]:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    tables: dict[tuple[str, str], list[dict[str, str]]] = {}
    for r in rows:
        tables.setdefault((r["metric"], r["param"]), []).append(r)
    out: list[MetricTable] = []
    for (metric, param), rs in tables.items():
        settings: list[Setting] = []
        methods: list[str] = []
        cells: dict[tuple[Setting, str], Estimate] = {}
        marks: dict[Setting, str] = {}
        for r in rs:
            s = Setting(r["dataset"], r["split"], r["modality"])
            if s not in settings:
                settings.append(s)
            if r["method"] not in methods:
                methods.append(r["method"])
            if r["status"] == "value":
                cells[(s, r["method"])] = Estimate(float(r["mean"]), float(r["sem"]))
            if r["method"] == CANDIDATE:
                marks[s] = r["mark"]
        out.append(MetricTable(
            metric=metric,
            param=param,
            higher_is_better=rs[0]["higher_is_better"] == "true",
            settings=tuple(settings),
            methods=tuple(methods),
            roles={r["method"]: r["role"] for r in rs},
            names={r["method"]: r["method_name"] for r in rs},
            cells=cells,
            marks=marks,
        ))
    return out


def find(tables: list[MetricTable], metric: str, param: str = "") -> MetricTable:
    hits = [t for t in tables if (t.metric, t.param) == (metric, param)]
    if len(hits) != 1:
        raise KeyError((metric, param))
    return hits[0]
