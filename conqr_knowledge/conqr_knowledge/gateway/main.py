"""Production ASGI entrypoint for the Knowledge Gateway.

``uvicorn conqr_knowledge.gateway.main:app`` serves this module-level ``app``.

Wiring (all from env / secret-ref files, never literals in code):
- ``CK_TENANTS_FILE``     -> per-tenant RAGFlow targets (base_url, api_token, dataset_ids)
- ``CK_PRINCIPALS_FILE``  -> opaque bearer token -> Principal map
- ``CK_CORS_ALLOW_ORIGINS`` -> comma-separated browser origin allowlist
- ``CK_ENV``              -> ``production`` | ``staging`` | ``development`` (default ``development``)

Fail-fast contract: when ``CK_ENV=production`` the app refuses to construct
(raises ``GatewayConfigError``) unless the tenant file, the principal file, and
the CORS allowlist are all present and non-empty. This makes a misconfigured
production deploy crash on startup — and Railway's healthcheck never goes green —
rather than silently serving an open or empty Gateway.
"""

from __future__ import annotations

import os

from conqr_knowledge.gateway.app import create_app
from conqr_knowledge.gateway.audit import AuditLogger
from conqr_knowledge.gateway.auth import StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.ragflow_client import HttpRagflowClient

PRODUCTION_LIKE = {"production", "prod", "staging", "production-staging"}


class GatewayConfigError(RuntimeError):
    """Raised when a production-like Gateway is missing required configuration."""


def _is_production(env: dict[str, str] | None = None) -> bool:
    env = env if env is not None else dict(os.environ)
    return env.get("CK_ENV", "development").strip().lower() in PRODUCTION_LIKE


def _cors_origins(env: dict[str, str]) -> list[str]:
    raw = env.get("CK_CORS_ALLOW_ORIGINS", "")
    return [o.strip() for o in raw.split(",") if o.strip()]


def build_app(env: dict[str, str] | None = None):
    """Construct the Gateway from the environment. Fail-fast in production."""
    env = env if env is not None else dict(os.environ)
    production = _is_production(env)

    tenants_file = env.get("CK_TENANTS_FILE")
    principals_file = env.get("CK_PRINCIPALS_FILE")
    cors_origins = _cors_origins(env)

    registry = TenantRegistry.from_file(tenants_file) if tenants_file else TenantRegistry({})
    resolver = StaticPrincipalResolver.from_file(principals_file) if principals_file else StaticPrincipalResolver({})

    if production:
        missing: list[str] = []
        if not tenants_file:
            missing.append("CK_TENANTS_FILE")
        elif len(registry) == 0:
            missing.append("CK_TENANTS_FILE (file present but no tenants configured)")
        if not principals_file:
            missing.append("CK_PRINCIPALS_FILE")
        elif len(resolver) == 0:
            missing.append("CK_PRINCIPALS_FILE (file present but no principals configured)")
        if not cors_origins:
            missing.append("CK_CORS_ALLOW_ORIGINS")
        if missing:
            raise GatewayConfigError(
                "Knowledge Gateway refusing to start in production (CK_ENV="
                f"{env.get('CK_ENV')}): missing/empty required config -> {', '.join(missing)}"
            )

    return create_app(
        registry,
        resolver,
        HttpRagflowClient(),
        audit=AuditLogger(),
        cors_origins=cors_origins or None,
    )


app = build_app()
