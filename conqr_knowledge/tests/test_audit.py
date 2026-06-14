"""Audit logger: identity + filters + source ids logged; secrets never logged."""

import json
import logging

from conqr_knowledge.gateway.audit import AuditLogger
from conqr_knowledge.gateway.models import Principal, RetrieveRequest
from conqr_knowledge.metadata.enums import ProductScope, Sensitivity


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)


def _logger():
    lg = logging.getLogger("test.audit")
    lg.handlers = []
    cap = _Cap()
    lg.addHandler(cap)
    lg.setLevel(logging.DEBUG)
    lg.propagate = False
    return lg, cap


def _events(cap):
    return [json.loads(r.getMessage()) for r in cap.records]


def test_retrieval_logs_identity_filters_sources_and_no_secrets():
    lg, cap = _logger()
    a = AuditLogger(lg)
    p = Principal(tenant_id="t1", user_id="u1", clearance=Sensitivity.internal, workspace_id="ws1")
    req = RetrieveRequest(question="q", product_scope=[ProductScope.hub])
    chunks = [{"id": "c1", "document_id": "d1", "metadata": {"source_id": "s1"}}]
    a.retrieval(p, req, result_count=1, chunks=chunks, latency_ms=12.34)
    e = _events(cap)[0]
    assert e["event"] == "retrieval"
    assert e["principal"]["tenant_id"] == "t1"
    assert e["principal"]["workspace_id"] == "ws1"
    assert e["filters"]["product_scope"] == ["hub"]
    assert e["source_ids"] == ["s1"]
    assert "mandatory_filters" in e
    # no token/password/api_token anywhere in the serialized record
    blob = json.dumps(e).lower()
    assert "token" not in blob and "password" not in blob


def test_denied_is_warning_level():
    lg, cap = _logger()
    a = AuditLogger(lg)
    a.denied("auth_failure", detail="bad token")
    rec = cap.records[0]
    assert rec.levelno == logging.WARNING
    assert json.loads(rec.getMessage())["reason"] == "auth_failure"


def test_ingest_logged():
    lg, cap = _logger()
    a = AuditLogger(lg)
    p = Principal(tenant_id="t1", user_id="u1")
    a.ingest(p, dataset_id="kb1", document_id="doc1")
    e = _events(cap)[0]
    assert e["event"] == "ingest" and e["document_id"] == "doc1"
