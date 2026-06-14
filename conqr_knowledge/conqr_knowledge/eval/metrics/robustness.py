"""Robustness KPIs (group 11).

Success rates broken down by query character. Each record carries ``query_type``
(exact | semantic | vague | multi_hop | wrong_scope | no_evidence | multilingual
| empty | long | special_character | low_similarity), ``lang``, and ``passed``
(case-level success: positives must retrieve a relevant chunk; wrong-scope /
no-evidence must return empty). A metric is ``None`` when its query class has no
cases (so the report shows it as not-applicable rather than a misleading 0).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

# robustness metric -> predicate selecting the records it covers
_SELECTORS: dict[str, Callable[[Mapping], bool]] = {
    "empty_query_handling": lambda r: r.get("query_type") == "empty",
    "long_query_handling": lambda r: r.get("query_type") == "long",
    "multilingual_query_success": lambda r: r.get("query_type") == "multilingual" or r.get("lang") == "fr",
    "wrong_scope_query_handling": lambda r: r.get("query_type") == "wrong_scope",
    "ambiguous_query_handling": lambda r: r.get("query_type") in ("vague", "ambiguous"),
    "special_character_query_handling": lambda r: r.get("query_type") == "special_character",
    "low_similarity_query_handling": lambda r: r.get("query_type") in ("low_similarity", "no_evidence"),
}


def _rate(records: Sequence[Mapping], select: Callable[[Mapping], bool]) -> float | None:
    subset = [r for r in records if select(r)]
    if not subset:
        return None
    return sum(1 for r in subset if r.get("passed")) / len(subset)


def robustness_metrics(records: Sequence[Mapping]) -> dict[str, float | None]:
    """All group-11 KPIs over the per-case records."""
    return {name: _rate(records, sel) for name, sel in _SELECTORS.items()}


def by_query_type(records: Sequence[Mapping]) -> dict[str, dict]:
    """Pass-rate breakdown keyed by the raw ``query_type`` tag."""
    out: dict[str, dict] = {}
    for qt in sorted({r.get("query_type") for r in records if r.get("query_type")}):
        subset = [r for r in records if r.get("query_type") == qt]
        out[qt] = {
            "n": len(subset),
            "pass_rate": sum(1 for r in subset if r.get("passed")) / len(subset) if subset else None,
        }
    return out
