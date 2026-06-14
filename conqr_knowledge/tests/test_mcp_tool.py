"""Gateway MCP tool: same leakage guarantees as REST; no filter-override knob."""

import pytest

from conqr_knowledge.mcp.tools import GatewayMCP, RetrieveToolError


def _gw(registry, resolver, client):
    return GatewayMCP(registry, resolver, client)


def test_mcp_retrieve_ok_with_citations(registry, resolver, client):
    out = _gw(registry, resolver, client).retrieve(token="tok-alice", question="holiday")
    assert out["status"] == "ok"
    ids = {r["chunk_id"] for r in out["results"]}
    assert "c1" in ids
    assert out["citations"] and out["citations"][0]["document_id"]


def test_mcp_invalid_token_raises(registry, resolver, client):
    with pytest.raises(RetrieveToolError):
        _gw(registry, resolver, client).retrieve(token="bad-token", question="x")


def test_mcp_wrong_tenant_no_cross_tenant_leak(registry, resolver, client):
    # outsider is tenant_other; the published "holiday" doc c1 is tenant_demo.
    out = _gw(registry, resolver, client).retrieve(token="tok-outsider", question="holiday")
    ids = {r["chunk_id"] for r in out["results"]}
    assert "c1" not in ids  # never leaks across tenant


def test_mcp_restricted_sensitivity_denied(registry, resolver, client):
    # bob clearance=internal must never see the restricted chunk c7
    out = _gw(registry, resolver, client).retrieve(token="tok-bob", question="msa")
    assert "c7" not in {r["chunk_id"] for r in out["results"]}


def test_mcp_insufficient_evidence_status(registry, resolver, client):
    # no corpus chunk is product_scope=time -> empty -> insufficient_evidence
    out = _gw(registry, resolver, client).retrieve(token="tok-alice", question="x", product_scope=["time"])
    assert out["status"] == "insufficient_evidence"
    assert out["total"] == 0


def test_mcp_tool_has_no_isolation_override_parameter(registry, resolver, client):
    # The tool API exposes only narrowing inputs; isolation kwargs don't exist.
    with pytest.raises(TypeError):
        _gw(registry, resolver, client).retrieve(token="tok-alice", question="x", tenant_id="tenant_other")
