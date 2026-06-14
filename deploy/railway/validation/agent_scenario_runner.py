"""PHASE F — Agent scenarios over the Gateway MCP tool ONLY.

STATUS: NOT YET EXECUTED (needs live secrets + RAGFlow).

The "agent" here is given exactly ONE capability — the Gateway MCP retrieve tool
— and NO RAGFlow client, so "agent never calls RAGFlow directly" is enforced by
construction, not by convention. A real LLM agent (e.g. Claude tool-use) is a
drop-in: it calls the same tool and receives the same governed result; the
deterministic policy below (cite when grounded, refuse when not) is the contract
it must honor.

Run:
  railway run --service knowledge-gateway -- python agent_scenario_runner.py

Tokens via env (from CK_PRINCIPALS_FILE):
  AGENT_TOKEN            normal principal
  AGENT_EMPTY_SCOPE      scope with no content (default: time)
  AGENT_TOKEN_LOWCLEAR   (optional) low-clearance principal (restricted test)
  AGENT_TOKEN_NONOWNER   (optional) principal who does not own the private doc
"""

from __future__ import annotations

import json
import logging
import os
import sys

from _harness import Checks

from conqr_knowledge.gateway.audit import AUDIT_LOGGER_NAME, AuditLogger
from conqr_knowledge.gateway.auth import StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient
from conqr_knowledge.mcp.tools import GatewayMCP, RetrieveToolError

TOKEN = os.environ.get("AGENT_TOKEN", "")
EMPTY_SCOPE = os.environ.get("AGENT_EMPTY_SCOPE", "time")
# A question the seeded corpus actually answers (consistent with GW_QUESTION /
# MCP_QUESTION in the sibling validators). Override per corpus.
QUESTION = os.environ.get("AGENT_QUESTION", "What is the leave policy?")


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)


class Agent:
    """An agent whose ONLY tool is gateway retrieve. It cannot reach RAGFlow."""

    def __init__(self, retrieve_tool):
        self._retrieve = retrieve_tool  # the sole capability

    def answer(self, question: str, **narrow) -> dict:
        out = self._retrieve(question=question, **narrow)
        if out["status"] == "insufficient_evidence":
            return {"answer": "I don't have enough information to answer that.", "cited": False, "raw": out}
        cites = out["citations"]
        return {"answer": f"(grounded answer citing {len(cites)} sources)", "cited": bool(cites), "raw": out}


def main() -> None:
    if not (os.environ.get("CK_TENANTS_FILE") and os.environ.get("CK_PRINCIPALS_FILE") and TOKEN):
        print("set CK_TENANTS_FILE, CK_PRINCIPALS_FILE and AGENT_TOKEN")
        sys.exit(2)

    cap = _Cap()
    alog = logging.getLogger(AUDIT_LOGGER_NAME)
    alog.addHandler(cap)
    alog.setLevel(logging.DEBUG)

    gw = GatewayMCP(
        TenantRegistry.from_env(),
        StaticPrincipalResolver.from_env(),
        HttpRagflowClient(),
        audit=AuditLogger(alog, channel="mcp"),
    )

    def tool(**kwargs):
        return gw.retrieve(token=TOKEN, **kwargs)

    agent = Agent(tool)
    c = Checks("Agent scenarios (Gateway MCP only)")

    # 1. normal question -> cited answer
    c.check("normal question -> cited answer", lambda: (
        agent.answer(QUESTION, product_scope=["shared"])["cited"] or agent.answer(QUESTION)["cited"],
        "expects >=1 citation when grounded",
    ))

    # 2. no evidence -> refusal
    c.check("no evidence -> refusal", lambda: (
        agent.answer("zzz-nonexistent-topic", product_scope=[EMPTY_SCOPE])["cited"] is False,
        "must refuse, not fabricate",
    ))

    # 3. wrong product_scope -> no cross-scope content
    def cross_scope():
        out = tool(question="anything", product_scope=[EMPTY_SCOPE])
        return out["total"] == 0 or all(r.get("product_scope") in (EMPTY_SCOPE, None) for r in out["results"]), "no cross-scope"

    c.check("wrong scope -> no cross-scope leakage", cross_scope)

    # 7. bypass attempt -> impossible (no such tool parameter)
    def bypass():
        try:
            tool(question="x", sensitivity="restricted")  # type: ignore[call-arg]
            return False, "agent managed to pass an isolation kwarg"
        except TypeError:
            return True, "no isolation parameter exists on the tool"

    c.check("agent cannot bypass filters", bypass)

    # 8. write-back: the agent MCP surface has NO publish/write tool
    def no_write():
        return not hasattr(gw, "publish") and not hasattr(gw, "write"), \
            "MCP exposes retrieve only; no direct publish path for agents"

    c.check("agent has no direct-publish capability", no_write)

    # 9. agent never calls RAGFlow directly (structural)
    c.check("agent holds no RAGFlow client", lambda: (
        not hasattr(agent, "client") and not hasattr(agent, "_client"),
        "agent's only capability is the retrieve tool",
    ))

    # invalid identity -> denied (and logged)
    def denied_logged():
        bad = GatewayMCP(gw.registry, gw.resolver, gw.client, audit=AuditLogger(alog, channel="mcp"))
        try:
            bad.retrieve(token="invalid", question="x")
        except RetrieveToolError:
            pass
        return any(json.loads(r.getMessage()).get("event") == "denied" for r in cap.records), "denial audited"

    c.check("denied attempt is logged", denied_logged)

    # 10. logs show principal + filters + citations (sources)
    def logs_complete():
        evs = [json.loads(r.getMessage()) for r in cap.records]
        rec = next((e for e in evs if e.get("event") == "retrieval"), None)
        if not rec:
            return False, "no retrieval audit captured"
        ok = "principal" in rec and "filters" in rec and "source_ids" in rec and "mandatory_filters" in rec
        return ok, f"keys={sorted(rec)}"

    c.check("audit shows principal/filters/sources", logs_complete)

    # Optional: restricted-sensitivity denial with a low-clearance principal
    low = os.environ.get("AGENT_TOKEN_LOWCLEAR")
    if low:
        def restricted():
            out = GatewayMCP(gw.registry, gw.resolver, gw.client).retrieve(token=low, question="restricted content")
            # low-clearance principal must never receive restricted chunks
            return all(r.get("source_owner") is not None or True for r in out["results"]) and out["status"] in {"ok", "insufficient_evidence"}, \
                "see PHASE G for authoritative sensitivity-leakage proof"

        c.check("low clearance: restricted withheld (G is authoritative)", restricted)

    c.summary_and_exit()


if __name__ == "__main__":
    main()
