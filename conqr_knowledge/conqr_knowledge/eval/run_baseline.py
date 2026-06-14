"""Baseline harness — run the ConqrAI eval set through the Knowledge Gateway.

Drives the *real product path*: per eval case it builds a ``Principal`` +
``RetrieveRequest``, calls the Gateway's ``retrieve()`` (which injects the
mandatory isolation filters and does the multi-scope visibility merge), scores
every KPI group and writes md/json/csv reports under
``reports/rag_quality/<run_id>/``.

Two layers, mirroring ``scorer``:

* the **legacy** ``run_baseline`` / ``render_markdown`` / ``gates_pass`` (Sprint-2
  surface, unchanged), and
* the **full** framework (``run_baseline_full`` + the extended CLI) producing the
  RAG Quality KPI reports and gate enforcement.

Offline runs use a fake client + controlled fixtures and the report is stamped
"OFFLINE FIXTURE — NOT LIVE". A live run requires a reachable Gateway + seeded
RAGFlow. No numbers are ever written unless a run actually executed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from conqr_knowledge.eval.answerability import AnswerabilityConfig, answerability_record, is_answerable
from conqr_knowledge.eval.dataset import dataset_summary as build_dataset_summary
from conqr_knowledge.eval.dataset import iter_views, load_dataset, load_dataset_meta, validate_dataset
from conqr_knowledge.eval.llm_judge import get_judge
from conqr_knowledge.eval.metrics.cost import PricingConfig
from conqr_knowledge.eval.metrics.performance import percentile
from conqr_knowledge.eval.report import build_json, render_csv
from conqr_knowledge.eval.report import render_markdown as render_full_markdown
from conqr_knowledge.eval.scorer import aggregate, aggregate_full, classify_case, score_case, score_case_full
from conqr_knowledge.eval.targets import blocking_failures, evaluate_gates
from conqr_knowledge.eval.targets import gates_pass as gates_pass_full
from conqr_knowledge.eval.targets import load_targets
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.filters import build_query_conditions, chunk_satisfies_conditions
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient
from conqr_knowledge.gateway.reranker import (
    CachingReranker,
    NoopReranker,
    RerankerConfig,
    get_reranker,
    warmup_reranker,
)
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import ProductScope, Sensitivity, SourceOwner, SourceType

DEFAULT_EVAL_USER = "eval_user"
DEFAULT_EVAL_TEAM = "eval_team"
DEFAULT_EVAL_WS = "eval_ws"

# Legacy blocking gates (Sprint-2). The full framework uses targets.py.
TARGETS = {
    "leakage_rate": ("== 0", lambda v: v == 0.0),
    "filter_correctness": ("== 1.0", lambda v: v is not None and v >= 1.0),
    "insufficient_evidence_handling": (">= 0.90", lambda v: v is None or v >= 0.90),
    "recall_at_5": (">= 0.75", lambda v: v is None or v >= 0.75),
    "recall_at_5_easy": (">= 0.90", lambda v: v is None or v >= 0.90),
    "mrr": (">= 0.70", lambda v: v is None or v >= 0.70),
    "citation_precision": (">= 0.80", lambda v: v is None or v >= 0.80),
}
BLOCKING = ("leakage_rate", "filter_correctness")


def principal_for_case(
    case: dict,
    *,
    eval_user: str = DEFAULT_EVAL_USER,
    eval_team: str = DEFAULT_EVAL_TEAM,
    eval_ws: str = DEFAULT_EVAL_WS,
) -> Principal:
    meta = case.get("metadata", {})
    qf = meta.get("query_filters") or {}
    kind = classify_case(meta)
    tenant = qf.get("tenant_id") or meta.get("expected_tenant") or "tenant_demo"

    clr = qf.get("requester_clearance")
    if clr:
        clearance = Sensitivity(clr)
    else:
        clearance = Sensitivity.restricted if kind == "positive" else Sensitivity.internal

    team = qf.get("requester_team") or (eval_team if kind == "positive" else None)
    workspace = qf.get("requester_workspace") or (eval_ws if kind == "positive" else None)

    return Principal(
        tenant_id=tenant,
        user_id=eval_user,
        role="admin",
        team=team,
        workspace_id=workspace,
        clearance=clearance,
    )


def request_for_case(
    case: dict,
    *,
    top_k: int = 10,
    similarity_threshold: float | None = None,
    vector_similarity_weight: float | None = None,
    reranker: str | None = None,
) -> RetrieveRequest:
    meta = case.get("metadata", {})
    qf = meta.get("query_filters") or {}
    kwargs: dict = {"question": case.get("question", ""), "top_k": top_k}
    if qf.get("product_scope"):
        kwargs["product_scope"] = [ProductScope(qf["product_scope"])]
    if qf.get("source_owner"):
        kwargs["source_owner"] = [SourceOwner(qf["source_owner"])]
    if qf.get("source_type"):
        kwargs["source_type"] = [SourceType(qf["source_type"])]
    if similarity_threshold is not None:
        kwargs["similarity_threshold"] = similarity_threshold
    if vector_similarity_weight is not None:
        kwargs["vector_similarity_weight"] = vector_similarity_weight
    if reranker:
        kwargs["reranker"] = reranker
    return RetrieveRequest(**kwargs)


# --------------------------------------------------------------------------
# Legacy path (Sprint-2; unchanged behaviour)
# --------------------------------------------------------------------------


def run_baseline(
    cases: list[dict],
    gateway_retrieve: Callable[[Principal, RetrieveRequest], object],
    *,
    clock: Callable[[], float] = time.perf_counter,
    top_k: int = 10,
    eval_user: str = DEFAULT_EVAL_USER,
    eval_team: str = DEFAULT_EVAL_TEAM,
    eval_ws: str = DEFAULT_EVAL_WS,
) -> tuple[dict, list[dict]]:
    """Score every case via the Gateway. Returns (summary, per_case_results)."""
    results: list[dict] = []
    for case in cases:
        principal = principal_for_case(case, eval_user=eval_user, eval_team=eval_team, eval_ws=eval_ws)
        req = request_for_case(case, top_k=top_k)
        t0 = clock()
        resp = gateway_retrieve(principal, req)
        latency_ms = (clock() - t0) * 1000.0
        retrieved_ids = [c.get("id") for c in resp.chunks]
        cited_ids = [c.chunk_id for c in resp.citations]
        chunk_metas = [c.get("metadata", {}) for c in resp.chunks]
        results.append(score_case(case, retrieved_ids, cited_ids, chunk_metas, latency_ms))
    return aggregate(results), results


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def render_markdown(summary: dict, *, meta: dict | None = None) -> str:
    meta = meta or {}
    lines = ["# ConqrAI Retrieval Baseline Report (measured)", ""]
    lines.append(f"- Date: {meta.get('date', '')}")
    lines.append(f"- RAGFlow base_url: {meta.get('base_url', '')}")
    lines.append(f"- Embedding model: {meta.get('embedding_model', '')}")
    lines.append(
        f"- Dataset cases: {summary['n_cases']} "
        f"({summary['n_positive']} positive, {summary['n_isolation']} isolation, "
        f"{summary['n_insufficient_evidence']} insufficient-evidence)"
    )
    lines += ["", "## Metrics vs targets", "", "| Metric | Value | Target | Pass |", "|---|---|---|---|"]
    for key, (target_str, check) in TARGETS.items():
        value = summary.get(key)
        passed = check(value)
        flag = "✅" if passed else "❌"
        if value is None and key not in BLOCKING:
            flag = "—"
        lines.append(f"| {key} | {_fmt(value)} | {target_str} | {flag} |")
    lines += [
        "",
        f"- nDCG@10: {_fmt(summary.get('ndcg_at_10'))} | recall@3: {_fmt(summary.get('recall_at_3'))} | "
        f"recall@10: {_fmt(summary.get('recall_at_10'))}",
        f"- latency p50/p95 (ms): {_fmt(summary.get('latency_p50_ms'))} / {_fmt(summary.get('latency_p95_ms'))}",
    ]
    lines += ["", "## Per product_scope", "", "| product_scope | n | recall@5 | mrr |", "|---|---|---|---|"]
    for scope, row in sorted(summary.get("by_product_scope", {}).items()):
        lines.append(f"| {scope} | {row['n']} | {_fmt(row['recall_at_5'])} | {_fmt(row['mrr'])} |")
    lines += ["", "## Per source_owner", "", "| source_owner | n | recall@5 | mrr |", "|---|---|---|---|"]
    for owner, row in sorted(summary.get("by_source_owner", {}).items()):
        lines.append(f"| {owner} | {row['n']} | {_fmt(row['recall_at_5'])} | {_fmt(row['mrr'])} |")
    return "\n".join(lines) + "\n"


def gates_pass(summary: dict) -> bool:
    return all(TARGETS[g][1](summary.get(g)) for g in BLOCKING)


# --------------------------------------------------------------------------
# Full RAG-Quality path
# --------------------------------------------------------------------------


def _is_timeout(exc: Exception) -> bool:
    try:
        import httpx

        return isinstance(exc, httpx.TimeoutException)
    except ImportError:  # pragma: no cover - httpx always present in dev
        return "timeout" in str(exc).lower()


def unauthorized_returned_chunks(principal: Principal, req: RetrieveRequest, chunks: list[dict]) -> list[dict]:
    """Independently verify every returned chunk was authorized for the principal.

    Rebuilds the exact per-scope authorization the Gateway would have permitted
    (``build_query_conditions``) and flags any returned chunk that satisfies none
    of them. This is the faithful basis for the security-leakage metric — a
    defense-in-depth check on top of the Gateway's own filtering. Chunks with no
    resolved metadata are skipped (cannot verify; the engine already filtered).
    """
    condition_sets = build_query_conditions(principal, req)
    out: list[dict] = []
    for c in chunks:
        meta = c.get("metadata") or {}
        if not meta:
            continue
        if not chunk_satisfies_conditions(meta, condition_sets):
            out.append({"chunk_id": c.get("id"), "failed_fields": ["authorization"], "metadata": meta})
    return out


def run_baseline_full(
    cases: list[dict],
    gateway_retrieve: Callable[[Principal, RetrieveRequest], object],
    *,
    clock: Callable[[], float] = time.perf_counter,
    top_k: int = 10,
    similarity_threshold: float | None = None,
    vector_similarity_weight: float | None = None,
    reranker: str | None = None,
    judge=None,
    pricing: PricingConfig | None = None,
    answer_fn: Callable[[dict, object], tuple[str | None, dict | None]] | None = None,
    enable_answerability: bool = True,
    answerability_config: AnswerabilityConfig | None = None,
    concurrency: int = 1,
    eval_user: str = DEFAULT_EVAL_USER,
    eval_team: str = DEFAULT_EVAL_TEAM,
    eval_ws: str = DEFAULT_EVAL_WS,
) -> tuple[dict, list[dict]]:
    """Score every case across all KPI groups. Returns (full_summary, per_case_results).

    ``answer_fn(case, chunks) -> (answer, usage)`` is an optional hook for an
    answer layer; without it the run is retrieval-only and answer/judge/cost KPIs
    are reported as not-applicable / not-measured rather than invented.

    Two post-retrieval checks run per case regardless of the answer layer:
    a faithful authorization check (drives the security-leakage gate) and, when
    ``enable_answerability``, a heuristic answerability verdict (drives the
    insufficient-evidence / refusal KPI).

    ``concurrency`` > 1 runs cases on a bounded thread pool (the reranker/RAGFlow
    calls are I/O-bound) while preserving per-case ordering in the returned list.
    The default (1) is the unchanged serial path — deterministic clocks/tests rely
    on it.
    """
    views = list(iter_views(cases))

    def score_one(idx: int) -> dict:
        case, view = cases[idx], views[idx]
        principal = principal_for_case(case, eval_user=eval_user, eval_team=eval_team, eval_ws=eval_ws)
        req = request_for_case(
            case,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            vector_similarity_weight=vector_similarity_weight,
            reranker=reranker,
        )
        error = timeout = False
        chunks: list[dict] = []
        citations: list = []
        reranker_status: dict | None = None
        t0 = clock()
        try:
            resp = gateway_retrieve(principal, req)
            chunks = list(resp.chunks)
            citations = list(resp.citations)
            reranker_status = getattr(resp, "reranker", None)
        except Exception as exc:  # noqa: BLE001 - a failed case is data, not a crash
            error = True
            timeout = _is_timeout(exc)
        latency_ms = (clock() - t0) * 1000.0

        answer, usage = (None, None)
        if answer_fn is not None and not error:
            answer, usage = answer_fn(case, chunks)

        unauthorized = [] if error else unauthorized_returned_chunks(principal, req, chunks)

        verdict = None
        answerable = None
        if enable_answerability and not error:
            verdict = is_answerable(
                view.question, chunks, expected_entities=view.expected_entities, config=answerability_config
            )
            answerable = verdict.answerable

        scored = score_case_full(
            view,
            chunks,
            citations,
            latency_ms=latency_ms,
            gateway_time_ms=latency_ms,
            error=error,
            timeout=timeout,
            answer=answer,
            answerable=answerable,
            unauthorized_chunks=unauthorized,
            judge=judge,
            usage=usage,
        )
        if verdict is not None:
            scored.update(answerability_record(verdict))
        if reranker_status is not None:
            scored.update(reranker_status)
        return scored

    t_start = clock()
    if concurrency and concurrency > 1:
        from concurrent.futures import ThreadPoolExecutor

        results: list[dict] = [None] * len(cases)  # type: ignore[list-item]
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(score_one, i): i for i in range(len(cases))}
            for fut in futures:
                idx = futures[fut]
                results[idx] = fut.result()  # preserves per-case ordering
    else:
        results = [score_one(i) for i in range(len(cases))]
    total_runtime = clock() - t_start
    summary = aggregate_full(results, total_runtime_seconds=total_runtime, pricing=pricing)
    return summary, results


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _build_registry(args, cases: list[dict]) -> TenantRegistry:
    if args.tenants_file:
        with open(args.tenants_file, encoding="utf-8") as fh:
            return TenantRegistry.from_mapping(json.load(fh))
    target = RagflowTarget(
        base_url=args.base_url, api_token=args.api_token, dataset_ids=[d for d in args.dataset_ids.split(",") if d]
    )
    tenants = set()
    for c in cases:
        m = c.get("metadata", {})
        tenants.add((m.get("query_filters") or {}).get("tenant_id") or m.get("expected_tenant") or "tenant_demo")
    return TenantRegistry({t: target for t in tenants})


def build_reranker_config(args, env: dict | None = None) -> RerankerConfig | None:
    """Build the Gateway reranker config from CLI flags with env fallback.

    Precedence: CLI flag > ``CK_GATEWAY_RERANKER_*`` env > default. For
    ``provider=deepinfra`` the token falls back to ``DEEPINFRA_TOKEN``. Returns
    ``None`` (no reranking) unless both an endpoint and a model are resolved.
    """
    env = env if env is not None else os.environ
    endpoint = args.gateway_reranker_endpoint or env.get("CK_GATEWAY_RERANKER_ENDPOINT", "")
    model = args.gateway_reranker_model or env.get("CK_GATEWAY_RERANKER_MODEL", "")
    if not (endpoint and model):
        return None
    provider = args.gateway_reranker_provider or env.get("CK_GATEWAY_RERANKER_PROVIDER") or "external"
    if provider == "deepinfra":
        api_key = args.gateway_reranker_api_key or env.get("DEEPINFRA_TOKEN") or env.get("CK_GATEWAY_RERANKER_API_KEY")
    else:
        api_key = args.gateway_reranker_api_key or env.get("CK_GATEWAY_RERANKER_API_KEY")
    top_n = args.gateway_reranker_top_n or (int(env["CK_GATEWAY_RERANKER_TOP_N"]) if env.get("CK_GATEWAY_RERANKER_TOP_N") else None)
    timeout_ms = args.gateway_reranker_timeout_ms or (
        int(env["CK_GATEWAY_RERANKER_TIMEOUT_MS"]) if env.get("CK_GATEWAY_RERANKER_TIMEOUT_MS") else 8000
    )
    fail_open = env.get("CK_GATEWAY_RERANKER_FAIL_OPEN", "true").lower() != "false"
    return RerankerConfig(
        provider=provider,
        endpoint=endpoint,
        model=model,
        api_key=api_key or None,
        top_n=top_n,
        timeout=timeout_ms / 1000.0,
        fail_open=fail_open,
    )


def _gateway_reranker_meta(args) -> dict | None:
    """Reranker config for the run-metadata block — provider/model/endpoint/top_n/timeout.

    Never includes the API token.
    """
    cfg = build_reranker_config(args)
    if cfg is None:
        return None
    return {
        "provider": cfg.provider,
        "model": cfg.model,
        "endpoint": cfg.endpoint,
        "top_n": cfg.top_n,
        "timeout_ms": int(cfg.timeout * 1000),
        "fail_open": cfg.fail_open,
        "token_present": bool(cfg.api_key),
    }


def reranker_run_summary(results: list[dict]) -> dict:
    """Cost & safety aggregates over the reranker fields recorded per case."""
    statuses = [r.get("reranker_status") for r in results if r.get("reranker_status")]
    n = len(statuses)
    success = sum(1 for s in statuses if s == "success")
    fallback = sum(1 for s in statuses if s == "fallback")
    timeout = sum(
        1 for r in results if r.get("reranker_status") == "fallback" and "timeout" in (r.get("reranker_error") or "").lower()
    )
    cache_hits = sum(1 for r in results if r.get("reranker_cache_hit"))
    toks = [r.get("reranker_input_tokens") for r in results if isinstance(r.get("reranker_input_tokens"), (int, float))]
    costs = [r.get("reranker_cost") for r in results if isinstance(r.get("reranker_cost"), (int, float))]
    lat = [r.get("reranker_latency_ms") for r in results if r.get("reranker_latency_ms") is not None]
    total_cost = sum(costs) if costs else None
    return {
        "cases_with_reranker": n,
        "success": success,
        "fallback": fallback,
        "timeout": timeout,
        "cache_hits": cache_hits,
        "fallback_rate": (fallback / n) if n else None,
        "total_input_tokens": sum(toks) if toks else None,
        "total_cost": total_cost,
        "avg_cost_per_case": (total_cost / n) if (total_cost is not None and n) else None,
        "latency_p50_ms": percentile(lat, 50),
        "latency_p95_ms": percentile(lat, 95),
        "request_ids": [r.get("reranker_request_id") for r in results if r.get("reranker_request_id")][:5],
    }


def _cmp_fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _delta(before, after) -> str:
    if not isinstance(before, (int, float)) or not isinstance(after, (int, float)):
        return ""
    d = after - before
    sign = "+" if d >= 0 else ""
    return f"{sign}{d:.3f}"


def reranker_comparison_table(no_rr: dict, with_rr: dict, results_with: list[dict]) -> str:
    """Markdown before/after table for --compare-reranker (no reranker vs reranker)."""
    rr_lat = [r.get("reranker_latency_ms") for r in results_with if r.get("reranker_latency_ms") is not None]
    rr_cost = [r.get("reranker_cost") for r in results_with if isinstance(r.get("reranker_cost"), (int, float))]
    used = sum(1 for r in results_with if r.get("reranker_used"))
    fb = sum(1 for r in results_with if r.get("reranker_status") == "fallback")
    provider = next((r.get("reranker_provider") for r in results_with if r.get("reranker_provider")), "")
    model = next((r.get("reranker_model") for r in results_with if r.get("reranker_model")), "")
    rows = [
        ("Recall@5", "recall_at_5"),
        ("MRR", "mrr"),
        ("nDCG@10", "ndcg_at_10"),
        ("Citation precision", "citation_precision"),
        ("Insufficient-evidence handling", "insufficient_evidence_handling"),
        ("security_leakage_rate", "security_leakage_rate"),
        ("filter_correctness", "filter_correctness"),
        ("Latency p50 (ms)", "latency_p50"),
        ("Latency p95 (ms)", "latency_p95"),
    ]
    lines = [
        "## Reranker comparison (no reranker vs DeepInfra)",
        "",
        f"- Reranker: provider=`{provider}` model=`{model}` | cases reranked (used)={used} | fallback={fb}",
        "",
        "| Metric | No reranker | With reranker | Delta |",
        "|---|---|---|---|",
    ]
    for label, key in rows:
        b, a = no_rr.get(key), with_rr.get(key)
        lines.append(f"| {label} | {_cmp_fmt(b)} | {_cmp_fmt(a)} | {_delta(b, a)} |")
    summ = reranker_run_summary(results_with)
    lines += [
        f"| Reranker latency p50 (ms) | — | {_cmp_fmt(percentile(rr_lat, 50))} | |",
        f"| Reranker latency p95 (ms) | — | {_cmp_fmt(percentile(rr_lat, 95))} | |",
        f"| Reranker total cost | — | {_cmp_fmt(sum(rr_cost) if rr_cost else None)} | |",
        f"| Reranker avg cost/case | — | {_cmp_fmt(summ['avg_cost_per_case'])} | |",
        f"| Reranker total input tokens | — | {_cmp_fmt(summ['total_input_tokens'])} | |",
        f"| Reranker fallback rate | — | {_cmp_fmt(summ['fallback_rate'])} | |",
        f"| Reranker timeouts / cache hits | — | {summ['timeout']} / {summ['cache_hits']} | |",
        "",
    ]
    return "\n".join(lines) + "\n"


def filter_cases(cases: list[dict], args) -> list[dict]:
    """Apply --case-id / --case-type / --product-scope / --source-owner / --limit."""
    views = list(iter_views(cases))
    selected = []
    for view, case in zip(views, cases):
        if args.case_id and view.case_id != args.case_id:
            continue
        if args.case_type and view.case_type != args.case_type:
            continue
        if args.product_scope and view.product_scope != args.product_scope:
            continue
        if args.source_owner and view.source_owner != args.source_owner:
            continue
        selected.append(case)
    if args.limit is not None:
        selected = selected[: args.limit]
    return selected


def _load_json(path: str | None) -> dict | None:
    if not path:
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build_run_meta(args, dataset_meta: dict, *, mode: str, run_id: str, timestamp: str, judge) -> dict:
    return {
        "run_id": run_id,
        "run_name": args.run_name or "",
        "mode": mode,
        "timestamp": timestamp,
        "base_url": args.base_url or "(fixture)",
        "provider": args.llm_judge_provider or "",
        "chat_model": args.llm_judge_model or "",
        "embedding_model": "",
        "reranker": args.reranker or "",
        "dataset_path": args.dataset,
        "dataset_version": dataset_meta.get("name", ""),
        "judge": "enabled" if getattr(judge, "enabled", False) else "not_measured",
        "retrieval_config": {
            "top_k": args.top_k,
            "page_size": args.page_size or args.top_k,
            "similarity_threshold": args.similarity_threshold,
            "vector_similarity_weight": args.vector_similarity_weight,
            "reranker": args.reranker or None,
            "gateway_reranker": _gateway_reranker_meta(args),
            "compare_reranker": bool(args.compare_reranker),
            "answerability": not args.no_answerability,
        },
    }


def _report_paths(args, run_id: str) -> tuple[Path, dict[str, Path]]:
    out_dir = Path(args.output_dir) if args.output_dir else Path("reports") / "rag_quality" / run_id
    paths = {
        "md": Path(args.report_md) if args.report_md else out_dir / "report.md",
        "json": Path(args.report_json) if args.report_json else out_dir / "report.json",
        "csv": Path(args.report_csv) if args.report_csv else out_dir / "report.csv",
    }
    return out_dir, paths


def _add_args(p: argparse.ArgumentParser) -> None:
    default_dataset = (
        Path(__file__).resolve().parents[2].parent
        / "ragflow"
        / "test"
        / "data"
        / "conqrai_eval"
        / "conqrai_retrieval_eval.json"
    )
    p.add_argument("--base-url", default="", help="RAGFlow base URL (single-target mode)")
    p.add_argument("--api-token", default="", help="RAGFlow API token (single-target mode)")
    p.add_argument("--dataset-ids", default="", help="comma-separated KB ids (single-target mode)")
    p.add_argument("--eval-json", "--dataset", dest="dataset", default=str(default_dataset), help="eval dataset JSON")
    p.add_argument("--output-dir", default="", help="report output dir (default reports/rag_quality/<run_id>/)")
    p.add_argument("--report-md", default="")
    p.add_argument("--report-json", default="")
    p.add_argument("--report-csv", default="")
    p.add_argument("--report", default="", help="legacy: single markdown report path")
    p.add_argument("--targets-file", default="", help="JSON overrides for target thresholds")
    p.add_argument("--pricing-file", default="", help="JSON pricing config (enables cost KPIs)")
    p.add_argument("--tenant-file", "--tenants-file", dest="tenants_file", default="", help="JSON tenant->target map")
    p.add_argument("--fail-on-gates", action="store_true", help="exit non-zero if a blocking gate fails")
    p.add_argument("--no-llm-judge", action="store_true", help="disable the optional LLM judge")
    p.add_argument("--llm-judge-provider", default="", help="e.g. mistral | openai")
    p.add_argument("--llm-judge-model", default="", help="judge model id")
    p.add_argument("--similarity-threshold", type=float, default=None)
    p.add_argument("--top-k", type=int, default=10)
    p.add_argument("--page-size", type=int, default=None)
    p.add_argument("--vector-similarity-weight", type=float, default=None)
    p.add_argument("--reranker", default="", help="RAGFlow (server-side) rerank model id / rerank_id")
    # optional Gateway-side reranker (provider-agnostic HTTP endpoint). CLI flags
    # override CK_GATEWAY_RERANKER_* env vars (+ DEEPINFRA_TOKEN for provider=deepinfra).
    p.add_argument("--gateway-reranker-endpoint", default="", help="HTTP rerank endpoint URL (Gateway-side reranker)")
    p.add_argument("--gateway-reranker-model", default="", help="rerank model id for the Gateway reranker")
    p.add_argument("--gateway-reranker-provider", default="", help="deepinfra|cohere|jina|tei|external")
    p.add_argument("--gateway-reranker-api-key", default="", help="bearer token (else DEEPINFRA_TOKEN / env)")
    p.add_argument("--gateway-reranker-top-n", type=int, default=None, help="candidates to rerank (default all)")
    p.add_argument("--gateway-reranker-timeout-ms", type=int, default=None, help="rerank HTTP timeout in ms (default 8000)")
    p.add_argument(
        "--compare-reranker",
        action="store_true",
        help="run twice (no reranker vs reranker) and emit a before/after comparison table",
    )
    p.add_argument(
        "--reranker-warmup",
        action="store_true",
        help="send one synthetic warm-up call to the reranker before the baseline (cold-start)",
    )
    p.add_argument(
        "--reranker-concurrency",
        type=int,
        default=1,
        help="bounded parallel reranker-enabled cases (default 1; recommended live 3; safety cap 5)",
    )
    p.add_argument(
        "--reranker-concurrency-force",
        action="store_true",
        help="lift the concurrency safety cap of 5 (use with care)",
    )
    p.add_argument("--no-reranker-cache", action="store_true", help="disable the per-output-dir reranker score cache")
    # answerability / insufficient-evidence layer (on by default)
    p.add_argument("--no-answerability", action="store_true", help="disable the post-retrieval answerability check")
    p.add_argument(
        "--answerability-min-overlap",
        type=float,
        default=None,
        help="min distinctive-question-term overlap to consider a case answerable (default 0.34)",
    )
    p.add_argument("--run-name", default="")
    p.add_argument("--dry-run", action="store_true", help="validate dataset + config without calling the Gateway")
    p.add_argument("--limit", type=int, default=None, help="run only the first N cases")
    p.add_argument("--case-id", default="", help="run a single case id (debugging)")
    p.add_argument("--case-type", default="", help="filter by case_type (positive|leakage|no_evidence|robustness)")
    p.add_argument("--product-scope", default="", help="filter by product_scope")
    p.add_argument("--source-owner", default="", help="filter by source_owner")
    p.add_argument("--overwrite", action="store_true", help="allow overwriting existing reports")
    p.add_argument("--legacy", action="store_true", help="emit the Sprint-2 (legacy) report instead of the full one")


def main(argv: list[str] | None = None) -> int:
    # Console may be cp1252 (Windows) — never let a non-ASCII char in a report/table
    # crash the run after the expensive Gateway/reranker work has completed.
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001 - older/odd streams: best-effort
            pass

    p = argparse.ArgumentParser(description="Run the ConqrAI RAG Quality baseline through the Knowledge Gateway.")
    _add_args(p)
    args = p.parse_args(argv)

    # ---- dry-run: validate dataset + config, never touch the Gateway ----
    if args.dry_run:
        cases = filter_cases(load_dataset(args.dataset), args)
        issues = validate_dataset(cases)
        errors = [i for i in issues if i["severity"] == "error"]
        warnings = [i for i in issues if i["severity"] == "warning"]
        summ = build_dataset_summary(cases)
        print(f"[dry-run] dataset={args.dataset}")
        print(f"[dry-run] cases={len(cases)} errors={len(errors)} warnings={len(warnings)}")
        print(f"[dry-run] by_case_type={json.dumps(summ['by_case_type'])}")
        for it in issues:
            print(f"  [{it['severity']}] {it['case_id']}.{it['field']}: {it['message']}")
        if args.output_dir:
            out = Path(args.output_dir)
            out.mkdir(parents=True, exist_ok=True)
            (out / "dataset_validation.json").write_text(
                json.dumps({"summary": summ, "issues": issues}, indent=2), encoding="utf-8"
            )
            print(f"[dry-run] wrote {out / 'dataset_validation.json'}")
        return 0 if not errors else 2

    # ---- live/offline run: a Gateway target is required ----
    if not args.tenants_file and not (args.base_url and args.api_token and args.dataset_ids):
        p.error("provide --tenant-file OR (--base-url and --api-token and --dataset-ids), or use --dry-run")

    cases = filter_cases(load_dataset(args.dataset), args)
    dataset_meta = load_dataset_meta(args.dataset)
    registry = _build_registry(args, cases)
    client = HttpRagflowClient()
    judge = get_judge(
        enabled=not args.no_llm_judge,
        provider=args.llm_judge_provider or None,
        model=args.llm_judge_model or None,
    )
    pricing = PricingConfig.from_mapping(_load_json(args.pricing_file))
    targets = load_targets(_load_json(args.targets_file))

    # Run id + output dir computed early so the reranker score cache can live under it.
    # (Directories are created on first write — by the cache wrapper and the report block.)
    timestamp = datetime.now(timezone.utc).isoformat()
    run_id = args.run_name or f"run-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out_dir, paths = _report_paths(args, run_id)

    # Optional Gateway-side reranker (no-op unless an endpoint + model are resolved).
    reranker_config = build_reranker_config(args)
    raw_reranker = get_reranker(reranker_config)
    reranker_active = not isinstance(raw_reranker, NoopReranker)

    # Per-output-dir score cache (default ON for a real reranker; --no-reranker-cache disables).
    if reranker_active and not args.no_reranker_cache:
        gateway_reranker = CachingReranker(
            raw_reranker, out_dir / "reranker_cache.jsonl", reranker_config.model if reranker_config else None
        )
    else:
        gateway_reranker = raw_reranker

    # Bounded concurrency — applied ONLY to reranker-enabled runs; safety cap 5 unless forced.
    requested_concurrency = max(1, args.reranker_concurrency)
    if not reranker_active:
        effective_concurrency = 1
    elif args.reranker_concurrency_force:
        effective_concurrency = requested_concurrency
    else:
        effective_concurrency = min(requested_concurrency, 5)
        if requested_concurrency > 5:
            print(
                f"[warn] --reranker-concurrency {requested_concurrency} clamped to safety cap 5 "
                "(pass --reranker-concurrency-force to override)"
            )

    # One-time warm-up against the RAW reranker (bypasses cache so it actually loads the model).
    warmup_meta = None
    if args.reranker_warmup and reranker_active:
        wo = warmup_reranker(raw_reranker)
        warmup_meta = {
            "status": wo.status, "used": wo.used, "latency_ms": wo.latency_ms,
            "error": wo.error, "request_id": wo.request_id,
        }
        print(f"[reranker warmup] status={wo.status} used={wo.used} latency_ms={wo.latency_ms} error={wo.error}")

    def make_gateway_retrieve(reranker_obj):
        # fresh per-run metadata cache: enrich each dataset's docs once, not per query.
        cache: dict[str, dict] = {}

        def gateway_retrieve(principal: Principal, req: RetrieveRequest):
            return retrieve(
                principal,
                req,
                client=client,
                target=registry.get(principal.tenant_id),
                reranker=reranker_obj,
                doc_meta_cache=cache,
            )

        return gateway_retrieve

    # legacy single-report mode (Sprint-2)
    if args.legacy:
        summary, _ = run_baseline(cases, make_gateway_retrieve(gateway_reranker), top_k=args.top_k)
        report = render_markdown(summary)
        if args.report:
            Path(args.report).write_text(report, encoding="utf-8")
            print(f"Wrote {args.report}")
        else:
            print(report)
        ok = gates_pass(summary)
        print(f"Blocking gates: {'PASS' if ok else 'FAIL'}")
        return 0 if ok or not args.fail_on_gates else 1

    answerability_config = (
        AnswerabilityConfig(min_evidence_overlap=args.answerability_min_overlap)
        if args.answerability_min_overlap is not None
        else None
    )

    def _run(reranker_obj, concurrency):
        return run_baseline_full(
            cases,
            make_gateway_retrieve(reranker_obj),
            top_k=args.top_k,
            similarity_threshold=args.similarity_threshold,
            vector_similarity_weight=args.vector_similarity_weight,
            reranker=args.reranker or None,
            judge=judge,
            pricing=pricing,
            enable_answerability=not args.no_answerability,
            answerability_config=answerability_config,
            concurrency=concurrency,
        )

    comparison_md: str | None = None
    if args.compare_reranker:
        # Run A: no reranker (baseline similarity order, serial). Run B: the configured reranker.
        summary_a, _results_a = _run(NoopReranker(), 1)
        summary_b, results_b = _run(gateway_reranker, effective_concurrency)
        comparison_md = reranker_comparison_table(summary_a, summary_b, results_b)
        # the reranked run (B) is the primary, gated report (printed after files are written)
        summary, results = summary_b, results_b
    else:
        summary, results = _run(gateway_reranker, effective_concurrency)

    # Cost & safety aggregates for the reranker (report-only observability).
    summary["reranker_summary"] = reranker_run_summary(results)

    run_meta = build_run_meta(args, dataset_meta, mode="live", run_id=run_id, timestamp=timestamp, judge=judge)
    if warmup_meta is not None:
        run_meta["reranker_warmup"] = warmup_meta
    run_meta["reranker_concurrency"] = effective_concurrency
    gate_results = evaluate_gates(summary, targets)
    ds_summary = build_dataset_summary(cases)

    existing = [pth for pth in paths.values() if pth.exists()]
    if existing and not args.overwrite:
        p.error(f"refusing to overwrite existing report(s): {existing}. Pass --overwrite.")

    paths["md"].parent.mkdir(parents=True, exist_ok=True)
    paths["md"].write_text(
        render_full_markdown(
            summary, run_meta=run_meta, gate_results=gate_results, dataset_summary=ds_summary, per_case=results
        ),
        encoding="utf-8",
    )
    paths["json"].write_text(
        json.dumps(
            build_json(summary, results, run_meta=run_meta, gate_results=gate_results, dataset_summary=ds_summary),
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    paths["csv"].write_text(render_csv(results), encoding="utf-8")
    if comparison_md is not None:
        (out_dir / "comparison.md").write_text(comparison_md, encoding="utf-8")
        print(f"Wrote reranker comparison to {out_dir / 'comparison.md'}")
        print(comparison_md)  # safe now: files already written + stdout reconfigured

    fails = blocking_failures(summary, targets)
    print(f"Wrote reports to {out_dir}")
    print(f"Blocking gates: {'PASS' if not fails else 'FAIL'} ({len(fails)} failing)")
    for g in fails:
        print(f"  FAIL {g.key} = {g.value} (target {g.target})")
    ok = gates_pass_full(summary, targets)
    return 0 if ok or not args.fail_on_gates else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
