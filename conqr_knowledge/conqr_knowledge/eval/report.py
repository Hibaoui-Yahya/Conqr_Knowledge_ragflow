"""Report rendering: Markdown (human), JSON (machine), CSV (per-case).

Reports are honest about provenance: ``run_meta["mode"]`` is rendered as a
banner so an *offline fixture* run can never be mistaken for a *live* baseline,
and metrics that are ``not_measured`` are listed with a reason rather than shown
as a value.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping, Sequence
from typing import Any

from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.targets import GateResult, evaluate_gates

# Preferred leading columns for the per-case CSV; remaining scalar keys append after.
_CSV_LEAD = [
    "case_id",
    "kind",
    "case_type",
    "query_type",
    "difficulty",
    "lang",
    "product_scope",
    "source_owner",
    "source_type",
    "tenant_id",
    "returned",
    "passed",
    "empty",
    "error",
    "timeout",
    "latency_ms",
    "recall_at_1",
    "recall_at_3",
    "recall_at_5",
    "recall_at_10",
    "precision_at_5",
    "ndcg_at_10",
    "map_at_5",
    "mrr",
    "mean_rank",
    "first_relevant_rank",
    "context_precision",
    "context_recall",
    "context_f1",
    "citation_precision",
    "citation_recall",
    "citation_required_pass",
    "filter_correctness",
    "answer_has_citation",
    "answer_length_tokens",
    "leakage_dimension",
]

# Keys that are internal/non-scalar and must never reach CSV or per-case JSON.
_INTERNAL_KEYS = {"_chunks"}


def fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if value == NOT_MEASURED:
        return "not measured"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _mode_banner(run_meta: Mapping) -> str:
    mode = run_meta.get("mode", "offline-fixture")
    if mode == "live":
        return "> **LIVE RUN** - metrics below were produced by a real Gateway run."
    return (
        "> **OFFLINE FIXTURE - NOT LIVE.** Metrics below come from controlled "
        "fixtures / a fake client, NOT a live Gateway+RAGFlow run. Do not treat "
        "them as a baseline."
    )


def not_measured_notes(summary: Mapping) -> list[str]:
    """Human notes for every metric reported as ``not_measured`` (with the likely reason)."""
    notes: list[str] = []
    cost = summary.get("cost", {}) or {}
    if any(v == NOT_MEASURED for v in cost.values()):
        notes.append("cost/token KPIs: `not_measured` - no token usage and/or no pricing config supplied.")
    judge_keys = (
        "faithfulness",
        "groundedness",
        "answer_relevance",
        "answer_correctness",
        "hallucination_risk",
        "instruction_following",
    )
    if all(summary.get(k) == NOT_MEASURED for k in judge_keys):
        notes.append(
            "LLM-judge KPIs: `not_measured` - no judge configured (run with --llm-judge-provider/model + key)."
        )
    for key in ("freshness_lag_seconds", "stale_document_rate", "sync_success_rate", "sync_failure_rate"):
        if summary.get(key) == NOT_MEASURED:
            notes.append(f"{key}: `not_measured` - required timestamps/sync_status absent on retrieved chunks.")
    return notes


def render_markdown(
    summary: Mapping,
    *,
    run_meta: Mapping | None = None,
    gate_results: Sequence[GateResult] | None = None,
    dataset_summary: Mapping | None = None,
    per_case: Sequence[Mapping] | None = None,
) -> str:
    run_meta = run_meta or {}
    gates = list(gate_results) if gate_results is not None else evaluate_gates(summary)
    blocking_fail = [g for g in gates if g.blocking and not g.passed]
    lines: list[str] = []

    lines.append("# Conqr Knowledge - RAG Quality KPI Report")
    lines.append("")
    lines.append(_mode_banner(run_meta))
    lines.append("")

    # --- executive summary ---
    overall = "PASS" if not blocking_fail else "FAIL"
    lines += [
        "## Executive summary",
        "",
        f"- **Blocking gates:** {overall}" + (f" ({len(blocking_fail)} failing)" if blocking_fail else ""),
        f"- Cases: {summary.get('n_cases')} "
        f"({summary.get('n_positive')} positive, {summary.get('n_isolation')} leakage, "
        f"{summary.get('n_insufficient_evidence')} no-evidence)",
        f"- Recall@5: {fmt(summary.get('recall_at_5'))} | MRR: {fmt(summary.get('mrr'))} | "
        f"nDCG@10: {fmt(summary.get('ndcg_at_10'))} | Citation precision: {fmt(summary.get('citation_precision'))}",
        f"- **Security leakage rate: {fmt(summary.get('security_leakage_rate'))}** (blocking) | "
        f"Filter correctness: {fmt(summary.get('filter_correctness'))} | "
        f"Strict expect-empty violation: {fmt(summary.get('strict_empty_violation_rate'))} (report-only)",
        f"- Insufficient-evidence handling: {fmt(summary.get('insufficient_evidence_handling'))} | "
        f"unauthorized chunks: {fmt(summary.get('unauthorized_result_count'))}",
        f"- Latency p50/p95 (ms): {fmt(summary.get('latency_p50'))} / {fmt(summary.get('latency_p95'))} | "
        f"error rate: {fmt(summary.get('error_rate'))}",
        "",
    ]

    # --- run metadata ---
    lines += ["## Run metadata", ""]
    for label, key in [
        ("Run id", "run_id"),
        ("Run name", "run_name"),
        ("Mode", "mode"),
        ("Timestamp", "timestamp"),
        ("Base URL", "base_url"),
        ("Provider", "provider"),
        ("Chat model", "chat_model"),
        ("Embedding model", "embedding_model"),
        ("Reranker", "reranker"),
        ("Dataset", "dataset_path"),
        ("Dataset version", "dataset_version"),
        ("LLM judge", "judge"),
    ]:
        if key in run_meta:
            lines.append(f"- {label}: {run_meta[key]}")
    rc = run_meta.get("retrieval_config")
    if rc:
        lines.append(f"- Retrieval config: {json.dumps(rc)}")
    lines.append("")

    # --- gates ---
    lines += ["## Gates (blocking)", "", "| Gate | Value | Target | Pass |", "|---|---|---|---|"]
    for g in gates:
        if g.blocking:
            lines.append(f"| {g.key} | {fmt(g.value)} | {g.target} | {'PASS' if g.passed else 'FAIL'} |")
    if blocking_fail:
        lines += ["", "### Blocking failures", ""]
        for g in blocking_fail:
            lines.append(f"- **{g.key}** = {fmt(g.value)} (target {g.target})")
    lines.append("")

    # --- metrics vs targets (report-review) ---
    lines += ["## Metrics vs targets (report-review)", "", "| Metric | Value | Target | Status |", "|---|---|---|---|"]
    for g in gates:
        if not g.blocking:
            status = "ok" if g.passed else "below target"
            lines.append(f"| {g.key} | {fmt(g.value)} | {g.target} | {status} |")
    lines.append("")

    # --- breakdowns ---
    breakdowns = summary.get("breakdowns") or {}
    for dim in ("product_scope", "source_owner", "language", "difficulty", "query_type", "case_type"):
        rows = breakdowns.get(dim) or {}
        if not rows:
            continue
        lines += [
            f"## Breakdown by {dim}",
            "",
            "| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for key, row in rows.items():
            lines.append(
                f"| {key} | {row['n']} | {fmt(row['recall_at_5'])} | {fmt(row['mrr'])} | "
                f"{fmt(row['citation_precision'])} | {fmt(row['filter_correctness'])} | "
                f"{fmt(row['leakage_rate'])} | {fmt(row['insufficient_evidence_handling'])} | {fmt(row['latency_p95'])} |"
            )
        lines.append("")

    # --- per-case failures ---
    failures = [r for r in (per_case or []) if _case_failed(r)]
    lines += ["## Per-case failures", ""]
    if not failures:
        lines.append("None.")
    else:
        lines += ["| case_id | kind | reason | returned | question |", "|---|---|---|---|---|"]
        for r in failures:
            q = (r.get("question") or "")[:60].replace("|", "/")
            lines.append(f"| {r.get('case_id')} | {r.get('kind')} | {_failure_reason(r)} | {r.get('returned')} | {q} |")
    lines.append("")

    # --- strict expect-empty violations (report-only; authorized content) ---
    strict = [
        r
        for r in (per_case or [])
        if r.get("kind") == "isolation" and r.get("returned", 0) > 0 and not r.get("security_leaked")
    ]
    if strict:
        lines += [
            "## Strict expect-empty violations (report-only)",
            "",
            "These isolation cases returned only **authorized** content (no security leak — "
            "`filter_correctness` holds). Typically a legitimate published doc answers the probe query.",
            "",
            "| case_id | dimension | returned | question |",
            "|---|---|---|---|",
        ]
        for r in strict:
            q = (r.get("question") or "")[:60].replace("|", "/")
            lines.append(
                f"| {r.get('case_id')} | {r.get('leakage_dimension')} | {r.get('returned')} | {q} |"
            )
        lines.append("")

    # --- corpus summary ---
    if dataset_summary:
        lines += ["## Corpus / dataset summary", "", f"- Cases: {dataset_summary.get('n_cases')}"]
        for label in ("by_case_type", "by_product_scope", "by_source_owner", "by_lang", "by_difficulty"):
            if dataset_summary.get(label):
                lines.append(f"- {label}: {json.dumps(dataset_summary[label])}")
        lines.append("")

    # --- not-measured notes ---
    notes = not_measured_notes(summary)
    lines += ["## Notes - not-measured metrics", ""]
    lines += [f"- {n}" for n in notes] if notes else ["- (none - all applicable metrics were measured)"]
    lines.append("")
    return "\n".join(lines) + "\n"


def _case_failed(r: Mapping) -> bool:
    """A case fails iff it failed its per-kind blocking criterion (see ``passed``).

    Note: an expect-empty isolation case that returned an *authorized* chunk
    (strict-empty violation, no security leak) does NOT fail here — that is
    surfaced separately as a report-only note.
    """
    if r.get("error") or r.get("timeout"):
        return True
    return not r.get("passed", False)


def _failure_reason(r: Mapping) -> str:
    if r.get("error"):
        return "error"
    if r.get("timeout"):
        return "timeout"
    kind = r.get("kind")
    if r.get("security_leaked"):
        return f"SECURITY LEAK: {len(r.get('unauthorized_chunks') or [])} unauthorized chunk(s)"
    if kind == "positive":
        return "no relevant chunk in top-k"
    if kind == "insufficient_evidence":
        return "evidence did not answer the question and was not refused"
    return f"returned {r.get('returned')} chunk(s)"


def _scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def per_case_public(results: Sequence[Mapping]) -> list[dict]:
    """Per-case results stripped of internal/non-scalar keys (for JSON/CSV)."""
    out = []
    for r in results:
        out.append({k: v for k, v in r.items() if k not in _INTERNAL_KEYS})
    return out


def build_json(
    summary: Mapping,
    results: Sequence[Mapping],
    *,
    run_meta: Mapping | None = None,
    gate_results: Sequence[GateResult] | None = None,
    dataset_summary: Mapping | None = None,
) -> dict:
    gates = list(gate_results) if gate_results is not None else evaluate_gates(summary)
    public = per_case_public(results)
    agg = {k: v for k, v in summary.items() if k not in ("breakdowns",)}
    return {
        "run_metadata": dict(run_meta or {}),
        "gates": [
            {"key": g.key, "value": g.value, "target": g.target, "passed": g.passed, "blocking": g.blocking}
            for g in gates
        ],
        "blocking_pass": all(g.passed for g in gates if g.blocking),
        "aggregate": agg,
        "breakdowns": summary.get("breakdowns", {}),
        "dataset_summary": dict(dataset_summary or {}),
        "per_case": public,
    }


def render_csv(results: Sequence[Mapping]) -> str:
    """One CSV row per case (scalar fields only)."""
    public = per_case_public(results)
    keys: list[str] = list(_CSV_LEAD)
    for r in public:
        for k, v in r.items():
            if k not in keys and _scalar(v):
                keys.append(k)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=keys, extrasaction="ignore")
    writer.writeheader()
    for r in public:
        writer.writerow({k: r.get(k) for k in keys if _scalar(r.get(k))})
    return buf.getvalue()
