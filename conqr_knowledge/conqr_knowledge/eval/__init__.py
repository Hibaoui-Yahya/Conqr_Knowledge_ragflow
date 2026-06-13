"""ConqrAI-side evaluation: the retrieval-quality metrics RAGFlow does not compute.

RAGFlow's `evaluation_service` computes precision/recall/f1/hit_rate/mrr only.
This module adds recall@k, nDCG@k, citation precision, filter correctness,
leakage rate, latency percentiles, and a per-case scorer + aggregator that run
over Gateway results (the real product path).
"""

from conqr_knowledge.eval.scorer import (
    aggregate,
    citation_precision,
    classify_case,
    dcg_at_k,
    filter_correctness,
    leakage_rate,
    mrr,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    score_case,
)

__all__ = [
    "aggregate",
    "citation_precision",
    "classify_case",
    "dcg_at_k",
    "filter_correctness",
    "leakage_rate",
    "mrr",
    "ndcg_at_k",
    "percentile",
    "precision_at_k",
    "recall_at_k",
    "score_case",
]
