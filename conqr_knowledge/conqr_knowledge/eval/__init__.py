"""ConqrAI-side evaluation: the RAG quality KPI framework over Gateway results.

RAGFlow's own ``evaluation_service`` computes precision/recall/f1/hit_rate/mrr
only. This package adds the full KPI framework — ranking, context, citation,
grounded-answer, refusal, leakage/filter, metadata-quality, freshness,
performance, cost and robustness — plus targets/gates, breakdowns and md/json/csv
reports, all running over the Knowledge Gateway (the real product path).

Sprint-2 surface (``score_case`` / ``aggregate`` + the small re-exported metric
functions) is preserved unchanged; the full framework lives in ``score_case_full``
/ ``aggregate_full`` and the :mod:`conqr_knowledge.eval.metrics` library.
"""

from conqr_knowledge.eval.scorer import (
    aggregate,
    aggregate_full,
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
    score_case_full,
)

__all__ = [
    "aggregate",
    "aggregate_full",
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
    "score_case_full",
]
