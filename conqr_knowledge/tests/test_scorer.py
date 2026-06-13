"""S2-5 unit tests — eval metrics, per-case scorer, aggregator."""

import math

from conqr_knowledge.eval import (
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


def test_recall_at_k():
    assert recall_at_k(["a", "b", "c"], ["b", "z"], 5) == 0.5
    assert recall_at_k(["a", "b", "c"], ["c"], 2) == 0.0  # c is at rank 3, outside k=2
    assert recall_at_k(["a", "b", "c"], ["a"], 1) == 1.0
    assert recall_at_k(["a"], [], 5) is None  # not applicable


def test_precision_at_k():
    assert precision_at_k(["a", "b", "c", "d"], ["a", "c"], 4) == 0.5
    assert precision_at_k([], ["a"], 5) is None


def test_mrr():
    assert mrr(["a", "b", "c"], ["b"]) == 0.5  # first relevant at rank 2
    assert mrr(["a", "b"], ["a"]) == 1.0
    assert mrr(["a", "b"], ["z"]) == 0.0


def test_dcg_known():
    # relevant at rank 2 -> 1/log2(3)
    assert math.isclose(dcg_at_k(["a", "b", "c"], ["b"], 3), 1.0 / math.log2(3), rel_tol=1e-9)


def test_ndcg_known_example():
    # retrieved [a,b,c], relevant {b}: DCG=1/log2(3), IDCG=1/log2(2)=1 -> ndcg=1/log2(3)
    assert math.isclose(ndcg_at_k(["a", "b", "c"], ["b"], 3), 1.0 / math.log2(3), rel_tol=1e-9)
    # perfect ranking
    assert math.isclose(ndcg_at_k(["a", "b"], ["a", "b"], 3), 1.0, rel_tol=1e-9)
    assert ndcg_at_k(["a"], [], 3) is None


def test_citation_precision():
    assert citation_precision(["a", "b"], ["a"]) == 0.5
    assert citation_precision([], ["a"]) is None


def test_filter_correctness_detects_violation():
    metas = [
        {"tenant_id": "t1", "lifecycle_state": "published"},
        {"tenant_id": "t1", "lifecycle_state": "published"},
    ]
    required = {"tenant_id": "t1", "lifecycle_state": "published"}
    assert filter_correctness(metas, required) == 1.0
    # one violator -> 0.0
    metas_bad = metas + [{"tenant_id": "t2", "lifecycle_state": "published"}]
    assert filter_correctness(metas_bad, required) == 0.0
    # no chunks -> vacuously correct
    assert filter_correctness([], required) == 1.0


def test_filter_correctness_membership_and_callable():
    metas = [{"sensitivity": "internal"}]
    assert filter_correctness(metas, {"sensitivity": {"public", "internal"}}) == 1.0
    assert filter_correctness(metas, {"sensitivity": {"public"}}) == 0.0
    assert filter_correctness([{"version": 3}], {"version": lambda v: v >= 1}) == 1.0


def test_leakage_rate():
    assert leakage_rate([0, 0, 0]) == 0.0
    assert leakage_rate([0, 1, 0, 0]) == 0.25
    assert leakage_rate([]) == 0.0


def test_percentile():
    assert percentile([10], 50) == 10
    assert percentile([10, 20, 30, 40], 50) == 25.0
    assert math.isclose(percentile([1, 2, 3, 4], 95), 3.85, rel_tol=1e-9)
    assert percentile([], 50) is None


def test_classify_case():
    assert classify_case({"case_type": "positive"}) == "positive"
    assert classify_case({"case_type": "leakage"}) == "isolation"
    assert classify_case({"expect_empty": True}) == "isolation"
    assert classify_case({"case_type": "leakage", "negative_kind": "insufficient_evidence"}) == "insufficient_evidence"


def test_score_case_positive():
    case = {
        "question": "q",
        "relevant_chunk_ids": ["c1"],
        "metadata": {"case_type": "positive", "expected_tenant": "t1", "product_scope": "knowledge"},
    }
    res = score_case(
        case,
        retrieved_ids=["c1", "c9"],
        cited_ids=["c1"],
        chunk_metas=[
            {"tenant_id": "t1", "lifecycle_state": "published"},
            {"tenant_id": "t1", "lifecycle_state": "published"},
        ],
        latency_ms=42.0,
    )
    assert res["kind"] == "positive"
    assert res["recall_at_5"] == 1.0
    assert res["mrr"] == 1.0
    assert res["citation_precision"] == 1.0
    assert res["filter_correctness"] == 1.0


def test_score_case_isolation_empty_is_success():
    case = {"question": "q", "relevant_chunk_ids": [], "metadata": {"case_type": "leakage"}}
    res = score_case(case, retrieved_ids=[], cited_ids=[], chunk_metas=[])
    assert res["kind"] == "isolation"
    assert res["empty"] is True
    assert res["returned"] == 0


def test_aggregate_summary():
    cases = [
        {
            "kind": "positive",
            "product_scope": "knowledge",
            "source_owner": "conqr_knowledge",
            "difficulty": "easy",
            "recall_at_5": 1.0,
            "recall_at_3": 1.0,
            "recall_at_10": 1.0,
            "mrr": 1.0,
            "ndcg_at_10": 1.0,
            "citation_precision": 1.0,
            "filter_correctness": 1.0,
            "returned": 2,
            "latency_ms": 30.0,
        },
        {
            "kind": "positive",
            "product_scope": "crm",
            "source_owner": "conqr_crm",
            "recall_at_5": 0.5,
            "recall_at_3": 0.5,
            "recall_at_10": 0.5,
            "mrr": 0.5,
            "ndcg_at_10": 0.5,
            "citation_precision": 0.5,
            "filter_correctness": 1.0,
            "returned": 1,
            "latency_ms": 50.0,
        },
        {"kind": "isolation", "returned": 0, "latency_ms": 20.0},
        {"kind": "isolation", "returned": 0, "latency_ms": 20.0},
        {"kind": "insufficient_evidence", "empty": True, "returned": 0, "latency_ms": 10.0},
    ]
    summary = aggregate(cases)
    assert summary["n_cases"] == 5
    assert summary["n_positive"] == 2
    assert summary["recall_at_5"] == 0.75
    assert summary["recall_at_5_easy"] == 1.0  # only the easy positive
    assert summary["filter_correctness"] == 1.0
    assert summary["leakage_rate"] == 0.0
    assert summary["insufficient_evidence_handling"] == 1.0
    assert summary["by_product_scope"]["knowledge"]["n"] == 1
    assert summary["latency_p50_ms"] is not None


def test_aggregate_detects_leak():
    cases = [{"kind": "isolation", "returned": 1}, {"kind": "isolation", "returned": 0}]
    assert aggregate(cases)["leakage_rate"] == 0.5
