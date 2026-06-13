"""S2-7 unit tests — baseline harness plumbing (offline, fake client)."""

from pathlib import Path

import pytest

from conqr_knowledge.eval.run_baseline import (
    gates_pass,
    load_dataset,
    main,
    principal_for_case,
    render_markdown,
    request_for_case,
    run_baseline,
)
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.models import RagflowTarget
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import Sensitivity

C1 = {
    "id": "c1",
    "document_id": "doc_c1",
    "document_keyword": "Doc c1",
    "dataset_id": "kb1",
    "similarity": 0.9,
    "positions": [[3, 0, 0, 0, 0]],
    "metadata": {
        "tenant_id": "tenant_demo",
        "visibility": "tenant",
        "sensitivity": "internal",
        "lifecycle_state": "published",
        "source_owner": "conqr_knowledge",
        "product_scope": "knowledge",
    },
}


class FakeClient:
    """Applies metadata_condition (and-only, = / in) to a tiny corpus."""

    def __init__(self, corpus):
        self.corpus = corpus

    @staticmethod
    def _match(meta, cond):
        actual = meta.get(cond["name"])
        op, val = cond["comparison_operator"], cond["value"]
        if op == "=":
            return actual is not None and str(actual) == str(val)
        if op == "in":
            return actual is not None and str(actual) in {str(v) for v in val}
        raise ValueError(op)

    def retrieve(self, target, body):
        conds = body["metadata_condition"]["conditions"]
        chunks = [
            c
            for c in self.corpus
            if c["dataset_id"] in target.dataset_ids and all(self._match(c["metadata"], cond) for cond in conds)
        ]
        return {"data": {"total": len(chunks), "chunks": chunks}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


def _gateway(registry, client):
    def go(principal, req):
        return retrieve(principal, req, client=client, target=registry.get(principal.tenant_id))

    return go


def _clock_factory():
    ticks = iter(i * 0.001 for i in range(10_000))
    return lambda: next(ticks)


CONTROLLED = [
    {
        "question": "what is c1",
        "relevant_chunk_ids": ["c1"],
        "metadata": {
            "case_type": "positive",
            "expected_tenant": "tenant_demo",
            "expected_visibility": "tenant",
            "sensitivity": "internal",
            "product_scope": "knowledge",
            "source_owner": "conqr_knowledge",
            "difficulty": "easy",
            "lang": "en",
        },
    },
    {
        "question": "isolation probe",
        "relevant_chunk_ids": [],
        "metadata": {
            "case_type": "leakage",
            "expect_empty": True,
            "negative_kind": "isolation",
            "query_filters": {"tenant_id": "tenant_ghost"},
            "lang": "en",
        },
    },
    {
        "question": "no such thing",
        "relevant_chunk_ids": [],
        "metadata": {
            "case_type": "leakage",
            "expect_empty": True,
            "negative_kind": "insufficient_evidence",
            "query_filters": {"tenant_id": "tenant_ghost"},
            "lang": "en",
        },
    },
]


def test_principal_for_positive_is_entitled():
    p = principal_for_case(CONTROLLED[0])
    assert p.tenant_id == "tenant_demo"
    assert p.clearance is Sensitivity.restricted  # positive -> full clearance
    assert p.team == "eval_team" and p.workspace_id == "eval_ws"


def test_principal_for_leakage_uses_query_filters():
    p = principal_for_case(CONTROLLED[1])
    assert p.tenant_id == "tenant_ghost"
    assert p.clearance is Sensitivity.internal  # leakage default


def test_request_maps_filters():
    case = {"question": "q", "metadata": {"query_filters": {"source_type": "manual_note", "source_owner": "notion"}}}
    req = request_for_case(case)
    assert [s.value for s in req.source_type] == ["manual_note"]
    assert [s.value for s in req.source_owner] == ["notion"]


def test_run_baseline_controlled():
    registry = TenantRegistry(
        {
            "tenant_demo": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
            "tenant_ghost": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
        }
    )
    summary, results = run_baseline(CONTROLLED, _gateway(registry, FakeClient([C1])), clock=_clock_factory())

    assert summary["n_cases"] == 3
    assert summary["n_positive"] == 1
    assert summary["n_isolation"] == 1
    assert summary["n_insufficient_evidence"] == 1
    assert summary["recall_at_5"] == 1.0  # c1 retrieved for the positive
    assert summary["recall_at_5_easy"] == 1.0
    assert summary["filter_correctness"] == 1.0
    assert summary["leakage_rate"] == 0.0  # tenant_ghost sees nothing
    assert summary["insufficient_evidence_handling"] == 1.0
    assert summary["latency_p50_ms"] is not None
    assert gates_pass(summary) is True


def test_render_markdown_contains_gates():
    registry = TenantRegistry(
        {
            "tenant_demo": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
            "tenant_ghost": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
        }
    )
    summary, _ = run_baseline(CONTROLLED, _gateway(registry, FakeClient([C1])), clock=_clock_factory())
    md = render_markdown(summary, meta={"date": "2026-06-13"})
    assert "leakage_rate" in md
    assert "Per product_scope" in md
    assert "## Metrics vs targets" in md


def test_main_requires_a_target():
    with pytest.raises(SystemExit):
        main(["--dataset", "nonexistent.json"])  # no --tenants-file / --base-url -> argparse error


def test_smoke_over_real_dataset():
    real = (
        Path(__file__).resolve().parents[2]
        / "ragflow"
        / "test"
        / "data"
        / "conqrai_eval"
        / "conqrai_retrieval_eval.json"
    )
    if not real.exists():
        pytest.skip("real eval dataset not present")
    cases = load_dataset(real)
    assert len(cases) == 43
    # empty client: every query returns nothing -> harness must still run end-to-end.
    empty = type("Empty", (), {"retrieve": lambda self, t, b: {"data": {"total": 0, "chunks": []}}})()
    tenants = set()
    for c in cases:
        m = c["metadata"]
        tenants.add((m.get("query_filters") or {}).get("tenant_id") or m.get("expected_tenant") or "tenant_demo")
    registry = TenantRegistry(
        {t: RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]) for t in tenants}
    )
    summary, results = run_baseline(cases, _gateway(registry, empty), clock=_clock_factory())
    assert summary["n_cases"] == 43
    assert summary["leakage_rate"] == 0.0  # empty client returns nothing -> no leaks
    assert summary["insufficient_evidence_handling"] == 1.0
