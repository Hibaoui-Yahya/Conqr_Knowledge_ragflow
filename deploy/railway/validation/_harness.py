"""Tiny shared check harness for the live validation scripts.

NOT a test framework — just a uniform PASS/FAIL collector so every validation
script prints the same table and exits non-zero if any check fails (so it can
gate a deploy in CI). No live result is ever fabricated: a check only passes if
its assertion actually held during this run.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field


@dataclass
class Result:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Checks:
    title: str
    results: list[Result] = field(default_factory=list)

    def check(self, name: str, fn) -> bool:
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001 - a failed check is data
            ok, detail = False, f"exception: {exc!r}"
        self.results.append(Result(name, bool(ok), str(detail)))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)

    def summary_and_exit(self) -> None:
        passed = sum(r.ok for r in self.results)
        total = len(self.results)
        print(f"\n{self.title}: {passed}/{total} passed")
        if passed != total:
            print("RESULT: FAIL")
            sys.exit(1)
        print("RESULT: PASS")


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round((pct / 100.0) * (len(s) - 1)))))
    return s[k]


def timed(fn):
    t0 = time.perf_counter()
    out = fn()
    return out, (time.perf_counter() - t0) * 1000.0
