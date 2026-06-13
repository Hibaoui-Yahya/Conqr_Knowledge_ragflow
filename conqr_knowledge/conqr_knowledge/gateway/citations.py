"""Citation normalization.

Reads each chunk's `metadata` dict (populated because the Gateway requests
`include_metadata=true` + `metadata_fields`) and produces a stable citation
carrying provenance. `source_url` is present only when it was stored at
ingest; RAGFlow has no native URL field.
"""

from __future__ import annotations

from conqr_knowledge.gateway.models import Citation


def _page_from_positions(positions) -> int | None:
    if positions and isinstance(positions[0], (list, tuple)) and positions[0]:
        first = positions[0][0]
        if isinstance(first, int):
            return first
    return None


def normalize_citations(chunks: list[dict]) -> list[Citation]:
    citations: list[Citation] = []
    for ch in chunks:
        meta = ch.get("metadata") or {}
        positions = ch.get("positions") or []
        citations.append(
            Citation(
                chunk_id=ch.get("id", ""),
                document_id=ch.get("document_id", ""),
                document_name=ch.get("document_keyword"),
                source_owner=meta.get("source_owner"),
                source_type=meta.get("source_type"),
                source_id=meta.get("source_id"),
                source_url=meta.get("source_url"),
                page=_page_from_positions(positions),
                position=positions[0] if positions else None,
                similarity=ch.get("similarity"),
            )
        )
    return citations
