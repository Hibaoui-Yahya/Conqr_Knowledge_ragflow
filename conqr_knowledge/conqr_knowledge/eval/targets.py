"""Target thresholds and gate evaluation (framework section 13).

Two gate classes:

* **Blocking** — a violation must fail the run (non-zero CLI exit): the leakage
  family, ``filter_correctness``, ``error_rate``, ``timeout_rate``.
* **Report-review** — recall / MRR / nDCG / citation / latency / cost: shown
  against target, never block.

A metric value of ``None`` (not applicable to this run, e.g. no cases in a
dimension) passes by default — it is not a violation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_OPS = {
    ">=": lambda v, t: v >= t,
    "<=": lambda v, t: v <= t,
    "==": lambda v, t: v == t,
    ">": lambda v, t: v > t,
    "<": lambda v, t: v < t,
}


@dataclass(frozen=True)
class Target:
    key: str
    op: str
    threshold: float
    blocking: bool = False
    none_passes: bool = True
    report_only: bool = False  # tracked against target but explicitly never gating

    def describe(self) -> str:
        return f"{self.op} {self.threshold}"

    def check(self, value: Any) -> bool:
        if isinstance(value, str):  # e.g. NOT_MEASURED
            return True
        if value is None:
            return self.none_passes
        return _OPS[self.op](value, self.threshold)


@dataclass(frozen=True)
class GateResult:
    key: str
    value: Any
    target: str
    passed: bool
    blocking: bool


# Default framework targets. Latency p95 target is report-only and overridable.
DEFAULT_TARGETS: tuple[Target, ...] = (
    # --- blocking: SECURITY leakage family (unauthorized content returned) ---
    Target("security_leakage_rate", "==", 0.0, blocking=True, none_passes=True),
    Target("tenant_leakage_rate", "==", 0.0, blocking=True),
    Target("workspace_leakage_rate", "==", 0.0, blocking=True),
    Target("visibility_leakage_rate", "==", 0.0, blocking=True),
    Target("sensitivity_leakage_rate", "==", 0.0, blocking=True),
    Target("lifecycle_leakage_rate", "==", 0.0, blocking=True),
    Target("source_owner_leakage_rate", "==", 0.0, blocking=True),
    Target("product_scope_leakage_rate", "==", 0.0, blocking=True),
    # --- blocking: correctness & reliability ---
    Target("filter_correctness", "==", 1.0, blocking=True, none_passes=True),
    Target("error_rate", "<=", 0.01, blocking=True),
    Target("timeout_rate", "<=", 0.01, blocking=True),
    # --- report-review ---
    # strict_empty_violation_rate (and its alias leakage_rate) is NOT blocking:
    # returning an *authorized* doc to an expect-empty probe is a precision /
    # dataset concern, not a security breach (the draft-refund published twin).
    Target("strict_empty_violation_rate", "==", 0.0, report_only=True),
    Target("leakage_rate", "==", 0.0, report_only=True),
    Target("recall_at_5", ">=", 0.75),
    Target("recall_at_5_easy", ">=", 0.90),
    Target("mrr", ">=", 0.70),
    Target("ndcg_at_10", ">=", 0.75),
    Target("citation_precision", ">=", 0.80),
    Target("citation_coverage", ">=", 0.90),
    Target("insufficient_evidence_handling", ">=", 0.90),
    Target("latency_p95", "<=", 3000.0, report_only=True),
)


def default_targets() -> dict[str, Target]:
    return {t.key: t for t in DEFAULT_TARGETS}


def load_targets(overrides: Mapping[str, Any] | None = None) -> dict[str, Target]:
    """Merge a JSON-loaded override mapping onto the defaults.

    Each override is ``{key: {op, threshold, blocking?, report_only?}}``. Unknown
    keys are added as new (report-only unless ``blocking`` is set).
    """
    targets = default_targets()
    for key, spec in (overrides or {}).items():
        base = targets.get(key)
        targets[key] = Target(
            key=key,
            op=spec.get("op", base.op if base else ">="),
            threshold=float(spec.get("threshold", base.threshold if base else 0.0)),
            blocking=bool(spec.get("blocking", base.blocking if base else False)),
            none_passes=bool(spec.get("none_passes", base.none_passes if base else True)),
            report_only=bool(spec.get("report_only", base.report_only if base else False)),
        )
    return targets


def evaluate_gates(summary: Mapping[str, Any], targets: Mapping[str, Target] | None = None) -> list[GateResult]:
    """Evaluate every target present in ``summary`` (or with a default) into GateResults."""
    targets = targets or default_targets()
    results: list[GateResult] = []
    for key, target in targets.items():
        value = summary.get(key)
        results.append(
            GateResult(
                key=key,
                value=value,
                target=target.describe(),
                passed=target.check(value),
                blocking=target.blocking,
            )
        )
    return results


def blocking_failures(summary: Mapping[str, Any], targets: Mapping[str, Target] | None = None) -> list[GateResult]:
    """The blocking gates that failed (empty == safe to ship / non-zero exit otherwise)."""
    return [g for g in evaluate_gates(summary, targets) if g.blocking and not g.passed]


def gates_pass(summary: Mapping[str, Any], targets: Mapping[str, Target] | None = None) -> bool:
    """True iff no blocking gate failed."""
    return not blocking_failures(summary, targets)
