"""FastAPI Gateway app.

`create_app(registry, resolver, client, ...)` is a factory so tests can inject
fakes and production (``main.py``) can wire env-backed implementations. There is
no insecure direct path to RAGFlow — every retrieval goes through `retrieve()`
with mandatory filters, and every governed action is audit-logged.
"""

from __future__ import annotations

import time

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from conqr_knowledge.gateway.audit import AuditLogger
from conqr_knowledge.gateway.auth import AuthError, StaticPrincipalResolver, parse_bearer
from conqr_knowledge.gateway.config import TenantNotConfigured, TenantRegistry
from conqr_knowledge.gateway.models import IngestRequest, Principal, RetrievalResponse, RetrieveRequest
from conqr_knowledge.gateway.ragflow_client import RagflowClient
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata import MetadataValidationError, to_meta_fields, validate_metadata

# Isolation fields a caller must never set — the Gateway derives them from the
# authenticated Principal. If one shows up in a request body, pydantic rejects it
# (models use extra="forbid"); we additionally audit it as a bypass attempt.
ISOLATION_FIELDS = {"tenant_id", "lifecycle_state", "sensitivity", "visibility", "owner", "team", "workspace_id"}


def create_app(
    registry: TenantRegistry,
    resolver: StaticPrincipalResolver,
    client: RagflowClient,
    *,
    audit: AuditLogger | None = None,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    app = FastAPI(title="Conqr Knowledge Gateway", version="0.3.0")
    audit = audit or AuditLogger()

    # CORS is restricted to an explicit allowlist (the ConqrAI app/admin origins).
    # No wildcard. Browsers never reach RAGFlow — only this Gateway.
    if cors_origins:
        from fastapi.middleware.cors import CORSMiddleware

        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.exception_handler(RequestValidationError)
    async def _on_validation_error(request: Request, exc: RequestValidationError):
        # Surface (and audit) attempts to smuggle isolation fields into a request.
        smuggled = sorted(
            {
                str(loc)
                for err in exc.errors()
                if err.get("type") == "extra_forbidden"
                for loc in err.get("loc", ())
                if str(loc) in ISOLATION_FIELDS
            }
        )
        if smuggled:
            audit.denied("filter_bypass_attempt", detail=f"forbidden fields: {','.join(smuggled)}")
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    def principal_from_header(authorization: str | None = Header(default=None)) -> Principal:
        try:
            return resolver.resolve(parse_bearer(authorization))
        except AuthError as exc:
            audit.denied("auth_failure", detail=str(exc))
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    def target_for(principal: Principal):
        try:
            return registry.get(principal.tenant_id)
        except TenantNotConfigured as exc:
            audit.denied("unknown_tenant", principal=principal, detail=str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.post("/v1/retrieve", response_model=RetrievalResponse)
    def v1_retrieve(req: RetrieveRequest, principal: Principal = Depends(principal_from_header)) -> RetrievalResponse:
        target = target_for(principal)
        t0 = time.perf_counter()
        resp = retrieve(principal, req, client=client, target=target)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        audit.retrieval(
            principal, req, result_count=resp.total, chunks=resp.chunks, latency_ms=latency_ms, transport="rest"
        )
        return resp

    @app.post("/v1/ingest")
    def v1_ingest(payload: IngestRequest, principal: Principal = Depends(principal_from_header)) -> dict:
        try:
            md = validate_metadata(payload.metadata)
        except MetadataValidationError as exc:
            audit.denied("metadata_invalid", principal=principal, detail=str(exc.errors))
            raise HTTPException(status_code=422, detail=exc.errors) from exc
        target = target_for(principal)
        result = client.set_doc_metadata(target, payload.dataset_id, payload.document_id, to_meta_fields(md))
        audit.ingest(principal, dataset_id=payload.dataset_id, document_id=payload.document_id)
        return result

    return app
