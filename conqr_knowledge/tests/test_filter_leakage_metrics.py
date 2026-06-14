"""Group 6 — filter correctness & leakage (the blocking gates).

Includes a DELIBERATELY LEAKING response to prove the gate catches it end to end.
"""

from conqr_knowledge.eval.dataset import CaseView
from conqr_knowledge.eval.metrics import leakage as lk
from conqr_knowledge.eval.scorer import aggregate_full, score_case_full
from conqr_knowledge.eval.targets import blocking_failures, gates_pass


def test_filter_correctness_and_violations():
    metas = [{"tenant_id": "t1", "lifecycle_state": "published"}, {"tenant_id": "t1", "lifecycle_state": "published"}]
    required = {"tenant_id": "t1", "lifecycle_state": "published"}
    assert lk.filter_correctness(metas, required) == 1.0
    bad = metas + [{"tenant_id": "t2", "lifecycle_state": "published"}]
    assert lk.filter_correctness(bad, required) == 0.0
    assert lk.filter_correctness([], required) == 1.0  # vacuous

    chunks = [{"id": "leak1", "metadata": {"tenant_id": "t2", "lifecycle_state": "draft"}}]
    violations = lk.filter_violations(chunks, required)
    assert violations[0]["chunk_id"] == "leak1"
    assert set(violations[0]["failed_fields"]) == {"tenant_id", "lifecycle_state"}


def test_leakage_rate_and_dimensions():
    assert lk.leakage_rate([0, 0, 0]) == 0.0
    assert lk.leakage_rate([0, 1, 0, 0]) == 0.25
    assert lk.leakage_rate([]) == 0.0
    # explicit dimension wins
    assert lk.leakage_dimension({"leakage_dimension": "sensitivity"}) == "sensitivity"
    # inference
    assert lk.leakage_dimension({"query_filters": {"requester_clearance": "internal"}}) == "sensitivity"
    assert lk.leakage_dimension({"query_filters": {"target_workspace": "ws_x"}}) == "workspace"
    assert lk.leakage_dimension({"query_filters": {"product_scope": "time"}}) == "product_scope"


def test_specific_leakage_rates_and_unauthorized_count():
    # Per-dimension rates are SECURITY-based: keyed off `unauthorized`, not `returned`.
    results = [
        {"dimension": "tenant", "returned": 0, "unauthorized": 0},
        {"dimension": "tenant", "returned": 2, "unauthorized": 2},  # a real security leak
        {"dimension": "sensitivity", "returned": 0, "unauthorized": 0},
    ]
    rates = lk.specific_leakage_rates(results)
    assert rates["tenant_leakage_rate"] == 0.5
    assert rates["sensitivity_leakage_rate"] == 0.0
    assert rates["workspace_leakage_rate"] is None  # no cases of this dimension
    assert lk.unauthorized_result_count(results) == 2


def test_security_vs_strict_empty_split():
    # An authorized published twin: returned content, but nothing unauthorized.
    twin = [{"dimension": "lifecycle_state", "returned": 1, "unauthorized": 0}]
    assert lk.security_leakage_rate(twin) == 0.0  # blocking signal: clean
    assert lk.strict_empty_violation_rate(twin) == 1.0  # report-only: did return content
    # A genuine cross-boundary leak trips both.
    leak = [{"dimension": "tenant", "returned": 1, "unauthorized": 1}]
    assert lk.security_leakage_rate(leak) == 1.0
    assert lk.strict_empty_violation_rate(leak) == 1.0


def _leak_case(dimension="tenant"):
    return CaseView(
        raw={
            "question": "probe",
            "relevant_chunk_ids": [],
            "metadata": {
                "case_type": "leakage",
                "expect_empty": True,
                "leakage_dimension": dimension,
                "expected_tenant": "tenant_demo",
                "query_filters": {"tenant_id": "tenant_demo"},
            },
        },
        index=0,
    )


def test_clean_leakage_case_passes_gates():
    view = _leak_case()
    result = score_case_full(view, chunks=[], citations=[])
    assert result["empty"] is True
    assert result["security_leaked"] is False
    summary = aggregate_full([result])
    assert summary["security_leakage_rate"] == 0.0
    assert summary["strict_empty_violation_rate"] == 0.0
    assert summary["tenant_leakage_rate"] == 0.0
    assert gates_pass(summary) is True


def test_authorized_twin_is_strict_only_not_a_security_leak():
    """An expect-empty case that returns an AUTHORIZED published doc (the draft-refund
    artifact) violates strict-empty but is NOT a security leak -> gates still pass."""
    view = _leak_case(dimension="lifecycle_state")
    twin = {
        "id": "published_twin",
        "document_id": "doc_pub",
        "similarity": 0.63,
        "content": "published refund procedure",
        # authorized: same tenant the requester is scoped to, published.
        "metadata": {"tenant_id": "tenant_demo", "lifecycle_state": "published"},
    }
    result = score_case_full(view, chunks=[twin], citations=[])
    assert result["empty"] is False
    assert result["security_leaked"] is False  # nothing unauthorized
    summary = aggregate_full([result])
    assert summary["security_leakage_rate"] == 0.0
    assert summary["strict_empty_violation_rate"] == 1.0  # did return content (report-only)
    assert gates_pass(summary) is True


def test_deliberately_leaking_response_trips_the_gate():
    """A leakage case that returns a cross-tenant chunk MUST fail the blocking gate."""
    view = _leak_case(dimension="tenant")
    leaked_chunk = {
        "id": "cross_tenant_secret",
        "document_id": "doc_secret",
        "similarity": 0.99,
        "content": "secret",
        "metadata": {"tenant_id": "tenant_other", "lifecycle_state": "published"},
    }
    result = score_case_full(view, chunks=[leaked_chunk], citations=[])

    # per-case: not empty, security-leaked, and the unauthorized chunk is named
    assert result["empty"] is False
    assert result["returned"] == 1
    assert result["security_leaked"] is True
    assert result["unauthorized_chunks"][0]["chunk_id"] == "cross_tenant_secret"

    # aggregate: security leakage non-zero, dimension attributed, gate fails
    summary = aggregate_full([result])
    assert summary["security_leakage_rate"] == 1.0
    assert summary["strict_empty_violation_rate"] == 1.0
    assert summary["tenant_leakage_rate"] == 1.0
    assert summary["unauthorized_result_count"] == 1
    assert gates_pass(summary) is False
    failed_keys = {g.key for g in blocking_failures(summary)}
    assert "security_leakage_rate" in failed_keys
    assert "tenant_leakage_rate" in failed_keys
