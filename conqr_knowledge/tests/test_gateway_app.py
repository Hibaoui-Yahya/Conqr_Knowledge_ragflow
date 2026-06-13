"""S2-2 integration-lite tests — FastAPI app wired to the fake RAGFlow.

Uses Starlette's TestClient; no live RAGFlow. Verifies auth, tenant fail-fast,
metadata-validation-at-edge, and the retrieval path.
"""

import pytest
from fastapi.testclient import TestClient

from conqr_knowledge.gateway.app import create_app


@pytest.fixture
def app(registry, resolver, client):
    return create_app(registry, resolver, client)


@pytest.fixture
def http(app):
    return TestClient(app)


def test_healthz(http):
    r = http.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_retrieve_requires_auth(http):
    r = http.post("/v1/retrieve", json={"question": "x"})
    assert r.status_code == 401


def test_retrieve_rejects_bad_token(http):
    r = http.post("/v1/retrieve", json={"question": "x"}, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_retrieve_returns_published(http):
    r = http.post("/v1/retrieve", json={"question": "holiday"}, headers={"Authorization": "Bearer tok-alice"})
    assert r.status_code == 200
    ids = {c["id"] for c in r.json()["chunks"]}
    assert "c1" in ids  # published tenant doc
    assert "c2" not in ids  # draft
    assert "c6" not in ids  # cross-tenant


def test_retrieve_caller_cannot_pass_isolation_field(http):
    # extra="forbid" on RetrieveRequest -> 422
    r = http.post(
        "/v1/retrieve",
        json={"question": "x", "tenant_id": "tenant_other"},
        headers={"Authorization": "Bearer tok-alice"},
    )
    assert r.status_code == 422


def test_ingest_rejects_invalid_metadata(http):
    r = http.post(
        "/v1/ingest",
        json={"dataset_id": "kb1", "document_id": "d1", "metadata": {"product_scope": "banana"}},
        headers={"Authorization": "Bearer tok-alice"},
    )
    assert r.status_code == 422


def test_ingest_accepts_valid_metadata(http, client):
    payload = {
        "dataset_id": "kb1",
        "document_id": "d1",
        "metadata": {
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "product_scope": "knowledge",
            "source_owner": "conqr_knowledge",
            "source_type": "uploaded_file",
            "created_by": "user_alice",
        },
    }
    r = http.post("/v1/ingest", json=payload, headers={"Authorization": "Bearer tok-alice"})
    assert r.status_code == 200
    # the validated, flattened metadata reached the engine with safe defaults
    assert client.set_metadata_calls[-1]["meta_fields"]["lifecycle_state"] == "draft"


def test_unconfigured_tenant_fails_fast(registry, resolver, client):
    from conqr_knowledge.gateway.models import Principal

    resolver._map["tok-ghost"] = Principal(tenant_id="tenant_unknown", user_id="u")
    http = TestClient(create_app(registry, resolver, client))
    r = http.post("/v1/retrieve", json={"question": "x"}, headers={"Authorization": "Bearer tok-ghost"})
    assert r.status_code == 503
