"""Gateway MCP tool logic (transport-agnostic, offline-testable).

``GatewayMCP.retrieve`` resolves an opaque bearer token to a Principal, builds a
``RetrieveRequest`` from ONLY the narrowing inputs, and calls the shared
``gateway.retrieve`` — so the leakage guarantees proven for the REST path hold
identically here. The function returns a plain JSON-serializable dict (what an
MCP tool result must be); ``server.py`` wraps it in a FastMCP tool.
"""

from __future__ import annotations

import time
from typing import Any

from conqr_knowledge.gateway.answerability import AnswerabilityConfig, is_answerable
from conqr_knowledge.gateway.audit import AuditLogger
from conqr_knowledge.gateway.auth import AuthError, StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantNotConfigured, TenantRegistry
from conqr_knowledge.gateway.models import RetrieveRequest
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import ProductScope, SourceOwner, SourceType

# How much chunk text to hand the agent for grounding (never the whole document).
_CONTENT_PREVIEW_CHARS = 1200

# Default retrieval precision for the agent path. 0.30 is the live-tuned best
# (below it the engine returns a low-similarity noise floor). Agents may override.
_DEFAULT_SIMILARITY_THRESHOLD = 0.30


class RetrieveToolError(Exception):
    """Raised for auth / tenant-config failures so the MCP layer returns a tool error."""


def _as_enum_list(values, enum):
    if not values:
        return None
    return [enum(v) for v in values]


def _result_row(chunk: dict) -> dict[str, Any]:
    meta = chunk.get("metadata") or {}
    content = chunk.get("content") or chunk.get("content_with_weight") or ""
    return {
        "chunk_id": chunk.get("id"),
        "document_id": chunk.get("document_id"),
        "document_name": chunk.get("document_keyword"),
        "content": content[:_CONTENT_PREVIEW_CHARS],
        "similarity": chunk.get("similarity"),
        "source_owner": meta.get("source_owner"),
        "source_type": meta.get("source_type"),
        "source_id": meta.get("source_id"),
        "source_url": meta.get("source_url"),
        "product_scope": meta.get("product_scope"),
    }


class GatewayMCP:
    """Bundles the resolver / registry / RAGFlow client / audit for the MCP tool."""

    def __init__(
        self,
        registry: TenantRegistry,
        resolver: StaticPrincipalResolver,
        client,
        *,
        audit: AuditLogger | None = None,
    ):
        self.registry = registry
        self.resolver = resolver
        self.client = client
        self.audit = audit or AuditLogger()

    def retrieve(
        self,
        *,
        token: str | None,
        question: str,
        product_scope: list[str] | None = None,
        source_owner: list[str] | None = None,
        source_type: list[str] | None = None,
        tags: list[str] | None = None,
        top_k: int = 10,
        similarity_threshold: float = _DEFAULT_SIMILARITY_THRESHOLD,
        vector_similarity_weight: float = 0.3,
        reranker: str | None = None,
        apply_answerability: bool = True,
        answerability_config: AnswerabilityConfig | None = None,
    ) -> dict[str, Any]:
        # 1) Authenticate. No anonymous access.
        try:
            principal = self.resolver.resolve(token or "")
        except AuthError as exc:
            self.audit.denied("auth_failure", detail=str(exc), transport="mcp")
            raise RetrieveToolError(f"unauthorized: {exc}") from exc

        # 2) Build a request from narrowing inputs ONLY. RetrieveRequest forbids
        #    isolation fields, so an agent literally cannot widen its scope.
        req = RetrieveRequest(
            question=question,
            product_scope=_as_enum_list(product_scope, ProductScope),
            source_owner=_as_enum_list(source_owner, SourceOwner),
            source_type=_as_enum_list(source_type, SourceType),
            tags=tags,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            vector_similarity_weight=vector_similarity_weight,
            reranker=reranker,
        )

        # 3) Resolve the tenant's RAGFlow target (held only by the Gateway).
        try:
            target = self.registry.get(principal.tenant_id)
        except TenantNotConfigured as exc:
            self.audit.denied("unknown_tenant", principal=principal, detail=str(exc), transport="mcp")
            raise RetrieveToolError(f"tenant not configured: {exc}") from exc

        # 4) Governed retrieval (identical to REST).
        t0 = time.perf_counter()
        resp = retrieve(principal, req, client=self.client, target=target)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        self.audit.retrieval(
            principal, req, result_count=resp.total, chunks=resp.chunks, latency_ms=latency_ms, transport="mcp"
        )

        # 5) Answerability: chunks may be semantically near yet not answer the
        #    question. When so, return insufficient_evidence so the agent refuses
        #    rather than confidently citing non-answer-bearing text. Conservative:
        #    answerable=True whenever it cannot tell, so genuine hits aren't refused.
        if apply_answerability:
            verdict = is_answerable(question, resp.chunks, config=answerability_config)
            answerable = verdict.answerable
            answerability_reason = verdict.reason
        else:
            answerable, answerability_reason = True, "not_checked"

        status = "ok" if (resp.total > 0 and answerable) else "insufficient_evidence"
        return {
            "status": status,
            "total": resp.total,
            "tenant_id": principal.tenant_id,
            "answerable": answerable,
            "answerability_reason": answerability_reason,
            "results": [_result_row(c) for c in resp.chunks],
            "citations": [c.model_dump() for c in resp.citations],
            "guidance": (
                "Answer ONLY from results and cite them. If status is "
                "insufficient_evidence, say you don't have enough information."
            ),
        }


def knowledge_retrieve(gateway: GatewayMCP, **kwargs) -> dict[str, Any]:
    """Module-level convenience wrapper (used by the server + tests)."""
    return gateway.retrieve(**kwargs)
