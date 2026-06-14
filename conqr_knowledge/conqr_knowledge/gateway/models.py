"""Gateway data models.

`RetrieveRequest` uses `extra="forbid"` so a caller cannot smuggle
`tenant_id`, `lifecycle_state`, `sensitivity`, `visibility`, `owner`, `team`,
or `workspace_id` into a query — those are set by the Gateway from the
authenticated `Principal`, never by the caller. This is a first concrete
anti-leakage control.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from conqr_knowledge.metadata.enums import ProductScope, Sensitivity, SourceOwner, SourceType


class RagflowTarget(BaseModel):
    """Per-tenant RAGFlow connection (held only by the Gateway)."""

    base_url: str
    api_token: str
    dataset_ids: list[str] = Field(default_factory=list)


class Principal(BaseModel):
    """The authenticated ConqrAI identity a retrieval runs as."""

    tenant_id: str
    user_id: str
    role: str = "viewer"  # viewer | contributor | agent | admin (not deeply enforced in Sprint 2)
    team: str | None = None
    workspace_id: str | None = None
    clearance: Sensitivity = Sensitivity.internal
    allowed_source_owners: list[SourceOwner] | None = None  # None = no source restriction


class RetrieveRequest(BaseModel):
    """Public retrieval request. Note the absence of any isolation field."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    product_scope: list[ProductScope] | None = None
    source_owner: list[SourceOwner] | None = None
    source_type: list[SourceType] | None = None
    tags: list[str] | None = None
    top_k: int = Field(default=10, ge=1, le=100)
    similarity_threshold: float = Field(default=0.2, ge=0.0, le=1.0)
    vector_similarity_weight: float = Field(default=0.3, ge=0.0, le=1.0)
    reranker: str | None = None  # RAGFlow rerank model id; None = no reranking


class IngestRequest(BaseModel):
    """Minimal write path so metadata validation is enforced at an API edge."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    document_id: str
    metadata: dict


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str | None = None
    source_owner: str | None = None
    source_type: str | None = None
    source_id: str | None = None
    source_url: str | None = None
    page: int | None = None
    position: list | None = None
    similarity: float | None = None


class RetrievalResponse(BaseModel):
    total: int
    chunks: list[dict]
    citations: list[Citation]
    # Optional Gateway-reranker status for this retrieval (None when no reranker ran).
    reranker: dict | None = None
