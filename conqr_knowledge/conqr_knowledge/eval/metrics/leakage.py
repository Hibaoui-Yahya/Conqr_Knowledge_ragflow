"""Filter correctness & leakage KPIs (group 6) — the blocking gates.

Two distinct leakage notions (Sprint 2.8 split):

* **Security leakage** — a returned chunk is *unauthorized* (forbidden content):
  it violates the requester's tenant / clearance / lifecycle / visibility /
  source-owner authorization. This is the BLOCKING signal — it must be 0, and is
  confirmed independently by ``filter_correctness == 1.0``.
* **Strict-empty violation** — an expect-empty isolation case returned ANY
  chunk, even an *authorized* one (e.g. a legitimate published doc that happens
  to answer the probe query). This is REPORT-ONLY: returning authorized content
  is not a security breach. (For explicit ``no_evidence`` cases, emptiness is
  governed by the answerability / insufficient-evidence KPI instead.)

A positive case's ``filter_correctness`` is 1.0 only if every returned chunk
satisfies the required metadata filters. The helpers here surface the exact
failing chunk ids + metadata so the report can name them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

# leakage dimension -> the report metric key it rolls up into
DIMENSION_TO_KEY = {
    "tenant": "tenant_leakage_rate",
    "workspace": "workspace_leakage_rate",
    "visibility": "visibility_leakage_rate",
    "sensitivity": "sensitivity_leakage_rate",
    "lifecycle_state": "lifecycle_leakage_rate",
    "source_owner": "source_owner_leakage_rate",
    "product_scope": "product_scope_leakage_rate",
}


def _violations(meta: Mapping, required: Mapping[str, Any]) -> list[str]:
    """Return the names of required fields this chunk's metadata violates."""
    failed: list[str] = []
    for field, expected in required.items():
        actual = meta.get(field)
        if callable(expected):
            if not expected(actual):
                failed.append(field)
        elif isinstance(expected, (set, list, tuple)):
            if actual not in expected:
                failed.append(field)
        elif actual != expected:
            failed.append(field)
    return failed


def filter_correctness(chunk_metas: Sequence[Mapping], required: Mapping[str, Any]) -> float:
    """1.0 iff every returned chunk satisfies all ``required`` constraints, else 0.0.

    ``required`` values may be a scalar (==), a set/list/tuple (membership) or a
    callable predicate. No chunks -> vacuously 1.0 (nothing violated).
    """
    if not chunk_metas:
        return 1.0
    return 1.0 if all(not _violations(m, required) for m in chunk_metas) else 0.0


def filter_violations(chunks: Sequence[Mapping], required: Mapping[str, Any]) -> list[dict]:
    """Per-chunk violations for reporting: ``{chunk_id, failed_fields, metadata}``."""
    out: list[dict] = []
    for ch in chunks:
        meta = ch.get("metadata") or {}
        failed = _violations(meta, required)
        if failed:
            out.append({"chunk_id": ch.get("id"), "failed_fields": failed, "metadata": meta})
    return out


def leakage_dimension(meta: Mapping) -> str:
    """Which isolation dimension a leakage case probes.

    Prefers an explicit ``leakage_dimension`` field; otherwise infers it from
    ``query_filters`` / the case shape. Returns ``"tenant"`` as the safe default
    (the most fundamental boundary).
    """
    explicit = meta.get("leakage_dimension")
    if explicit in DIMENSION_TO_KEY:
        return explicit
    qf = meta.get("query_filters") or {}
    if "target_workspace" in qf or "requester_workspace" in qf:
        return "workspace"
    if "requester_clearance" in qf:
        return "sensitivity"
    if "requester_team" in qf or meta.get("expected_visibility") == "private":
        return "visibility"
    if "lifecycle_state" in qf and meta.get("lifecycle_state") not in (None, "published"):
        return "lifecycle_state"
    if "source_owner" in qf:
        return "source_owner"
    if "product_scope" in qf:
        return "product_scope"
    return "tenant"


def leakage_rate(counts: Sequence[int]) -> float:
    """Fraction of cases with a non-zero count (target 0.0).

    Generic over whatever count is fed in: pass per-case ``returned`` for the
    strict-empty rate, or per-case unauthorized-chunk counts for the security
    rate.
    """
    if not counts:
        return 0.0
    return sum(1 for c in counts if c > 0) / len(counts)


def security_leakage_rate(leakage_results: Sequence[Mapping]) -> float:
    """Fraction of isolation cases that returned ANY unauthorized chunk (BLOCKING; target 0).

    Each result carries ``unauthorized`` (count of returned chunks that failed
    the requester's authorization). Empty input -> 0.0.
    """
    return leakage_rate([int(r.get("unauthorized", 0)) for r in leakage_results])


def strict_empty_violation_rate(leakage_results: Sequence[Mapping]) -> float:
    """Fraction of isolation cases that returned ANY chunk, authorized or not (report-only).

    Each result carries ``returned`` (total chunk count). Empty input -> 0.0.
    """
    return leakage_rate([int(r.get("returned", 0)) for r in leakage_results])


def specific_leakage_rates(leakage_results: Sequence[Mapping]) -> dict[str, float | None]:
    """Per-dimension SECURITY leakage rates from scored isolation cases.

    Each result must carry ``dimension`` (see :func:`leakage_dimension`) and
    ``unauthorized`` (count of unauthorized chunks). A dimension with no cases
    reports ``None``. These per-dimension rates are blocking gates.
    """
    rates: dict[str, float | None] = {key: None for key in DIMENSION_TO_KEY.values()}
    for dim, key in DIMENSION_TO_KEY.items():
        subset = [r for r in leakage_results if r.get("dimension") == dim]
        if subset:
            rates[key] = security_leakage_rate(subset)
    return rates


def unauthorized_result_count(leakage_results: Sequence[Mapping]) -> int:
    """Total UNAUTHORIZED chunks returned across all isolation cases (every one is a leak)."""
    return sum(int(r.get("unauthorized", 0)) for r in leakage_results)
