"""S2-7 baseline harness — run the ConqrAI eval set through the Knowledge Gateway.

This drives the *real product path*: it builds a `Principal` + `RetrieveRequest`
per eval case, calls the Gateway's `retrieve()` (which injects the mandatory
isolation filters and does the multi-scope visibility merge), scores each case,
and writes measured numbers into a baseline report.

Runs anywhere the Gateway + a seeded RAGFlow are reachable. On the 16 GB+ Linux
stack it is a single command (see `main`). The plumbing is unit-tested offline
with a fake client (`tests/test_run_baseline.py`), so only the live wiring is new
on the Linux host.

Requester model (documented assumption for *positive* cases):
- tenant_id  := query_filters.tenant_id | metadata.expected_tenant
- clearance  := query_filters.requester_clearance | (restricted for positives, internal otherwise)
- team/ws    := query_filters.requester_team/requester_workspace | (canonical eval values for positives)
So positive content seeded with team-/workspace-visibility MUST carry the
canonical eval team/workspace (defaults `eval_team` / `eval_ws`) to be reachable;
tenant-visible content needs nothing. Leakage cases are fully specified by their
`query_filters` and need no convention.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Callable

from conqr_knowledge.eval.scorer import aggregate, classify_case, score_case
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import ProductScope, Sensitivity, SourceOwner, SourceType

DEFAULT_EVAL_USER = "eval_user"
DEFAULT_EVAL_TEAM = "eval_team"
DEFAULT_EVAL_WS = "eval_ws"

# Blocking gates (CI-fail if violated). The rest are report-and-review.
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


def load_dataset(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("cases", [])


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


def request_for_case(case: dict, *, top_k: int = 10) -> RetrieveRequest:
    meta = case.get("metadata", {})
    qf = meta.get("query_filters") or {}
    kwargs: dict = {"question": case.get("question", ""), "top_k": top_k}
    if qf.get("product_scope"):
        kwargs["product_scope"] = [ProductScope(qf["product_scope"])]
    if qf.get("source_owner"):
        kwargs["source_owner"] = [SourceOwner(qf["source_owner"])]
    if qf.get("source_type"):
        kwargs["source_type"] = [SourceType(qf["source_type"])]
    return RetrieveRequest(**kwargs)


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


def _build_registry(args, cases: list[dict]) -> TenantRegistry:
    if args.tenants_file:
        with open(args.tenants_file, encoding="utf-8") as fh:
            return TenantRegistry.from_mapping(json.load(fh))
    # single-target mode: all logical tenants in one RAGFlow KB (metadata isolation)
    target = RagflowTarget(
        base_url=args.base_url, api_token=args.api_token, dataset_ids=[d for d in args.dataset_ids.split(",") if d]
    )
    tenants = set()
    for c in cases:
        m = c.get("metadata", {})
        tenants.add((m.get("query_filters") or {}).get("tenant_id") or m.get("expected_tenant") or "tenant_demo")
    return TenantRegistry({t: target for t in tenants})


def main(argv: list[str] | None = None) -> int:
    default_dataset = (
        Path(__file__).resolve().parents[2].parent
        / "ragflow"
        / "test"
        / "data"
        / "conqrai_eval"
        / "conqrai_retrieval_eval.json"
    )
    p = argparse.ArgumentParser(description="Run the ConqrAI retrieval baseline through the Knowledge Gateway.")
    p.add_argument("--dataset", default=str(default_dataset))
    p.add_argument("--report", default="", help="Output report path (default: stdout)")
    p.add_argument("--tenants-file", default="", help="JSON map tenant_id -> {base_url, api_token, dataset_ids}")
    p.add_argument("--base-url", default="", help="single-target mode: RAGFlow base URL")
    p.add_argument("--api-token", default="", help="single-target mode: RAGFlow API token")
    p.add_argument("--dataset-ids", default="", help="single-target mode: comma-separated KB ids")
    p.add_argument("--top-k", type=int, default=10)
    args = p.parse_args(argv)

    if not args.tenants_file and not (args.base_url and args.api_token and args.dataset_ids):
        p.error("provide --tenants-file OR (--base-url and --api-token and --dataset-ids)")

    cases = load_dataset(args.dataset)
    registry = _build_registry(args, cases)
    client = HttpRagflowClient()

    def gateway_retrieve(principal: Principal, req: RetrieveRequest):
        return retrieve(principal, req, client=client, target=registry.get(principal.tenant_id))

    summary, _ = run_baseline(cases, gateway_retrieve, top_k=args.top_k)
    report = render_markdown(summary)
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
        print(f"Wrote {args.report}")
    else:
        print(report)

    ok = gates_pass(summary)
    print(
        f"Blocking gates: {'PASS' if ok else 'FAIL'} (leakage_rate={summary['leakage_rate']}, "
        f"filter_correctness={summary['filter_correctness']})"
    )
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
