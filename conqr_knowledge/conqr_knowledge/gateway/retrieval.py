"""Retrieve-and-merge: one RAGFlow call per visibility scope, then dedup/rank.

`document_ids` is intentionally never sent so that `metadata_condition` is
applied by RAGFlow (per chunk_api.py:310, the filter only runs when
`document_ids` is empty).
"""

from __future__ import annotations

from conqr_knowledge.gateway.citations import normalize_citations
from conqr_knowledge.gateway.filters import build_query_conditions, to_metadata_condition
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrievalResponse, RetrieveRequest
from conqr_knowledge.gateway.reranker import NoopReranker, Reranker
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
    # governance / freshness fields — enable the metadata-quality & freshness KPIs
    "created_by",
    "content_hash",
    "version",
    "sync_mode",
    "sync_status",
    "source_updated_at",
    "indexed_at",
    "last_synced_at",
    "tags",
]


def _body(target: RagflowTarget, req: RetrieveRequest, metadata_condition: dict) -> dict:
    body = {
        "dataset_ids": target.dataset_ids,
        "question": req.question,
        "metadata_condition": metadata_condition,
        "page_size": req.top_k,
        "similarity_threshold": req.similarity_threshold,
        "vector_similarity_weight": req.vector_similarity_weight,
        "include_metadata": True,
        "metadata_fields": METADATA_FIELDS,
        # NOTE: document_ids omitted so metadata_condition is applied.
    }
    if req.reranker:
        body["rerank_id"] = req.reranker
    return body


def retrieve(
    principal: Principal,
    req: RetrieveRequest,
    *,
    client,
    target: RagflowTarget,
    allow_states: list[LifecycleState] | None = None,
    reranker: Reranker | None = None,
    doc_meta_cache: dict[str, dict] | None = None,
) -> RetrievalResponse:
    """Run one filtered retrieval per entitled scope; merge, dedup, rank, truncate.

    ``reranker`` (optional) reorders the merged candidates before the final top-k
    cut. ``doc_meta_cache`` (optional) is a per-run cache so document metadata is
    enriched from the engine once per dataset rather than once per query.
    """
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

    candidates = sorted(merged.values(), key=lambda c: c.get("similarity") or 0.0, reverse=True)
    # Reranking sees ONLY these candidates — i.e. chunks the Gateway already
    # authorized — so unauthorized content is never sent to an external reranker.
    outcome = (reranker or NoopReranker()).run(req.question, candidates, top_k=req.top_k)
    ranked = outcome.chunks
    _enrich_metadata(ranked, client, target, cache=doc_meta_cache)
    return RetrievalResponse(
        total=len(ranked),
        chunks=ranked,
        citations=normalize_citations(ranked),
        reranker=outcome.as_dict(),
    )


def _dataset_doc_meta(client, target: RagflowTarget, cache: dict[str, dict] | None) -> dict[str, dict]:
    """document_id -> meta_fields across the target's datasets, cached per dataset.

    With a shared ``cache`` (one per baseline run), each dataset's document list is
    fetched from the engine at most once for the whole run.
    """
    doc_meta: dict[str, dict] = {}
    for dataset_id in target.dataset_ids:
        if cache is not None and dataset_id in cache:
            doc_meta.update(cache[dataset_id])
            continue
        listed = client.list_documents_meta(target, dataset_id)
        if cache is not None:
            cache[dataset_id] = listed
        doc_meta.update(listed)
    return doc_meta


def _enrich_metadata(chunks: list[dict], client, target: RagflowTarget, *, cache: dict[str, dict] | None = None) -> None:
    """Fill chunk['metadata'] from the document record when the engine omits it.

    RAGFlow 0.26.0's retrieval response leaves per-chunk `metadata` null even with
    `include_metadata=true`; doc-level filtering still works. We resolve provenance
    (and the data `filter_correctness` checks) from document_id. No-op when chunks
    already carry metadata (e.g. unit tests / future engine versions).

    ``cache`` (a per-run dict) avoids re-listing the same dataset's documents on
    every query — the dominant cost of the multi-scope merge at scale.
    """
    if all(c.get("metadata") for c in chunks):
        return
    if not hasattr(client, "list_documents_meta"):
        return
    try:
        doc_meta = _dataset_doc_meta(client, target, cache)
    except Exception:  # enrichment is best-effort — never break retrieval
        return
    for c in chunks:
        if not c.get("metadata"):
            c["metadata"] = doc_meta.get(c.get("document_id"), {})
