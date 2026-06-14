"""Production fail-fast: the Gateway refuses to start without required secrets."""

import json

import pytest

from conqr_knowledge.gateway.main import GatewayConfigError, _is_production, build_app


def _files(tmp_path):
    t = tmp_path / "t.json"
    t.write_text(json.dumps({"t1": {"base_url": "http://rf", "api_token": "k", "dataset_ids": ["kb1"]}}), "utf-8")
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"tok": {"tenant_id": "t1", "user_id": "u1"}}), "utf-8")
    return str(t), str(p)


def test_development_starts_without_files():
    assert build_app(env={"CK_ENV": "development"}) is not None


def test_production_fails_without_files():
    with pytest.raises(GatewayConfigError) as ei:
        build_app(env={"CK_ENV": "production"})
    msg = str(ei.value)
    assert "CK_TENANTS_FILE" in msg
    assert "CK_PRINCIPALS_FILE" in msg
    assert "CK_CORS_ALLOW_ORIGINS" in msg


def test_production_starts_with_full_config(tmp_path):
    t, p = _files(tmp_path)
    app = build_app(
        env={
            "CK_ENV": "production",
            "CK_TENANTS_FILE": t,
            "CK_PRINCIPALS_FILE": p,
            "CK_CORS_ALLOW_ORIGINS": "https://app.conqrai.com",
        }
    )
    assert app is not None


def test_production_rejects_empty_files(tmp_path):
    t = tmp_path / "t.json"
    t.write_text("{}", "utf-8")
    p = tmp_path / "p.json"
    p.write_text("{}", "utf-8")
    with pytest.raises(GatewayConfigError):
        build_app(
            env={
                "CK_ENV": "production",
                "CK_TENANTS_FILE": str(t),
                "CK_PRINCIPALS_FILE": str(p),
                "CK_CORS_ALLOW_ORIGINS": "https://x",
            }
        )


def test_is_production_variants():
    assert _is_production({"CK_ENV": "production"})
    assert _is_production({"CK_ENV": "production-staging"})
    assert _is_production({"CK_ENV": "staging"})
    assert not _is_production({"CK_ENV": "development"})
    assert not _is_production({})
