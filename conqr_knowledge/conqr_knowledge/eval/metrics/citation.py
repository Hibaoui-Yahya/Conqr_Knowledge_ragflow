"""Citation quality KPIs (group 3).

Citations may be :class:`conqr_knowledge.gateway.models.Citation` objects or
plain dicts; :func:`_cattr` reads either. Supported provenance fields:
``source_owner``, ``source_type``, ``source_id``, ``source_url``,
``document_id``, ``chunk_id``. All metrics no-op safely when there is no answer
or no citation.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

CITATION_FIELDS = ("source_owner", "source_type", "source_id", "source_url", "document_id", "chunk_id")


def _cattr(citation: Any, name: str) -> Any:
    if isinstance(citation, Mapping):
        return citation.get(name)
    return getattr(citation, name, None)


def _cited_ids(citations: Sequence[Any]) -> list[str]:
    return [cid for c in citations if (cid := _cattr(c, "chunk_id"))]


def valid_citation_count(citations: Sequence[Any], retrieved_ids: Sequence[str] | None = None) -> int:
    """Citations with a non-empty chunk_id that (when known) was actually retrieved."""
    retrieved = set(retrieved_ids) if retrieved_ids is not None else None
    n = 0
    for c in citations:
        cid = _cattr(c, "chunk_id")
        if not cid:
            continue
        if retrieved is not None and cid not in retrieved:
            continue
        n += 1
    return n


def citation_precision(citations: Sequence[Any], relevant: Sequence[str]) -> float | None:
    """Cited chunks that are relevant / cited chunks. ``None`` if there are no citations."""
    cited = _cited_ids(citations)
    if not cited:
        return None
    rel = set(relevant)
    return sum(1 for cid in cited if cid in rel) / len(cited)


def citation_recall(citations: Sequence[Any], relevant: Sequence[str]) -> float | None:
    """Relevant chunks that were cited / relevant chunks. ``None`` if no relevant."""
    rel = set(relevant)
    if not rel:
        return None
    cited = set(_cited_ids(citations))
    return len(cited & rel) / len(rel)


def citation_f1(citations: Sequence[Any], relevant: Sequence[str]) -> float | None:
    p = citation_precision(citations, relevant)
    r = citation_recall(citations, relevant)
    if p is None or r is None:
        return None
    if p + r == 0:
        return 0.0
    return 2 * p * r / (p + r)


def answer_has_citation(answer: str | None, citations: Sequence[Any]) -> bool:
    """True iff an answer was generated and carries at least one citation with a chunk_id."""
    return bool(answer) and bool(_cited_ids(citations))


def citation_source_accuracy(citations: Sequence[Any], expected: Mapping[str, Any] | None) -> float | None:
    """Fraction of citations whose provenance matches every available expected constraint.

    ``expected`` maps a citation field (e.g. ``source_owner``) to an allowed
    value or collection of values. Only fields present in ``expected`` are
    checked. ``None`` when nothing is expected or there are no citations.
    """
    if not expected or not citations:
        return None
    constraints = {k: v for k, v in expected.items() if k in CITATION_FIELDS and v}

    def matches(c: Any) -> bool:
        for field, allowed in constraints.items():
            actual = _cattr(c, field)
            allowed_set = {str(a) for a in allowed} if isinstance(allowed, (list, tuple, set)) else {str(allowed)}
            if actual is None or str(actual) not in allowed_set:
                return False
        return True

    if not constraints:
        return None
    return sum(1 for c in citations if matches(c)) / len(citations)


def citation_required_pass(
    requires_citation: bool,
    citations: Sequence[Any],
    retrieved_ids: Sequence[str] | None = None,
) -> bool | None:
    """``None`` when citation is not required; else True iff >=1 valid citation exists."""
    if not requires_citation:
        return None
    return valid_citation_count(citations, retrieved_ids) >= 1


def answer_is_uncited(answer: str | None, citations: Sequence[Any]) -> bool:
    """Per-case flag: a non-empty answer exists but carries no citation."""
    return bool(answer) and not _cited_ids(citations)


# ---- aggregate helpers (computed across cases) ----


def citation_coverage(per_case: Sequence[tuple[bool, int]]) -> float | None:
    """Percentage of *answered* cases that carry >=1 citation.

    ``per_case`` is a list of ``(has_answer, n_citations)``. ``None`` if no case
    produced an answer.
    """
    answered = [n for has, n in per_case if has]
    if not answered:
        return None
    return sum(1 for n in answered if n > 0) / len(answered)


def uncited_answer_rate(per_case: Sequence[tuple[bool, int]]) -> float | None:
    """Fraction of answered cases that have no citation. ``None`` if no case answered."""
    answered = [n for has, n in per_case if has]
    if not answered:
        return None
    return sum(1 for n in answered if n == 0) / len(answered)


def citation_metrics(
    citations: Sequence[Any],
    relevant: Sequence[str],
    *,
    answer: str | None = None,
    requires_citation: bool = False,
    expected_sources: Mapping[str, Any] | None = None,
    retrieved_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """All per-case citation KPIs."""
    return {
        "citation_precision": citation_precision(citations, relevant),
        "citation_recall": citation_recall(citations, relevant),
        "citation_f1": citation_f1(citations, relevant),
        "citation_source_accuracy": citation_source_accuracy(citations, expected_sources),
        "citation_required_pass": citation_required_pass(requires_citation, citations, retrieved_ids),
        "answer_has_citation": answer_has_citation(answer, citations),
        "answer_is_uncited": answer_is_uncited(answer, citations),
        "n_citations": len(_cited_ids(citations)),
    }
