"""PHASE D — RAGFlow PRIVATE API validation (run INSIDE Railway's private net).

STATUS: NOT YET EXECUTED. RAGFlow is private; run this via:
  railway run --service ragflow-api -- python validate_ragflow_api.py
or from another private service that can reach ragflow-api.railway.internal:9380.

Endpoint shapes follow RAGFlow http_api_reference (v0.26.0). Two are flagged as
"confirm-on-live" in the repo README (PATCH-vs-PUT for metadata; chunk
pagination); this script uses the verified routes and CONFIRM-marks the rest.

Usage:
  RAGFLOW_BASE=http://ragflow-api.railway.internal:9380 \
  RAGFLOW_API_TOKEN=<key> \
  SAMPLE_PDF=./sample.pdf \
  python validate_ragflow_api.py
"""

from __future__ import annotations

import os
import sys
import time

import httpx

from _harness import Checks

BASE = os.environ.get("RAGFLOW_BASE", "http://ragflow-api.railway.internal:9380").rstrip("/")
TOKEN = os.environ.get("RAGFLOW_API_TOKEN", "")
SAMPLE_PDF = os.environ.get("SAMPLE_PDF", "")


def _h() -> dict:
    return {"Authorization": f"Bearer {TOKEN}"}


def main() -> None:
    if not TOKEN:
        print("set RAGFLOW_API_TOKEN (and RAGFLOW_BASE if not the default internal host)")
        sys.exit(2)
    c = Checks("RAGFlow private API")
    client = httpx.Client(base_url=BASE, timeout=60.0)
    state: dict[str, str] = {}

    # RAGFlow v0.26.0 exposes a single health route at /v1/system/healthz
    # (verified in api/apps/backward_compat.py); there is no /v1/health/live|ready.
    c.check("system/healthz 200", lambda: (
        (r := client.get("/v1/system/healthz")).status_code == 200,
        f"status={r.status_code} body={r.text[:160]}",
    ))

    def create_dataset():
        r = client.post("/api/v1/datasets", json={"name": f"conqr-validate-{int(time.time())}"}, headers=_h())
        data = r.json().get("data") or {}
        state["dataset_id"] = data.get("id", "")
        return r.status_code == 200 and bool(state["dataset_id"]), f"dataset_id={state.get('dataset_id')}"

    c.check("create KB/dataset", create_dataset)

    def upload():
        if not (SAMPLE_PDF and os.path.exists(SAMPLE_PDF) and state.get("dataset_id")):
            return False, "SAMPLE_PDF missing or no dataset (skip-blocking)"
        with open(SAMPLE_PDF, "rb") as fh:
            r = client.post(
                f"/api/v1/datasets/{state['dataset_id']}/documents",
                files={"file": (os.path.basename(SAMPLE_PDF), fh, "application/pdf")},
                headers=_h(),
            )
        docs = (r.json().get("data") or [])
        state["doc_id"] = docs[0]["id"] if docs else ""
        return r.status_code == 200 and bool(state["doc_id"]), f"doc_id={state.get('doc_id')}"

    c.check("upload document", upload)

    def parse():
        if not state.get("doc_id"):
            return False, "no doc to parse"
        r = client.post(
            f"/api/v1/datasets/{state['dataset_id']}/chunks",
            json={"document_ids": [state["doc_id"]]},
            headers=_h(),
        )
        return r.status_code == 200, f"parse triggered status={r.status_code}"

    c.check("trigger parse/index", parse)

    def parse_done():
        if not state.get("doc_id"):
            return False, "no doc"
        for _ in range(60):  # up to ~2 min
            r = client.get(
                f"/api/v1/datasets/{state['dataset_id']}/documents",
                params={"id": state["doc_id"]}, headers=_h(),
            )
            docs = ((r.json().get("data") or {}).get("docs")) or []
            run = docs[0].get("run") if docs else None
            if str(run).upper() in {"DONE", "3"}:
                return True, "parse DONE"
            time.sleep(2)
        return False, "parse did not reach DONE in time"

    c.check("parse reaches DONE", parse_done)

    def list_chunks():
        if not state.get("doc_id"):
            return False, "no doc"
        r = client.get(
            f"/api/v1/datasets/{state['dataset_id']}/documents/{state['doc_id']}/chunks",
            params={"page": 1, "page_size": 100}, headers=_h(),
        )
        chunks = (r.json().get("data") or {}).get("chunks") or []
        return r.status_code == 200 and len(chunks) > 0, f"chunks={len(chunks)}"

    c.check("list chunks", list_chunks)

    def retrieval():
        if not state.get("dataset_id"):
            return False, "no dataset"
        r = client.post(
            "/api/v1/retrieval",
            json={"dataset_ids": [state["dataset_id"]], "question": "test", "page_size": 5},
            headers=_h(),
        )
        return r.status_code == 200, f"status={r.status_code}"

    c.check("retrieval", retrieval)

    def cleanup():
        ok = True
        if state.get("doc_id"):
            client.request("DELETE", f"/api/v1/datasets/{state['dataset_id']}/documents",
                           json={"ids": [state["doc_id"]]}, headers=_h())
        if state.get("dataset_id"):
            r = client.request("DELETE", "/api/v1/datasets", json={"ids": [state["dataset_id"]]}, headers=_h())
            ok = r.status_code == 200
        return ok, "doc + dataset deleted"

    c.check("delete document + dataset", cleanup)
    c.summary_and_exit()


if __name__ == "__main__":
    main()
