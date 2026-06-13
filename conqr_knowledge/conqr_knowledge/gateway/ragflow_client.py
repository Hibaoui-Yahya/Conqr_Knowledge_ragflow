"""HTTP client to the headless RAGFlow engine.

`httpx` is imported lazily so unit tests (which inject a fake client) don't
require it. Auth is per-tenant Bearer `APIToken`.
"""

from __future__ import annotations

from typing import Any, Protocol

from conqr_knowledge.gateway.models import RagflowTarget


class RagflowClient(Protocol):
    def retrieve(self, target: RagflowTarget, body: dict[str, Any]) -> dict[str, Any]: ...

    def set_doc_metadata(
        self, target: RagflowTarget, dataset_id: str, doc_id: str, meta_fields: dict[str, Any]
    ) -> dict[str, Any]: ...


class HttpRagflowClient:
    def __init__(self, timeout: float = 15.0):
        self._timeout = timeout

    def _headers(self, target: RagflowTarget) -> dict[str, str]:
        return {"Authorization": f"Bearer {target.api_token}"}

    def retrieve(self, target: RagflowTarget, body: dict[str, Any]) -> dict[str, Any]:
        import httpx

        url = f"{target.base_url.rstrip('/')}/api/v1/retrieval"
        last_exc: Exception | None = None
        for attempt in range(2):  # one retry on 5xx
            resp = httpx.post(url, json=body, headers=self._headers(target), timeout=self._timeout)
            if resp.status_code >= 500 and attempt == 0:
                last_exc = httpx.HTTPStatusError("5xx", request=resp.request, response=resp)
                continue
            resp.raise_for_status()
            return resp.json()
        raise last_exc  # pragma: no cover

    def set_doc_metadata(
        self, target: RagflowTarget, dataset_id: str, doc_id: str, meta_fields: dict[str, Any]
    ) -> dict[str, Any]:
        import httpx

        url = f"{target.base_url.rstrip('/')}/api/v1/datasets/{dataset_id}/documents/{doc_id}"
        resp = httpx.patch(url, json={"meta_fields": meta_fields}, headers=self._headers(target), timeout=self._timeout)
        resp.raise_for_status()
        return resp.json()
