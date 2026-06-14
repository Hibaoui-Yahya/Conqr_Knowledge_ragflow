"""Structured audit logging for the Knowledge Gateway (PHASE C).

Every governed action emits one JSON line to the ``conqr.audit`` logger (stdout
by default, which Railway captures). The record answers *who* asked *what*, with
*which filters*, and *what came back* — plus an explicit trail of denied or
bypass attempts. This is the evidence the leakage/agent gates inspect.

Hard rules:
- Never log secrets (tokens, RAGFlow API keys, passwords) or full chunk content.
- Always log the principal identity, tenant/workspace, the resolved isolation
  filters, the source ids returned, and the outcome.
- Denials (auth failure, unknown tenant, invalid metadata, filter-bypass
  attempt) are logged at WARNING so they are easy to alert on.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from conqr_knowledge.gateway.models import Principal, RetrieveRequest

AUDIT_LOGGER_NAME = "conqr.audit"


def _principal_view(principal: Principal | None) -> dict[str, Any]:
    """Non-secret identity fields. The bearer token is never included."""
    if principal is None:
        return {}
    return {
        "tenant_id": principal.tenant_id,
        "user_id": principal.user_id,
        "role": principal.role,
        "team": principal.team,
        "workspace_id": principal.workspace_id,
        "clearance": str(principal.clearance),
    }


def _request_view(req: RetrieveRequest | None) -> dict[str, Any]:
    if req is None:
        return {}
    return {
        "product_scope": [str(p) for p in req.product_scope] if req.product_scope else None,
        "source_owner": [str(s) for s in req.source_owner] if req.source_owner else None,
        "source_type": [str(s) for s in req.source_type] if req.source_type else None,
        "tags": list(req.tags) if req.tags else None,
        "top_k": req.top_k,
    }


def _source_ids(chunks: list[dict]) -> list[str]:
    out: list[str] = []
    for c in chunks:
        meta = c.get("metadata") or {}
        sid = meta.get("source_id") or c.get("document_id")
        if sid:
            out.append(str(sid))
    return out


class AuditLogger:
    """Thin wrapper over a stdlib logger emitting one JSON object per event.

    Injectable so tests can capture records; in production ``main.py`` builds the
    default (stdout) instance.
    """

    def __init__(self, logger: logging.Logger | None = None, *, channel: str = "gateway"):
        self._log = logger or logging.getLogger(AUDIT_LOGGER_NAME)
        self._channel = channel

    def _emit(self, level: int, event: str, **fields: Any) -> None:
        record = {"audit": True, "channel": self._channel, "event": event, **fields}
        # default=str so enums/UUIDs/etc never break the line; sorted for stable diffs.
        self._log.log(level, json.dumps(record, default=str, sort_keys=True))

    # -- successful governed actions -------------------------------------------
    def retrieval(
        self,
        principal: Principal,
        req: RetrieveRequest,
        *,
        result_count: int,
        chunks: list[dict],
        latency_ms: float | None = None,
        transport: str = "rest",
    ) -> None:
        self._emit(
            logging.INFO,
            "retrieval",
            transport=transport,
            principal=_principal_view(principal),
            filters=_request_view(req),
            mandatory_filters=["tenant_id", "lifecycle_state", "sensitivity", "visibility_scopes"],
            result_count=result_count,
            source_ids=_source_ids(chunks),
            latency_ms=round(latency_ms, 1) if latency_ms is not None else None,
        )

    def ingest(self, principal: Principal, *, dataset_id: str, document_id: str) -> None:
        self._emit(
            logging.INFO,
            "ingest",
            principal=_principal_view(principal),
            dataset_id=dataset_id,
            document_id=document_id,
        )

    # -- denials / bypass attempts (WARNING so they alert) ---------------------
    def denied(
        self,
        reason: str,
        *,
        principal: Principal | None = None,
        detail: str | None = None,
        transport: str = "rest",
    ) -> None:
        self._emit(
            logging.WARNING,
            "denied",
            reason=reason,
            transport=transport,
            principal=_principal_view(principal),
            detail=detail,
        )
