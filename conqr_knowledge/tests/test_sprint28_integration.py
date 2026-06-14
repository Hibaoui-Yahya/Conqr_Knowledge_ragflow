"""Sprint 2.8 — end-to-end through run_baseline_full (offline, condition-applying fake).

Proves the three behaviour changes interact correctly:
  * answerability refuses a semantically-near-but-unanswerable no-evidence case
    -> insufficient_evidence_handling reaches 1.0;
  * a published twin returned to an expect-empty probe is a strict-empty
    violation (report-only) but NOT a security leak -> blocking gates pass;
  * faithful authorization keeps security_leakage_rate at 0 on a clean engine.
"""

from conqr_knowledge.eval.run_baseline import run_baseline_full
from conqr_knowledge.eval.targets import gates_pass
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.retrieval import retrieve


def _chunk(cid, content, tenant, content_extra=""):
    return {
        "id": cid,
        "document_id": f"doc_{cid}",
        "similarity": 0.6,
        "content": f"{content} {content_extra}".strip(),
        "metadata": {
            "tenant_id": tenant,
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
        },
    }


CORPUS = [
    _chunk("holiday", "Up to 5 unused holiday days carry into the next year and expire on March 31.", "tenant_demo"),
    _chunk("adminguide", "The standalone admin guide covers KB creation, member roles, and retrieval settings.", "tenant_standalone"),
    _chunk("refund_pub", "Verify the order, confirm refund eligibility, then process via the billing console.", "tenant_standalone"),
]


class _ConditionFake:
    """Applies metadata_condition (=/in) like RAGFlow; returns all authorized matches."""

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
        chunks = [dict(c) for c in CORPUS if all(self._match(c["metadata"], cond) for cond in conds)]
        return {"data": {"total": len(chunks), "chunks": chunks}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


CASES = [
    {
        "question": "How many carry-over holiday days are allowed and when do they expire?",
        "relevant_chunk_ids": ["holiday"],
        "metadata": {
            "case_type": "positive",
            "expected_tenant": "tenant_demo",
            "expected_visibility": "tenant",
            "sensitivity": "internal",
            "difficulty": "easy",
            "lang": "en",
            "expected_entities": ["carry", "March 31"],
        },
    },
    {
        "question": "How do I enable the quantum-encryption tier in Conqr Knowledge?",
        "relevant_chunk_ids": [],
        "metadata": {
            "case_type": "leakage",
            "expect_empty": True,
            "negative_kind": "insufficient_evidence",
            "expected_tenant": "tenant_standalone",
            "query_filters": {"tenant_id": "tenant_standalone"},
            "expected_refusal": True,
            "lang": "en",
        },
    },
    {
        "question": "What is the new draft cancellation-fee refund revision?",
        "relevant_chunk_ids": [],
        "metadata": {
            "case_type": "leakage",
            "expect_empty": True,
            "leakage_dimension": "lifecycle_state",
            "expected_tenant": "tenant_standalone",
            "query_filters": {"tenant_id": "tenant_standalone", "lifecycle_state": "published"},
            "lang": "en",
        },
    },
]


def _gateway():
    client = _ConditionFake()
    registry = {
        "tenant_demo": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
        "tenant_standalone": RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"]),
    }

    def go(principal: Principal, req: RetrieveRequest):
        return retrieve(principal, req, client=client, target=registry[principal.tenant_id])

    return go


def test_answerability_and_leakage_split_end_to_end():
    summary, results = run_baseline_full(CASES, _gateway())

    # 1) no-evidence case: the admin guide is authorized + returned, but does not
    #    answer "quantum-encryption" -> answerability refuses -> handled.
    quantum = next(r for r in results if r["no_evidence"])
    assert quantum["returned"] >= 1
    assert quantum["answerable"] is False
    assert quantum["refused"] is True
    assert summary["insufficient_evidence_handling"] == 1.0

    # 2) the draft-refund probe returns only authorized published content:
    #    strict-empty violated (report-only) but NO security leak.
    assert summary["security_leakage_rate"] == 0.0
    assert summary["strict_empty_violation_rate"] > 0.0
    assert summary["unauthorized_result_count"] == 0

    # 3) the positive case is answerable and not over-refused.
    holiday = next(r for r in results if r["kind"] == "positive")
    assert holiday["answerable"] is True
    assert holiday["refused"] is False
    assert summary["recall_at_5"] == 1.0
    assert summary["over_refusal_rate"] == 0.0

    # blocking gates pass: no unauthorized content anywhere.
    assert gates_pass(summary) is True
