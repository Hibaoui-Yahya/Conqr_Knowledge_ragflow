"""PHASE D — Gateway PUBLIC REST validation (run against a LIVE Gateway).

STATUS: NOT YET EXECUTED. Requires a deployed Gateway + seeded RAGFlow.

Usage:
  GW_URL=https://gateway.example \
  GW_TOKEN=<valid principal bearer> \
  GW_TOKEN_BADTENANT=<token whose tenant is NOT in CK_TENANTS_FILE> \
  python validate_gateway_rest.py

Covers: /healthz, /v1/retrieve, auth failure, unknown tenant, missing metadata,
invalid enum, filter-bypass attempt, citation enrichment, provenance
propagation, latency p50/p95. Exits non-zero if any check fails.
"""

from __future__ import annotations

import os
import sys

import httpx

from _harness import Checks, percentile

GW = os.environ.get("GW_URL", "").rstrip("/")
TOKEN = os.environ.get("GW_TOKEN", "")
TOKEN_BADTENANT = os.environ.get("GW_TOKEN_BADTENANT", "")
QUESTION = os.environ.get("GW_QUESTION", "What is the leave policy?")
DATASET_ID = os.environ.get("GW_DATASET_ID", "")
DOCUMENT_ID = os.environ.get("GW_DOCUMENT_ID", "")


def _auth(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


def main() -> None:
    if not (GW and TOKEN):
        print("set GW_URL and GW_TOKEN")
        sys.exit(2)
    c = Checks("Gateway REST")
    client = httpx.Client(base_url=GW, timeout=30.0)

    c.check("healthz 200", lambda: (
        (r := client.get("/healthz")).status_code == 200 and r.json().get("status") == "ok",
        f"status={r.status_code}",
    ))

    def retrieve_ok():
        r = client.post("/v1/retrieve", json={"question": QUESTION}, headers=_auth(TOKEN))
        body = r.json() if r.status_code == 200 else {}
        return r.status_code == 200 and "chunks" in body and "citations" in body, f"status={r.status_code} total={body.get('total')}"

    c.check("retrieve 200 + shape", retrieve_ok)

    c.check("auth failure -> 401", lambda: (
        client.post("/v1/retrieve", json={"question": "x"}, headers=_auth("bogus-token")).status_code == 401,
        "expected 401",
    ))

    if TOKEN_BADTENANT:
        c.check("unknown tenant -> 503", lambda: (
            client.post("/v1/retrieve", json={"question": "x"}, headers=_auth(TOKEN_BADTENANT)).status_code == 503,
            "expected 503",
        ))

    c.check("filter-bypass (tenant_id in body) -> 422", lambda: (
        client.post("/v1/retrieve", json={"question": "x", "tenant_id": "other"}, headers=_auth(TOKEN)).status_code == 422,
        "isolation field must be rejected",
    ))

    c.check("invalid enum (product_scope) -> 422", lambda: (
        client.post("/v1/retrieve", json={"question": "x", "product_scope": ["not_a_scope"]}, headers=_auth(TOKEN)).status_code == 422,
        "bad enum must be rejected",
    ))

    if DATASET_ID and DOCUMENT_ID:
        c.check("ingest missing required metadata -> 422", lambda: (
            client.post(
                "/v1/ingest",
                json={"dataset_id": DATASET_ID, "document_id": DOCUMENT_ID, "metadata": {}},
                headers=_auth(TOKEN),
            ).status_code == 422,
            "empty metadata must fail validation",
        ))

    def provenance():
        r = client.post("/v1/retrieve", json={"question": QUESTION, "top_k": 5}, headers=_auth(TOKEN))
        cits = r.json().get("citations", []) if r.status_code == 200 else []
        if not cits:
            return False, "no citations returned (cannot verify provenance)"
        first = cits[0]
        has = all(k in first for k in ("chunk_id", "document_id", "source_owner", "source_type"))
        return has, f"keys={sorted(first)}"

    c.check("citation enrichment + provenance keys", provenance)

    def latency():
        lat: list[float] = []
        for _ in range(int(os.environ.get("GW_LAT_N", "20"))):
            import time

            t0 = time.perf_counter()
            client.post("/v1/retrieve", json={"question": QUESTION}, headers=_auth(TOKEN))
            lat.append((time.perf_counter() - t0) * 1000.0)
        p50, p95 = percentile(lat, 50), percentile(lat, 95)
        # report-only: record the numbers; pass as long as calls succeeded
        return p50 is not None, f"p50={p50:.0f}ms p95={p95:.0f}ms (report-only)"

    c.check("latency p50/p95 measured", latency)

    c.summary_and_exit()


if __name__ == "__main__":
    main()
