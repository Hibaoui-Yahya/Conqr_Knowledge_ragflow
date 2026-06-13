"""FastAPI Gateway app.

`create_app(registry, resolver, client)` is a factory so tests can inject fakes
and production can wire env-backed implementations. There is no insecure direct
path to RAGFlow — every retrieval goes through `retrieve()` with mandatory
filters.
"""

from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException

from conqr_knowledge.gateway.auth import AuthError, StaticPrincipalResolver, parse_bearer
from conqr_knowledge.gateway.config import TenantNotConfigured, TenantRegistry
from conqr_knowledge.gateway.models import IngestRequest, Principal, RetrievalResponse, RetrieveRequest
from conqr_knowledge.gateway.ragflow_client import RagflowClient
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata import MetadataValidationError, to_meta_fields, validate_metadata


def create_app(registry: TenantRegistry, resolver: StaticPrincipalResolver, client: RagflowClient) -> FastAPI:
    app = FastAPI(title="Conqr Knowledge Gateway", version="0.2.0")

    def principal_from_header(authorization: str | None = Header(default=None)) -> Principal:
        try:
            return resolver.resolve(parse_bearer(authorization))
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    def target_for(principal: Principal):
        try:
            return registry.get(principal.tenant_id)
        except TenantNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.post("/v1/retrieve", response_model=RetrievalResponse)
    def v1_retrieve(req: RetrieveRequest, principal: Principal = Depends(principal_from_header)) -> RetrievalResponse:
        target = target_for(principal)
        return retrieve(principal, req, client=client, target=target)

    @app.post("/v1/ingest")
    def v1_ingest(payload: IngestRequest, principal: Principal = Depends(principal_from_header)) -> dict:
        try:
            md = validate_metadata(payload.metadata)
        except MetadataValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors) from exc
        target = target_for(principal)
        return client.set_doc_metadata(target, payload.dataset_id, payload.document_id, to_meta_fields(md))

    return app
