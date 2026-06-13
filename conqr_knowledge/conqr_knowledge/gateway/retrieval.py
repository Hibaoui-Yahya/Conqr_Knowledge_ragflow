"""Retrieve-and-merge: one RAGFlow call per visibility scope, then dedup/rank.

`document_ids` is intentionally never sent so that `metadata_condition` is
applied by RAGFlow (per chunk_api.py:310, the filter only runs when
`document_ids` is empty).
"""

from __future__ import annotations

from conqr_knowledge.gateway.citations import normalize_citations
from conqr_knowledge.gateway.filters import build_query_conditions, to_metadata_condition
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrievalResponse, RetrieveRequest
from conqr_knowledge.metadata.enums import LifecycleState

# Metadata returned per chunk so the Gateway can build provenance citations and
# verify filter correctness in the eval harness.
METADATA_FIELDS = [
    "source_owner",
    "source_type",
    "source_id",
    "source_url",
    "tenant_id",
    "lifecycle_state",
    "visibility",
    "sensitivity",
    "product_scope",
    "workspace_id",
    "team",
    "owner",
]


def _body(target: RagflowTarget, req: RetrieveRequest, metadata_condition: dict) -> dict:
    return {
        "dataset_ids": target.dataset_ids,
        "question": req.question,
        "metadata_condition": metadata_condition,
        "page_size": req.top_k,
        "similarity_threshold": req.similarity_threshold,
        "vector_similarity_weight": 0.3,
        "include_metadata": True,
        "metadata_fields": METADATA_FIELDS,
        # NOTE: document_ids omitted so metadata_condition is applied.
    }


def retrieve(
    principal: Principal,
    req: RetrieveRequest,
    *,
    client,
    target: RagflowTarget,
    allow_states: list[LifecycleState] | None = None,
) -> RetrievalResponse:
    """Run one filtered retrieval per entitled scope; merge, dedup, rank, truncate."""
    merged: dict[str, dict] = {}
    for conditions in build_query_conditions(principal, req, allow_states):
        body = _body(target, req, to_metadata_condition(conditions))
        raw = client.retrieve(target, body)
        for chunk in (raw.get("data") or {}).get("chunks", []) or []:
            cid = chunk.get("id")
            if cid is None:
                continue
            prev = merged.get(cid)
            if prev is None or (chunk.get("similarity") or 0.0) > (prev.get("similarity") or 0.0):
                merged[cid] = chunk

    ranked = sorted(merged.values(), key=lambda c: c.get("similarity") or 0.0, reverse=True)[: req.top_k]
    return RetrievalResponse(total=len(ranked), chunks=ranked, citations=normalize_citations(ranked))
