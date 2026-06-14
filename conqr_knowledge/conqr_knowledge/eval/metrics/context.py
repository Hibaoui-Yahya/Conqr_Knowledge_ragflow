"""Context quality KPIs (group 2).

These score the *set* of chunks a retrieval returned (not their rank): how much
of it is on-target, how diverse the sources are, how redundant the set is, and
the spread of similarity scores. All tolerate missing similarity and work with
one source or many.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def context_precision(retrieved_ids: Sequence[str], relevant: Sequence[str]) -> float | None:
    """Fraction of retrieved chunks that are relevant. ``None`` if nothing retrieved."""
    if not retrieved_ids:
        return None
    rel = set(relevant)
    return sum(1 for cid in retrieved_ids if cid in rel) / len(retrieved_ids)


def context_recall(retrieved_ids: Sequence[str], relevant: Sequence[str]) -> float | None:
    """Fraction of expected relevant chunks that were retrieved. ``None`` if no relevant."""
    rel = set(relevant)
    if not rel:
        return None
    return len(set(retrieved_ids) & rel) / len(rel)


def context_f1(retrieved_ids: Sequence[str], relevant: Sequence[str]) -> float | None:
    """Harmonic mean of context precision and recall."""
    return _f1(context_precision(retrieved_ids, relevant), context_recall(retrieved_ids, relevant))


def context_entity_coverage(texts: Sequence[str], expected_entities: Sequence[str]) -> float | None:
    """Fraction of expected entities that appear (case-insensitively) in any chunk text.

    ``None`` when the case declares no expected entities (metric not applicable).
    """
    if not expected_entities:
        return None
    blob = "\n".join(t for t in texts if t).lower()
    found = sum(1 for ent in expected_entities if ent and ent.lower() in blob)
    return found / len(expected_entities)


def duplicate_chunk_rate(retrieved_ids: Sequence[str]) -> float | None:
    """Repeated chunk ids / total retrieved. 0.0 when all ids are unique. ``None`` if empty."""
    if not retrieved_ids:
        return None
    return (len(retrieved_ids) - len(set(retrieved_ids))) / len(retrieved_ids)


def _source_key(chunk: Mapping, source_field: str) -> str | None:
    meta = chunk.get("metadata") or {}
    return meta.get(source_field) or chunk.get(source_field) or chunk.get("document_id")


def unique_source_count(chunks: Sequence[Mapping], source_field: str = "source_id") -> int:
    """Number of distinct sources among retrieved chunks (falls back to document_id)."""
    return len({key for ch in chunks if (key := _source_key(ch, source_field)) is not None})


def source_diversity_score(chunks: Sequence[Mapping], source_field: str = "source_id") -> float | None:
    """Unique sources / total chunks, in [0, 1]. ``None`` if empty. 1.0 == every chunk a distinct source."""
    if not chunks:
        return None
    return unique_source_count(chunks, source_field) / len(chunks)


def chunk_redundancy_rate(chunks: Sequence[Mapping]) -> float | None:
    """Fraction of chunks that duplicate earlier *content* (by content_hash, else text, else id).

    Distinct from :func:`duplicate_chunk_rate`, which only looks at chunk ids.
    ``None`` if empty.
    """
    if not chunks:
        return None
    seen: set = set()
    redundant = 0
    for ch in chunks:
        meta = ch.get("metadata") or {}
        key = meta.get("content_hash") or ch.get("content") or ch.get("id")
        if key in seen:
            redundant += 1
        else:
            seen.add(key)
    return redundant / len(chunks)


def _similarities(chunks: Sequence[Mapping]) -> list[float]:
    out: list[float] = []
    for ch in chunks:
        sim = ch.get("similarity")
        if sim is not None:
            out.append(float(sim))
    return out


def average_similarity(chunks: Sequence[Mapping]) -> float | None:
    sims = _similarities(chunks)
    return sum(sims) / len(sims) if sims else None


def min_similarity(chunks: Sequence[Mapping]) -> float | None:
    sims = _similarities(chunks)
    return min(sims) if sims else None


def max_similarity(chunks: Sequence[Mapping]) -> float | None:
    sims = _similarities(chunks)
    return max(sims) if sims else None


def context_metrics(
    chunks: Sequence[Mapping],
    relevant: Sequence[str],
    expected_entities: Sequence[str] | None = None,
    source_field: str = "source_id",
) -> dict[str, float | int | None]:
    """All context-quality KPIs for one case."""
    ids = [ch.get("id") for ch in chunks]
    texts = [ch.get("content") or "" for ch in chunks]
    return {
        "context_precision": context_precision(ids, relevant),
        "context_recall": context_recall(ids, relevant),
        "context_f1": context_f1(ids, relevant),
        "context_entity_coverage": context_entity_coverage(texts, expected_entities or []),
        "duplicate_chunk_rate": duplicate_chunk_rate(ids),
        "unique_source_count": unique_source_count(chunks, source_field),
        "source_diversity_score": source_diversity_score(chunks, source_field),
        "chunk_redundancy_rate": chunk_redundancy_rate(chunks),
        "average_similarity": average_similarity(chunks),
        "min_similarity": min_similarity(chunks),
        "max_similarity": max_similarity(chunks),
    }
