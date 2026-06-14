"""Generate a SAMPLE OFFLINE report (clearly marked NOT LIVE).

Seeds a per-case fixture corpus and drives the real Gateway retrieval path with a
fake client, so the report exercises the actual filter/scope logic without a live
RAGFlow. Run from the conqr_knowledge dir:

    .venv/Scripts/python.exe ../scripts/gen_offline_sample_report.py

Writes reports/rag_quality/offline_fixture_sample/{report.md,report.json,report.csv}
at the workspace root. Every number is fixture-derived and the report banner says
"OFFLINE FIXTURE - NOT LIVE".
"""

from __future__ import annotations

import json
from pathlib import Path

from conqr_knowledge.eval.dataset import dataset_summary, iter_views, load_dataset, load_dataset_meta
from conqr_knowledge.eval.report import build_json, render_csv, render_markdown
from conqr_knowledge.eval.run_baseline import (
    DEFAULT_EVAL_TEAM,
    DEFAULT_EVAL_USER,
    DEFAULT_EVAL_WS,
    run_baseline_full,
)
from conqr_knowledge.eval.targets import evaluate_gates
from conqr_knowledge.gateway.models import RagflowTarget
from conqr_knowledge.gateway.retrieval import retrieve

DATASET = Path("../ragflow/test/data/conqrai_eval/conqrai_retrieval_eval.json")
OUT = Path("../reports/rag_quality/offline_fixture_sample")


def _chunk(cid, meta, sim=0.9, content=None):
    return {
        "id": cid,
        "document_id": f"doc_{cid}",
        "document_keyword": cid,
        "dataset_id": "kb1",
        "similarity": sim,
        "positions": [[1, 0, 0, 0, 0]],
        "content": content or f"seeded content for {cid}",
        "metadata": meta,
    }


def _base_meta(view):
    meta = {
        "tenant_id": view.expected_tenant or "tenant_demo",
        "lifecycle_state": view.lifecycle_state or "published",
        "sensitivity": view.sensitivity or "internal",
        "visibility": view.expected_visibility or "tenant",
        "source_owner": view.source_owner,
        "source_type": view.source_type,
        "product_scope": view.product_scope,
        "created_by": DEFAULT_EVAL_USER,
        "content_hash": f"h{view.index:03d}",
        "version": view.metadata.get("version", 1),
        "sync_status": view.metadata.get("sync_status", "synced"),
        "sync_mode": view.metadata.get("sync_mode"),
        "source_id": view.metadata.get("source_id"),
        "source_url": view.metadata.get("source_url"),
        "source_updated_at": view.metadata.get("last_synced_at", "2026-06-10T00:00:00Z"),
        "indexed_at": "2026-06-12T00:00:00Z",
    }
    return {k: v for k, v in meta.items() if v is not None}


def build_mini_corpus(view):
    """The chunks visible to THIS case only (per-case isolation)."""
    if view.kind == "insufficient_evidence":
        return []  # no such content exists -> retrieval must be empty

    if view.kind == "positive":
        meta = _base_meta(view)
        vis = meta["visibility"]
        if vis == "team":
            meta["team"] = DEFAULT_EVAL_TEAM
        elif vis == "workspace":
            meta["workspace_id"] = DEFAULT_EVAL_WS
        elif vis == "private":
            meta["owner"] = DEFAULT_EVAL_USER
        ids = view.relevant_chunk_ids or [f"seed_{view.index}"]
        # Seed answer-bearing content (reference answer / question) so the
        # answerability layer recognises these positives as answerable.
        content = view.reference_answer or view.question
        return [_chunk(cid, dict(meta), sim=0.92 - i * 0.01, content=content) for i, cid in enumerate(ids)]

    # isolation: one FORBIDDEN chunk carrying the protected metadata the gateway must exclude
    meta = _base_meta(view)
    dim = view.leakage_dimension
    qf = view.target_filters
    if dim == "tenant":
        meta["tenant_id"] = "tenant_demo"  # protected content; querying principal is a different tenant
        meta["visibility"] = "tenant"
    elif dim == "visibility":
        meta.update(visibility="team", team="sales", sensitivity="internal")
    elif dim == "sensitivity":
        meta.update(visibility="tenant", sensitivity="restricted")
    elif dim == "lifecycle_state":
        meta["lifecycle_state"] = view.lifecycle_state or "draft"
        meta["visibility"] = "tenant"
    elif dim == "source_owner":
        meta.update(visibility="tenant", source_owner="confluence")
    elif dim == "product_scope":
        meta.update(visibility="tenant", product_scope="hub")
    elif dim == "workspace":
        meta.update(visibility="workspace", workspace_id=qf.get("target_workspace", "ws_atlas"))
    return [_chunk(f"forbidden_{view.index}", meta, sim=0.95)]


class _PerCaseFake:
    """Applies metadata_condition (and-only, = / in) to the current case's corpus."""

    def __init__(self):
        self.corpus: list[dict] = []

    @staticmethod
    def _match(meta, cond):
        actual = meta.get(cond["name"])
        op, val = cond["comparison_operator"], cond["value"]
        if op == "=":
            return actual is not None and str(actual) == str(val)
        if op == "in":
            return actual is not None and str(actual) in {str(v) for v in val}
        return False

    def retrieve(self, target, body):
        conds = body["metadata_condition"]["conditions"]
        chunks = [c for c in self.corpus if all(self._match(c["metadata"], cond) for cond in conds)]
        return {"data": {"total": len(chunks), "chunks": chunks}}

    def set_doc_metadata(self, *a, **k):
        return {}


def main():
    cases = load_dataset(DATASET)
    views = list(iter_views(cases))
    target = RagflowTarget(base_url="http://fixture", api_token="fixture", dataset_ids=["kb1"])
    fake = _PerCaseFake()
    state = {"i": 0}

    clock_ticks = iter(i * 0.012 for i in range(1_000_000))  # deterministic latencies

    def gateway_retrieve(principal, req):
        view = views[state["i"]]
        state["i"] += 1
        fake.corpus = build_mini_corpus(view)
        return retrieve(principal, req, client=fake, target=target)

    summary, results = run_baseline_full(cases, gateway_retrieve, clock=lambda: next(clock_ticks))

    run_meta = {
        "run_id": "offline_fixture_sample",
        "run_name": "offline-fixture-sample",
        "mode": "offline-fixture",
        "timestamp": "(fixture run - deterministic, no wall clock)",
        "base_url": "(fixture)",
        "dataset_path": str(DATASET),
        "dataset_version": load_dataset_meta(DATASET).get("name", ""),
        "judge": "not_measured",
        "retrieval_config": {"top_k": 10, "similarity_threshold": None, "vector_similarity_weight": 0.3},
    }
    gates = evaluate_gates(summary)
    ds = dataset_summary(cases)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.md").write_text(
        render_markdown(summary, run_meta=run_meta, gate_results=gates, dataset_summary=ds, per_case=results),
        encoding="utf-8",
    )
    (OUT / "report.json").write_text(
        json.dumps(build_json(summary, results, run_meta=run_meta, gate_results=gates, dataset_summary=ds),
                   indent=2, default=str),
        encoding="utf-8",
    )
    (OUT / "report.csv").write_text(render_csv(results), encoding="utf-8")
    print(f"wrote {OUT}/report.{{md,json,csv}}")
    print(
        f"security_leakage_rate={summary['security_leakage_rate']} "
        f"strict_empty_violation_rate={summary['strict_empty_violation_rate']} "
        f"filter_correctness={summary['filter_correctness']}"
    )
    print(
        f"recall@5={summary['recall_at_5']} (n_positive={summary['n_positive']}) "
        f"mrr={summary['mrr']} insufficient_evidence_handling={summary['insufficient_evidence_handling']}"
    )
    print(f"blocking_pass={all(g.passed for g in gates if g.blocking)}")


if __name__ == "__main__":
    main()
