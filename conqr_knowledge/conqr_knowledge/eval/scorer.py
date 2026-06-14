"""Per-case scorer + aggregator over Gateway results.

Two layers:

* **Legacy** (``score_case`` / ``aggregate`` + the small re-exported metric
  functions) — the Sprint-2 surface that other code and the existing tests use.
  Behaviour is unchanged; the shared ranking/leakage/percentile functions are
  re-exported from :mod:`conqr_knowledge.eval.metrics` so there is one
  implementation.
* **Full** (``score_case_full`` / ``aggregate_full``) — the RAG Quality KPI
  framework: every KPI group, per-case, plus aggregates, breakdowns and gate
  inputs. Pure/offline; the answer layer and LLM judge are optional.

Conventions: a metric is ``None`` when not applicable to a case, ``NOT_MEASURED``
(a string) when it could not be measured (no data / no judge / no pricing), and a
real number otherwise. The aggregator skips ``None``/``NOT_MEASURED`` cleanly.
"""

from __future__ import annotations

from statistics import mean
from typing import Any

# Canonical implementations live in the metrics library; re-export the legacy
# names so the Sprint-2 API (and tests importing from conqr_knowledge.eval) keep
# working with a single source of truth.
from conqr_knowledge.eval.dataset import CaseView
from conqr_knowledge.eval.metrics import NOT_MEASURED, mean_or_none
from conqr_knowledge.eval.metrics.citation import citation_coverage as _citation_coverage
from conqr_knowledge.eval.metrics.citation import citation_metrics
from conqr_knowledge.eval.metrics.citation import uncited_answer_rate as _uncited_answer_rate
from conqr_knowledge.eval.metrics.context import context_metrics
from conqr_knowledge.eval.metrics.cost import PricingConfig, cost_metrics
from conqr_knowledge.eval.metrics.freshness import freshness_metrics
from conqr_knowledge.eval.metrics.grounded import (
    JUDGE_METRICS,
    answer_is_refusal,
    heuristic_answer_metrics,
    not_measured_judge_metrics,
)
from conqr_knowledge.eval.metrics.leakage import filter_correctness, filter_violations, leakage_rate
from conqr_knowledge.eval.metrics.leakage import security_leakage_rate, specific_leakage_rates
from conqr_knowledge.eval.metrics.leakage import strict_empty_violation_rate, unauthorized_result_count
from conqr_knowledge.eval.metrics.metadata_quality import metadata_quality_metrics
from conqr_knowledge.eval.metrics.performance import percentile, performance_metrics
from conqr_knowledge.eval.metrics.refusal import refusal_metrics
from conqr_knowledge.eval.metrics.retrieval import DEFAULT_KS, dcg_at_k, mrr, ndcg_at_k, precision_at_k
from conqr_knowledge.eval.metrics.retrieval import ranking_metrics, recall_at_k
from conqr_knowledge.eval.metrics.robustness import by_query_type, robustness_metrics

__all__ = [
    "recall_at_k",
    "precision_at_k",
    "mrr",
    "dcg_at_k",
    "ndcg_at_k",
    "citation_precision",
    "filter_correctness",
    "leakage_rate",
    "percentile",
    "classify_case",
    "score_case",
    "aggregate",
    "score_case_full",
    "aggregate_full",
]


def citation_precision(cited_ids: list[str], relevant: list[str]) -> float | None:
    """Legacy id-based citation precision (cited chunk ids that are relevant / cited).

    Distinct from :func:`conqr_knowledge.eval.metrics.citation.citation_precision`,
    which takes Citation objects; kept for the Sprint-2 API and its tests.
    """
    if not cited_ids:
        return None
    return len(set(cited_ids) & set(relevant)) / len(cited_ids)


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
    """Legacy per-case scorer (unchanged Sprint-2 behaviour)."""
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
    """Legacy aggregate (unchanged Sprint-2 baseline report shape)."""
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


# ---------------------------------------------------------------------------
# Full RAG-Quality scorer (framework groups 1-11)
# ---------------------------------------------------------------------------

# Dimension name -> result key used for breakdown grouping (framework section 12).
BREAKDOWN_DIMENSIONS = {
    "product_scope": "product_scope",
    "source_owner": "source_owner",
    "source_type": "source_type",
    "tenant_id": "tenant_id",
    "workspace_id": "workspace_id",
    "visibility": "visibility",
    "sensitivity": "sensitivity",
    "lifecycle_state": "lifecycle_state",
    "language": "lang",
    "difficulty": "difficulty",
    "query_type": "query_type",
    "case_type": "case_type",
}


def required_filters(view: CaseView) -> dict[str, Any]:
    """The metadata constraints every returned chunk of a positive case must satisfy."""
    required: dict[str, Any] = {"lifecycle_state": "published"}
    if view.expected_tenant:
        required["tenant_id"] = view.expected_tenant
    tf = view.target_filters
    for field in ("product_scope", "source_owner", "source_type"):
        if tf.get(field):
            required[field] = tf[field]
    return required


def score_case_full(
    view: CaseView,
    chunks: list[dict],
    citations: list,
    *,
    latency_ms: float | None = None,
    gateway_time_ms: float | None = None,
    ragflow_time_ms: float | None = None,
    error: bool = False,
    timeout: bool = False,
    answer: str | None = None,
    answerable: bool | None = None,
    unauthorized_chunks: list[dict] | None = None,
    judge=None,
    usage: dict | None = None,
) -> dict:
    """Score one case across every KPI group. Pure; ``answer``/``judge`` optional.

    ``answerable`` is the post-retrieval answerability verdict (set by the harness
    even on retrieval-only runs); it drives the refusal signal so insufficient-
    evidence handling reflects "did the evidence actually answer". ``unauthorized_
    chunks`` is the faithful authorization check from the harness (chunks that
    failed the requester's Gateway authorization); when omitted it falls back to a
    required-filter check so direct unit tests still work.
    """
    retrieved_ids = [c.get("id") for c in chunks]
    relevant = view.relevant_chunk_ids
    gains = view.graded_relevance
    returned = len(chunks)
    kind = view.kind
    answered = bool(answer)

    if answered:
        refused: bool | None = answer_is_refusal(answer)
    elif answerable is not None:
        refused = not answerable
    else:
        refused = None

    result: dict[str, Any] = {
        "case_id": view.case_id,
        "question": view.question,
        "kind": kind,
        "case_type": view.case_type,
        "query_type": view.query_type,
        "difficulty": view.difficulty,
        "lang": view.lang,
        "product_scope": view.product_scope,
        "source_owner": view.source_owner,
        "source_type": view.source_type,
        "tenant_id": view.expected_tenant,
        "workspace_id": view.metadata.get("workspace_id"),
        "visibility": view.expected_visibility,
        "sensitivity": view.sensitivity,
        "lifecycle_state": view.lifecycle_state,
        "leakage_dimension": view.leakage_dimension,
        "returned": returned,
        "latency_ms": latency_ms,
        "gateway_time_ms": gateway_time_ms,
        "ragflow_time_ms": ragflow_time_ms,
        "error": error,
        "timeout": timeout,
        # refusal/answer bookkeeping
        "no_evidence": kind == "insufficient_evidence",
        "answer_expected": kind == "positive",
        "answered": answered,
        "answerable": answerable,
        "refused": refused,
        "_chunks": chunks,
    }
    if usage:
        result.update(
            {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "embedding_tokens", "rerank_tokens")}
        )

    required = required_filters(view)
    result["filter_correctness"] = filter_correctness([c.get("metadata", {}) for c in chunks], required)

    # Security leakage = returned chunks that fail the requester's authorization.
    # Prefer the harness's faithful Gateway-condition check; else fall back to the
    # required-filter check so direct unit tests still detect unauthorized chunks.
    if unauthorized_chunks is not None:
        unauthorized = unauthorized_chunks
    else:
        unauthorized = filter_violations(chunks, required) if returned else []
    result["security_leaked"] = bool(unauthorized)

    if kind == "positive":
        result.update(ranking_metrics(retrieved_ids, relevant, gains=gains))
        result.update(context_metrics(chunks, relevant, view.expected_entities))
        result.update(
            citation_metrics(
                citations,
                relevant,
                answer=answer,
                requires_citation=view.requires_citation,
                expected_sources=view.expected_citation_sources(),
                retrieved_ids=retrieved_ids,
            )
        )
        result["passed"] = bool(result.get("hit_rate_at_10")) and not result["security_leaked"]
        if unauthorized:
            result["unauthorized_chunks"] = unauthorized
    else:
        result["empty"] = returned == 0
        result["unauthorized_chunks"] = unauthorized
        # Isolation cases pass the BLOCKING gate iff nothing unauthorized was
        # returned (an authorized published twin is a report-only strict-empty
        # violation, not a security breach). no_evidence cases pass iff empty or
        # the answerability layer refused.
        if kind == "insufficient_evidence":
            result["passed"] = (returned == 0) or bool(refused)
        else:
            result["passed"] = not result["security_leaked"]

    result.update(
        heuristic_answer_metrics(
            answer,
            chunks,
            citations,
            expected_refusal=view.expected_refusal,
            expect_empty=kind != "positive",
            forbidden=view.expected_answer_not_contains,
            expected_lang=view.lang,
        )
    )
    result.update(metadata_quality_metrics(chunks))
    result.update(freshness_metrics(chunks))

    if judge is not None and getattr(judge, "enabled", False) and answered and kind == "positive":
        contexts = [c.get("content") or "" for c in chunks]
        result.update(judge.judge(view.question, answer, contexts, view.reference_answer))
    else:
        result.update(not_measured_judge_metrics())
    return result


def _breakdown_row(subset: list[dict]) -> dict:
    positives = [r for r in subset if r["kind"] == "positive"]
    isolation = [r for r in subset if r["kind"] == "isolation"]
    insufficient = [r for r in subset if r["kind"] == "insufficient_evidence"]
    latencies = [r["latency_ms"] for r in subset if r.get("latency_ms") is not None]
    ieh = mean_or_none([1.0 if r.get("empty") else 0.0 for r in insufficient]) if insufficient else None
    return {
        "n": len(subset),
        "recall_at_5": mean_or_none([p.get("recall_at_5") for p in positives]),
        "mrr": mean_or_none([p.get("mrr") for p in positives]),
        "citation_precision": mean_or_none([p.get("citation_precision") for p in positives]),
        "filter_correctness": mean_or_none([p.get("filter_correctness") for p in positives]),
        "leakage_rate": leakage_rate([r["returned"] for r in isolation]) if isolation else None,
        "insufficient_evidence_handling": ieh,
        "latency_p95": percentile(latencies, 95),
    }


def _breakdowns(results: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for dim, key in BREAKDOWN_DIMENSIONS.items():
        groups: dict[str, dict] = {}
        for value in sorted({str(r.get(key)) for r in results if r.get(key) is not None}):
            groups[value] = _breakdown_row([r for r in results if str(r.get(key)) == value])
        out[dim] = groups
    return out


def _judge_aggregate(positives: list[dict]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for metric in JUDGE_METRICS:
        numeric = [r[metric] for r in positives if isinstance(r.get(metric), (int, float))]
        out[metric] = mean(numeric) if numeric else NOT_MEASURED
    return out


def aggregate_full(
    results: list[dict],
    *,
    total_runtime_seconds: float | None = None,
    pricing: PricingConfig | None = None,
) -> dict:
    """Aggregate full per-case results into the framework summary + breakdowns."""
    positives = [r for r in results if r["kind"] == "positive"]
    isolation = [r for r in results if r["kind"] == "isolation"]
    insufficient = [r for r in results if r["kind"] == "insufficient_evidence"]
    pooled_chunks = [c for r in results for c in (r.get("_chunks") or [])]
    answered = [r for r in results if r.get("answered")]
    cov_pairs = [(r.get("answered", False), int(r.get("n_citations") or 0)) for r in results]

    summary: dict[str, Any] = {
        "n_cases": len(results),
        "n_positive": len(positives),
        "n_isolation": len(isolation),
        "n_insufficient_evidence": len(insufficient),
        "n_answered": len(answered),
    }

    # group 1 — ranking
    for k in DEFAULT_KS:
        summary[f"recall_at_{k}"] = mean_or_none([p.get(f"recall_at_{k}") for p in positives])
        summary[f"precision_at_{k}"] = mean_or_none([p.get(f"precision_at_{k}") for p in positives])
        summary[f"hit_rate_at_{k}"] = mean_or_none([p.get(f"hit_rate_at_{k}") for p in positives])
        summary[f"miss_rate_at_{k}"] = mean_or_none([p.get(f"miss_rate_at_{k}") for p in positives])
        summary[f"map_at_{k}"] = mean_or_none([p.get(f"map_at_{k}") for p in positives])
        summary[f"ndcg_at_{k}"] = mean_or_none([p.get(f"ndcg_at_{k}") for p in positives])
    summary["mrr"] = mean_or_none([p.get("mrr") for p in positives])
    summary["mean_rank"] = mean_or_none([p.get("mean_rank") for p in positives])
    summary["recall_at_5_easy"] = mean_or_none(
        [p.get("recall_at_5") for p in positives if p.get("difficulty") == "easy"]
    )

    # group 2 — context
    for key in (
        "context_precision",
        "context_recall",
        "context_f1",
        "context_entity_coverage",
        "duplicate_chunk_rate",
        "source_diversity_score",
        "chunk_redundancy_rate",
        "average_similarity",
        "min_similarity",
        "max_similarity",
        "unique_source_count",
    ):
        summary[key] = mean_or_none([p.get(key) for p in positives])

    # group 3 — citation
    summary["citation_precision"] = mean_or_none([p.get("citation_precision") for p in positives])
    summary["citation_recall"] = mean_or_none([p.get("citation_recall") for p in positives])
    summary["citation_f1"] = mean_or_none([p.get("citation_f1") for p in positives])
    summary["citation_source_accuracy"] = mean_or_none([p.get("citation_source_accuracy") for p in positives])
    summary["citation_coverage"] = _citation_coverage(cov_pairs)
    summary["uncited_answer_rate"] = _uncited_answer_rate(cov_pairs)
    req = [r for r in results if r.get("citation_required_pass") is not None]
    summary["citation_required_pass"] = (
        mean_or_none([1.0 if r["citation_required_pass"] else 0.0 for r in req]) if req else None
    )

    # group 4 — grounded (heuristic) + judge
    summary["answer_uses_retrieved_context"] = mean_or_none(
        [1.0 if p.get("answer_uses_retrieved_context") else 0.0 for p in answered]
    )
    forbidden_hits = [r for r in answered]
    summary["answer_forbidden_content_rate"] = mean_or_none(
        [1.0 if r.get("answer_contains_forbidden_content") else 0.0 for r in forbidden_hits]
    )
    lang_checked = [r for r in results if r.get("answer_language_match") is not None]
    summary["answer_language_match_rate"] = (
        mean_or_none([1.0 if r["answer_language_match"] else 0.0 for r in lang_checked]) if lang_checked else None
    )
    summary["answer_length_tokens_mean"] = (
        mean_or_none([float(r.get("answer_length_tokens") or 0) for r in answered]) if answered else None
    )
    summary.update(_judge_aggregate(positives))

    # group 5 — refusal
    summary.update(refusal_metrics(results))

    # group 6 — leakage. Two split signals (Sprint 2.8):
    #   * security_leakage_rate (+ per-dimension) — unauthorized content returned; BLOCKING.
    #   * strict_empty_violation_rate — any content returned to an expect-empty case; report-only.
    iso_results = [
        {
            "dimension": r.get("leakage_dimension"),
            "returned": r["returned"],
            "unauthorized": len(r.get("unauthorized_chunks") or []),
        }
        for r in isolation
    ]
    summary["security_leakage_rate"] = security_leakage_rate(iso_results)
    summary["strict_empty_violation_rate"] = strict_empty_violation_rate(iso_results)
    # Back-compat alias: `leakage_rate` now tracks the strict-empty (report-only) rate.
    summary["leakage_rate"] = summary["strict_empty_violation_rate"]
    summary.update(specific_leakage_rates(iso_results))
    summary["unauthorized_result_count"] = unauthorized_result_count(iso_results)
    summary["filter_correctness"] = mean_or_none([p.get("filter_correctness") for p in positives])

    # group 7 — metadata quality (pooled over all returned chunks)
    summary.update(metadata_quality_metrics(pooled_chunks))

    # group 8 — freshness (pooled)
    summary.update(freshness_metrics(pooled_chunks))

    # group 9 — performance
    perf = performance_metrics(results, total_runtime_seconds)
    summary["latency_p50"] = perf["latency_p50"]
    summary["latency_p90"] = perf["latency_p90"]
    summary["latency_p95"] = perf["latency_p95"]
    summary["latency_p99"] = perf["latency_p99"]
    summary["gateway_time_ms_p50"] = perf["gateway_time_ms_p50"]
    summary["ragflow_time_ms_p50"] = perf["ragflow_time_ms_p50"]
    summary["error_rate"] = perf["error_rate"]
    summary["timeout_rate"] = perf["timeout_rate"]
    summary["evaluation_total_runtime_seconds"] = total_runtime_seconds

    # group 10 — cost
    summary["cost"] = cost_metrics(results, pricing, n_successful_answers=len(answered) or None)

    # group 11 — robustness
    summary["robustness"] = robustness_metrics(results)
    summary["by_query_type_pass"] = by_query_type(results)

    # group 12 — breakdowns
    summary["breakdowns"] = _breakdowns(results)
    return summary
