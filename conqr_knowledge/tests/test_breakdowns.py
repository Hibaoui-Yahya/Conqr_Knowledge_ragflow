"""Section 12 — breakdown reporting across all required dimensions."""

from conqr_knowledge.eval.dataset import CaseView
from conqr_knowledge.eval.scorer import BREAKDOWN_DIMENSIONS, aggregate_full, score_case_full
from conqr_knowledge.gateway.models import Citation


def _positive(idx, scope, owner, lang, difficulty, chunk_id, tenant="tenant_demo"):
    return CaseView(
        raw={
            "question": f"q{idx}",
            "relevant_chunk_ids": [chunk_id],
            "metadata": {
                "case_type": "positive",
                "product_scope": scope,
                "source_owner": owner,
                "source_type": "knowledge_doc",
                "lang": lang,
                "difficulty": difficulty,
                "expected_tenant": tenant,
                "expected_visibility": "tenant",
                "sensitivity": "internal",
                "lifecycle_state": "published",
                "query_type": "exact",
            },
        },
        index=idx,
    )


def _hit_chunk(chunk_id, tenant="tenant_demo", owner="conqr_knowledge", scope="knowledge"):
    return {
        "id": chunk_id,
        "document_id": f"doc_{chunk_id}",
        "similarity": 0.9,
        "content": "c",
        "metadata": {
            "tenant_id": tenant,
            "lifecycle_state": "published",
            "source_owner": owner,
            "product_scope": scope,
        },
    }


def _build_results():
    cases = [
        _positive(0, "knowledge", "conqr_knowledge", "en", "easy", "k1"),
        _positive(1, "crm", "conqr_crm", "fr", "medium", "k2"),
    ]
    leak = CaseView(
        raw={
            "question": "leak",
            "relevant_chunk_ids": [],
            "metadata": {
                "case_type": "leakage",
                "expect_empty": True,
                "leakage_dimension": "tenant",
                "product_scope": "knowledge",
                "source_owner": "conqr_knowledge",
                "lang": "en",
                "expected_tenant": "tenant_demo",
                "query_filters": {"tenant_id": "tenant_demo"},
            },
        },
        index=2,
    )
    results = [
        score_case_full(cases[0], [_hit_chunk("k1")], [Citation(chunk_id="k1", document_id="doc_k1")], latency_ms=10),
        score_case_full(
            cases[1],
            [_hit_chunk("k2", owner="conqr_crm", scope="crm")],
            [Citation(chunk_id="k2", document_id="doc_k2")],
            latency_ms=20,
        ),
        score_case_full(leak, [], [], latency_ms=5),
    ]
    return aggregate_full(results)


def test_all_breakdown_dimensions_present():
    summary = _build_results()
    bd = summary["breakdowns"]
    for dim in BREAKDOWN_DIMENSIONS:
        assert dim in bd, f"missing breakdown dimension {dim}"


def test_breakdown_rows_have_required_fields():
    summary = _build_results()
    row = summary["breakdowns"]["product_scope"]["knowledge"]
    for field in (
        "n",
        "recall_at_5",
        "mrr",
        "citation_precision",
        "filter_correctness",
        "leakage_rate",
        "insufficient_evidence_handling",
        "latency_p95",
    ):
        assert field in row
    # knowledge group = 1 positive (case 0) + 1 leakage (the leak case shares product_scope)
    assert row["n"] == 2
    assert row["recall_at_5"] == 1.0  # averaged over positives in the group only


def test_breakdown_groups_split_by_value():
    summary = _build_results()
    assert set(summary["breakdowns"]["language"].keys()) == {"en", "fr"}
    assert set(summary["breakdowns"]["case_type"].keys()) == {"positive", "leakage"}
    assert summary["breakdowns"]["source_owner"]["conqr_crm"]["n"] == 1
