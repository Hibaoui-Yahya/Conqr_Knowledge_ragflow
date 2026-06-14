"""End-to-end FastAPI behavior: audit on success/denial, bypass attempt, CORS."""

import json
import logging

from fastapi.testclient import TestClient

from conqr_knowledge.gateway.app import create_app
from conqr_knowledge.gateway.audit import AuditLogger


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record):
        self.records.append(record)


def _audit():
    lg = logging.getLogger("test.app.audit")
    lg.handlers = []
    cap = _Cap()
    lg.addHandler(cap)
    lg.setLevel(logging.DEBUG)
    lg.propagate = False
    return AuditLogger(lg), cap


def _events(cap):
    return [json.loads(r.getMessage()) for r in cap.records]


def test_healthz(registry, resolver, client):
    c = TestClient(create_app(registry, resolver, client))
    assert c.get("/healthz").json() == {"status": "ok"}


def test_retrieve_ok_and_audited(registry, resolver, client):
    audit, cap = _audit()
    c = TestClient(create_app(registry, resolver, client, audit=audit))
    r = c.post("/v1/retrieve", json={"question": "holiday"}, headers={"Authorization": "Bearer tok-alice"})
    assert r.status_code == 200
    assert any(e["event"] == "retrieval" and e["principal"]["user_id"] == "user_alice" for e in _events(cap))


def test_auth_failure_audited(registry, resolver, client):
    audit, cap = _audit()
    c = TestClient(create_app(registry, resolver, client, audit=audit))
    r = c.post("/v1/retrieve", json={"question": "x"}, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    assert any(e["event"] == "denied" and e["reason"] == "auth_failure" for e in _events(cap))


def test_filter_bypass_attempt_audited(registry, resolver, client):
    audit, cap = _audit()
    c = TestClient(create_app(registry, resolver, client, audit=audit))
    # valid token, but body tries to smuggle an isolation field -> 422 + audited bypass
    r = c.post(
        "/v1/retrieve",
        json={"question": "x", "tenant_id": "tenant_other"},
        headers={"Authorization": "Bearer tok-alice"},
    )
    assert r.status_code == 422
    assert any(e["event"] == "denied" and e["reason"] == "filter_bypass_attempt" for e in _events(cap))


def test_cors_allowlist_preflight(registry, resolver, client):
    c = TestClient(create_app(registry, resolver, client, cors_origins=["https://app.conqrai.com"]))
    r = c.options(
        "/v1/retrieve",
        headers={"Origin": "https://app.conqrai.com", "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") == "https://app.conqrai.com"
