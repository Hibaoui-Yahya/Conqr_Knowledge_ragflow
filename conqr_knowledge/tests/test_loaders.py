"""Secret-ref loaders: principal map (CK_PRINCIPALS_FILE) + tenant registry."""

import json

import pytest

from conqr_knowledge.gateway.auth import AuthError, StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantNotConfigured, TenantRegistry
from conqr_knowledge.metadata.enums import Sensitivity, SourceOwner

PRINCIPALS = {
    "tok-1": {
        "tenant_id": "t1",
        "user_id": "u1",
        "role": "contributor",
        "team": "sales",
        "workspace_id": "ws1",
        "clearance": "confidential",
        "allowed_source_owners": ["conqr_hub"],
    }
}
TENANTS = {"t1": {"base_url": "http://rf", "api_token": "k", "dataset_ids": ["kb1"]}}


def test_resolver_from_mapping_coerces_enums():
    r = StaticPrincipalResolver.from_mapping(PRINCIPALS)
    p = r.resolve("tok-1")
    assert p.tenant_id == "t1"
    assert p.clearance == Sensitivity.confidential
    assert p.allowed_source_owners == [SourceOwner.conqr_hub]
    assert len(r) == 1


def test_resolver_unknown_token_fails_closed():
    r = StaticPrincipalResolver.from_mapping(PRINCIPALS)
    with pytest.raises(AuthError):
        r.resolve("nope")


def test_resolver_from_file(tmp_path):
    f = tmp_path / "pr.json"
    f.write_text(json.dumps(PRINCIPALS), encoding="utf-8")
    r = StaticPrincipalResolver.from_file(str(f))
    assert r.resolve("tok-1").user_id == "u1"


def test_resolver_from_env_empty_when_unset(monkeypatch):
    monkeypatch.delenv("CK_PRINCIPALS_FILE", raising=False)
    assert len(StaticPrincipalResolver.from_env()) == 0


def test_registry_from_file(tmp_path):
    f = tmp_path / "t.json"
    f.write_text(json.dumps(TENANTS), encoding="utf-8")
    reg = TenantRegistry.from_file(str(f))
    assert reg.get("t1").dataset_ids == ["kb1"]
    assert len(reg) == 1
    with pytest.raises(TenantNotConfigured):
        reg.get("tX")
