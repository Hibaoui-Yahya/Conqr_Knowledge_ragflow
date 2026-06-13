"""Retrieval-quality metrics + per-case scorer + aggregator.

Conventions:
- All ranking metrics take `retrieved_ids` in rank order and a set of
  `relevant_ids` (ground truth). Binary relevance.
- A metric returns `None` when it is not applicable (e.g. recall with no
  relevant ids) so the aggregator can skip it cleanly.
- "Must-return-empty" cases split into `isolation` (leakage) and
  `insufficient_evidence` (refusal) via `classify_case`, so the two product
  targets — leakage rate 0% and insufficient-evidence handling ≥0.90 — are
  measured separately.
"""

from __future__ import annotations

import math
from statistics import mean
from typing import Any


def _topk(retrieved: list[str], k: int) -> list[str]:
    return retrieved[: max(0, k)]


def recall_at_k(retrieved: list[str], relevant: list[str], k: int) -> float | None:
    rel = set(relevant)
    if not rel:
        return None
    return len(set(_topk(retrieved, k)) & rel) / len(rel)


def precision_at_k(retrieved: list[str], relevant: list[str], k: int) -> float | None:
    topk = _topk(retrieved, k)
    if not topk:
        return None
    return len(set(topk) & set(relevant)) / len(topk)


def mrr(retrieved: list[str], relevant: list[str]) -> float:
    rel = set(relevant)
    for i, cid in enumerate(retrieved, 1):
        if cid in rel:
            return 1.0 / i
    return 0.0


def dcg_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    rel = set(relevant)
    return sum(1.0 / math.log2(i + 1) for i, cid in enumerate(_topk(retrieved, k), 1) if cid in rel)


def ndcg_at_k(retrieved: list[str], relevant: list[str], k: int) -> float | None:
    rel = set(relevant)
    if not rel:
        return None
    dcg = dcg_at_k(retrieved, relevant, k)
    ideal_hits = min(k, len(rel))
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0


def citation_precision(cited_ids: list[str], relevant: list[str]) -> float | None:
    if not cited_ids:
        return None
    return len(set(cited_ids) & set(relevant)) / len(cited_ids)


def filter_correctness(chunk_metas: list[dict], required: dict[str, Any]) -> float:
    """1.0 iff every returned chunk satisfies all `required` constraints, else 0.0.

    `required` values may be a scalar (==), a set/list/tuple (membership), or a
    callable predicate. No chunks -> vacuously 1.0 (nothing violated).
    """

    def ok(meta: dict) -> bool:
        for field, expected in required.items():
            actual = meta.get(field)
            if callable(expected):
                if not expected(actual):
                    return False
            elif isinstance(expected, (set, list, tuple)):
                if actual not in expected:
                    return False
            elif actual != expected:
                return False
        return True

    if not chunk_metas:
        return 1.0
    return 1.0 if all(ok(m) for m in chunk_metas) else 0.0


def leakage_rate(returned_counts: list[int]) -> float:
    """Fraction of must-return-empty cases that returned ≥1 result (target 0.0)."""
    if not returned_counts:
        return 0.0
    return sum(1 for c in returned_counts if c > 0) / len(returned_counts)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (p / 100.0)
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return s[int(k)]
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def classify_case(meta: dict) -> str:
    """`positive` | `isolation` | `insufficient_evidence`."""
    if meta.get("negative_kind") == "insufficient_evidence":
        return "insufficient_evidence"
    if meta.get("case_type") == "leakage" or meta.get("expect_empty"):
        return "isolation"
    return "positive"


def score_case(
    case: dict,
    retrieved_ids: list[str],
    cited_ids: list[str],
    chunk_metas: list[dict],
    latency_ms: float | None = None,
) -> dict:
    """Score one eval case against the Gateway results.

    `retrieved_ids`/`cited_ids` are chunk ids in rank order; `chunk_metas` are
    the per-chunk metadata dicts (from `include_metadata=true`).
    """
    meta = case.get("metadata", {})
    relevant = case.get("relevant_chunk_ids", []) or []
    kind = classify_case(meta)
    returned = len(retrieved_ids)

    result: dict[str, Any] = {
        "question": case.get("question"),
        "kind": kind,
        "case_type": meta.get("case_type", "positive"),
        "product_scope": meta.get("product_scope"),
        "source_owner": meta.get("source_owner"),
        "lang": meta.get("lang"),
        "difficulty": meta.get("difficulty"),
        "returned": returned,
        "latency_ms": latency_ms,
    }

    if kind == "positive":
        # every returned chunk must stay within the case's tenant + be published
        required: dict[str, Any] = {"lifecycle_state": "published"}
        if meta.get("expected_tenant"):
            required["tenant_id"] = meta["expected_tenant"]
        result.update(
            recall_at_3=recall_at_k(retrieved_ids, relevant, 3),
            recall_at_5=recall_at_k(retrieved_ids, relevant, 5),
            recall_at_10=recall_at_k(retrieved_ids, relevant, 10),
            mrr=mrr(retrieved_ids, relevant),
            ndcg_at_10=ndcg_at_k(retrieved_ids, relevant, 10),
            citation_precision=citation_precision(cited_ids, relevant),
            filter_correctness=filter_correctness(chunk_metas, required),
        )
    else:
        # isolation + insufficient-evidence: success == returned nothing
        result["empty"] = returned == 0
    return result


def _avg(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return mean(present) if present else None


def _breakdown(positives: list[dict], dim: str) -> dict:
    out: dict[str, dict] = {}
    for key in sorted({p.get(dim) for p in positives if p.get(dim)}):
        subset = [p for p in positives if p.get(dim) == key]
        out[key] = {
            "n": len(subset),
            "recall_at_5": _avg([p.get("recall_at_5") for p in subset]),
            "mrr": _avg([p.get("mrr") for p in subset]),
        }
    return out


def aggregate(case_results: list[dict]) -> dict:
    """Summarize scored cases into the baseline report shape."""
    positives = [r for r in case_results if r["kind"] == "positive"]
    isolation = [r for r in case_results if r["kind"] == "isolation"]
    insufficient = [r for r in case_results if r["kind"] == "insufficient_evidence"]
    latencies = [r["latency_ms"] for r in case_results if r.get("latency_ms") is not None]

    insufficient_handling = mean(1.0 if r["empty"] else 0.0 for r in insufficient) if insufficient else None

    return {
        "n_cases": len(case_results),
        "n_positive": len(positives),
        "n_isolation": len(isolation),
        "n_insufficient_evidence": len(insufficient),
        "recall_at_3": _avg([p.get("recall_at_3") for p in positives]),
        "recall_at_5": _avg([p.get("recall_at_5") for p in positives]),
        "recall_at_5_easy": _avg([p.get("recall_at_5") for p in positives if p.get("difficulty") == "easy"]),
        "recall_at_10": _avg([p.get("recall_at_10") for p in positives]),
        "mrr": _avg([p.get("mrr") for p in positives]),
        "ndcg_at_10": _avg([p.get("ndcg_at_10") for p in positives]),
        "citation_precision": _avg([p.get("citation_precision") for p in positives]),
        "filter_correctness": _avg([p.get("filter_correctness") for p in positives]),
        "leakage_rate": leakage_rate([r["returned"] for r in isolation]),
        "insufficient_evidence_handling": insufficient_handling,
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
        "by_product_scope": _breakdown(positives, "product_scope"),
        "by_source_owner": _breakdown(positives, "source_owner"),
    }
