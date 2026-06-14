"""Retrieval ranking KPIs (group 1).

Pure functions over ``retrieved`` (chunk/doc ids in rank order) and ``relevant``
(ground-truth ids). Binary relevance by default; nDCG/DCG accept an optional
``gains`` map so graded relevance can be added later without an API change.

Conventions shared across the eval package:
- a metric returns ``None`` when it is *not applicable* (e.g. recall with no
  relevant ids, precision with nothing retrieved) so the aggregator skips it
  cleanly rather than averaging in a misleading zero;
- never divide by zero;
- empty ``retrieved`` and empty ``relevant`` are always handled.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Sequence


def _topk(retrieved: Sequence[str], k: int) -> list[str]:
    return list(retrieved[: max(0, k)])


def recall_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float | None:
    """Fraction of relevant ids found in the top-k. ``None`` if nothing is relevant."""
    rel = set(relevant)
    if not rel:
        return None
    return len(set(_topk(retrieved, k)) & rel) / len(rel)


def precision_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float | None:
    """Fraction of the top-k that is relevant. ``None`` if nothing was retrieved.

    Denominator is the actual number of retrieved items in the window (``<= k``)
    so a short result list is not penalised for being short.
    """
    topk = _topk(retrieved, k)
    if not topk:
        return None
    return len(set(topk) & set(relevant)) / len(topk)


def hit_rate_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float | None:
    """1.0 if at least one relevant id appears in the top-k, else 0.0. ``None`` if no relevant."""
    rel = set(relevant)
    if not rel:
        return None
    return 1.0 if set(_topk(retrieved, k)) & rel else 0.0


def miss_rate_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float | None:
    """Complement of :func:`hit_rate_at_k`. ``None`` if no relevant."""
    hit = hit_rate_at_k(retrieved, relevant, k)
    return None if hit is None else 1.0 - hit


def first_relevant_rank(retrieved: Sequence[str], relevant: Sequence[str]) -> int | None:
    """1-based rank of the first relevant id, or ``None`` if none retrieved."""
    rel = set(relevant)
    for i, cid in enumerate(retrieved, 1):
        if cid in rel:
            return i
    return None


def mrr(retrieved: Sequence[str], relevant: Sequence[str]) -> float | None:
    """Reciprocal of the first relevant rank.

    ``None`` when there is no relevant id at all (not applicable) — consistent with
    :func:`recall_at_k` / :func:`ndcg_at_k`, so the aggregator measures MRR over the
    same case set as recall rather than counting empty-ground-truth cases as 0.0.
    ``0.0`` when relevant ids exist but none were retrieved.
    """
    if not relevant:
        return None
    rank = first_relevant_rank(retrieved, relevant)
    return 1.0 / rank if rank else 0.0


def mean_rank(retrieved: Sequence[str], relevant: Sequence[str]) -> float | None:
    """Mean 1-based rank of the relevant ids that were retrieved. ``None`` if none appear."""
    rel = set(relevant)
    ranks = [i for i, cid in enumerate(retrieved, 1) if cid in rel]
    return sum(ranks) / len(ranks) if ranks else None


def map_at_k(retrieved: Sequence[str], relevant: Sequence[str], k: int) -> float | None:
    """Average precision at k. Handles multiple relevant ids. ``None`` if no relevant.

    AP = (sum of precision@i over the ranks i<=k where a relevant id occurs)
    divided by ``min(len(relevant), k)`` so a perfect top-k scores 1.0.
    """
    rel = set(relevant)
    if not rel:
        return None
    topk = _topk(retrieved, k)
    hits = 0
    score = 0.0
    for i, cid in enumerate(topk, 1):
        if cid in rel:
            hits += 1
            score += hits / i
    denom = min(len(rel), k)
    return score / denom if denom else 0.0


def _gain(cid: str, relevant: set[str], gains: Mapping[str, float] | None) -> float:
    if gains is not None:
        return float(gains.get(cid, 0.0))
    return 1.0 if cid in relevant else 0.0


def dcg_at_k(
    retrieved: Sequence[str],
    relevant: Sequence[str],
    k: int,
    gains: Mapping[str, float] | None = None,
) -> float:
    """Discounted cumulative gain over the top-k.

    Binary by default (gain 1 per relevant id). Pass ``gains`` (id -> gain) for
    graded relevance; ``relevant`` is then ignored for the gain lookup.
    """
    rel = set(relevant)
    return sum(_gain(cid, rel, gains) / math.log2(i + 1) for i, cid in enumerate(_topk(retrieved, k), 1))


def ndcg_at_k(
    retrieved: Sequence[str],
    relevant: Sequence[str],
    k: int,
    gains: Mapping[str, float] | None = None,
) -> float | None:
    """Normalised DCG over the top-k. ``None`` when there is no relevant signal.

    Supports binary relevance now (default) and graded relevance via ``gains``;
    the ideal ranking sorts gains descending.
    """
    rel = set(relevant)
    if gains is not None:
        ideal = sorted((g for g in gains.values() if g > 0), reverse=True)[:k]
    else:
        ideal = [1.0] * min(k, len(rel))
    if not ideal:
        return None
    idcg = sum(g / math.log2(i + 1) for i, g in enumerate(ideal, 1))
    if not idcg:
        return 0.0
    return dcg_at_k(retrieved, relevant, k, gains) / idcg


# Canonical k-ladder used by the report and aggregator.
DEFAULT_KS = (1, 3, 5, 10)


def ranking_metrics(
    retrieved: Sequence[str],
    relevant: Sequence[str],
    ks: Sequence[int] = DEFAULT_KS,
    gains: Mapping[str, float] | None = None,
) -> dict[str, float | int | None]:
    """All ranking KPIs for one case as a flat dict (per-k + rank-position metrics)."""
    out: dict[str, float | int | None] = {}
    for k in ks:
        out[f"recall_at_{k}"] = recall_at_k(retrieved, relevant, k)
        out[f"precision_at_{k}"] = precision_at_k(retrieved, relevant, k)
        out[f"hit_rate_at_{k}"] = hit_rate_at_k(retrieved, relevant, k)
        out[f"miss_rate_at_{k}"] = miss_rate_at_k(retrieved, relevant, k)
        out[f"map_at_{k}"] = map_at_k(retrieved, relevant, k)
        out[f"ndcg_at_{k}"] = ndcg_at_k(retrieved, relevant, k, gains)
    out["mrr"] = mrr(retrieved, relevant)
    out["mean_rank"] = mean_rank(retrieved, relevant)
    out["first_relevant_rank"] = first_relevant_rank(retrieved, relevant)
    return out
