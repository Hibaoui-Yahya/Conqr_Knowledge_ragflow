"""Gateway MCP tool: same leakage guarantees as REST; no filter-override knob.

Sprint 2.8 follow-up: the tool now applies the answerability check (returns
``insufficient_evidence`` when retrieved chunks don't answer the question) and
defaults ``similarity_threshold`` to 0.30.
"""

import pytest

from conqr_knowledge.gateway.models import Principal, RagflowTarget
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.auth import StaticPrincipalResolver
from conqr_knowledge.mcp.tools import GatewayMCP, RetrieveToolError
from conqr_knowledge.metadata.enums import Sensitivity


def _gw(registry, resolver, client):
    return GatewayMCP(registry, resolver, client)


# --- governance / isolation (unchanged guarantees) ------------------------------

def test_mcp_retrieve_returns_governed_cited_results(registry, resolver, client):
    # governance + citations isolated from answerability (fixture content is generic)
    out = _gw(registry, resolver, client).retrieve(token="tok-alice", question="holiday", apply_answerability=False)
    assert out["status"] == "ok"
    assert "c1" in {r["chunk_id"] for r in out["results"]}
    assert out["citations"] and out["citations"][0]["document_id"]
    assert out["tenant_id"] == "tenant_demo"


def test_mcp_invalid_token_raises(registry, resolver, client):
    with pytest.raises(RetrieveToolError):
        _gw(registry, resolver, client).retrieve(token="bad-token", question="x")


def test_mcp_wrong_tenant_no_cross_tenant_leak(registry, resolver, client):
    out = _gw(registry, resolver, client).retrieve(token="tok-outsider", question="holiday")
    assert "c1" not in {r["chunk_id"] for r in out["results"]}  # never leaks across tenant


def test_mcp_restricted_sensitivity_denied(registry, resolver, client):
    out = _gw(registry, resolver, client).retrieve(token="tok-bob", question="msa")
    assert "c7" not in {r["chunk_id"] for r in out["results"]}


def test_mcp_insufficient_evidence_status(registry, resolver, client):
    # no corpus chunk is product_scope=time -> empty -> insufficient_evidence
    out = _gw(registry, resolver, client).retrieve(token="tok-alice", question="x", product_scope=["time"])
    assert out["status"] == "insufficient_evidence"
    assert out["total"] == 0
    assert out["answerable"] is False


def test_mcp_tool_has_no_isolation_override_parameter(registry, resolver, client):
    with pytest.raises(TypeError):
        _gw(registry, resolver, client).retrieve(token="tok-alice", question="x", tenant_id="tenant_other")


# --- answerability wiring + default threshold (Sprint 2.8 follow-up) -------------

def _local_gw(chunks, capture=None):
    """A GatewayMCP whose client returns ``chunks`` verbatim (ignores conditions),
    so answerability/threshold behaviour can be tested in isolation."""

    class _Client:
        def retrieve(self, target, body):
            if capture is not None:
                capture.update(body)
            return {"data": {"chunks": [dict(c) for c in chunks]}}

        def set_doc_metadata(self, *a, **k):  # pragma: no cover
            return {}

    target = RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"])
    registry = TenantRegistry({"tenant_demo": target})
    resolver = StaticPrincipalResolver(
        {"tok": Principal(tenant_id="tenant_demo", user_id="a", role="agent", clearance=Sensitivity.internal)}
    )
    return GatewayMCP(registry, resolver, _Client())


def _chunk(cid, content):
    return {"id": cid, "document_id": f"doc_{cid}", "document_keyword": cid, "similarity": 0.45,
            "content": content, "metadata": {"source_owner": "conqr_knowledge", "source_type": "knowledge_doc"}}


def test_mcp_answerable_query_is_ok():
    gw = _local_gw([_chunk("h", "Up to five carry-over holiday days expire on March 31.")])
    out = gw.retrieve(token="tok", question="How many carry-over holiday days expire?")
    assert out["status"] == "ok"
    assert out["answerable"] is True
    assert out["answerability_reason"] == "evidence_answers_question"


def test_mcp_semantically_near_but_unanswerable_refuses():
    # chunk returned (total>0) but does not contain the distinctive question terms
    gw = _local_gw([_chunk("a", "The standalone admin guide covers KB creation and member roles.")])
    out = gw.retrieve(token="tok", question="How do I enable the quantum-encryption tier?")
    assert out["total"] == 1                       # retrieval DID return a near chunk
    assert out["status"] == "insufficient_evidence"  # but it doesn't answer -> refuse
    assert out["answerable"] is False
    assert out["answerability_reason"] == "evidence_does_not_answer"
    assert out["results"]  # results still surfaced for transparency; guidance says refuse


def test_mcp_answerability_can_be_disabled():
    gw = _local_gw([_chunk("a", "unrelated content")])
    out = gw.retrieve(token="tok", question="quantum encryption tier", apply_answerability=False)
    assert out["status"] == "ok"  # bypassed -> non-empty == ok
    assert out["answerability_reason"] == "not_checked"


def test_mcp_default_similarity_threshold_is_030():
    capture: dict = {}
    gw = _local_gw([_chunk("h", "holiday carry-over days expire March 31")], capture=capture)
    gw.retrieve(token="tok", question="holiday carry-over days expire")
    assert capture["similarity_threshold"] == 0.30  # raised from 0.2
    # explicit override still honoured
    capture.clear()
    gw.retrieve(token="tok", question="holiday carry-over days expire", similarity_threshold=0.15)
    assert capture["similarity_threshold"] == 0.15
