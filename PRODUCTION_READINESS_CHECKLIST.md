# ConqrAI Knowledge OS — Production Readiness Checklist

Legend: ✅ done & verified offline · 🟡 implemented, awaiting live execution ·
⬜ not started / live-only · ❌ blocker.

**Go-live rule (binding):** No customer production until every item in
*Security*, *Validation gates*, and *Persistence/DR* is ✅ **and executed live**.
A single red leakage gate blocks ship.

---

## 1. Build & artifacts
- [✅] Gateway builds & starts with uvicorn (`conqr_knowledge.gateway.main:app`) — 249 offline tests green, app imports, routes present.
- [✅] Production fail-fast verified: Gateway refuses to start without `CK_TENANTS_FILE`/`CK_PRINCIPALS_FILE`/`CK_CORS_ALLOW_ORIGINS`.
- [✅] Gateway MCP tool implemented; offline leakage/override tests green.
- [✅] `deploy/railway/` split topology (api/worker separate by default).
- [❌] **Custom ConqrAI RAGFlow v0.26.0 image built & pushed** (stock image lacks `/v1/health/ready` + prod secret-refusal). Submodule URL still a placeholder.
- [🟡] Gateway secret files (`tenants.json`, `principals.json`) authored & mounted (live).

## 2. Security (PHASE C)
- [✅] `REGISTER_ENABLED=0` set in scaffold.
- [✅] `RAGFLOW_DEPLOYMENT_MODE=production`, `RAGFLOW_DEV=0` set.
- [✅] `RAGFLOW_SECRET_KEY` mandatory (`generate:true`; fork entrypoint refuses default).
- [✅] `CORS_ALLOW_ORIGINS` / `CK_CORS_ALLOW_ORIGINS` = explicit allowlist, no wildcard.
- [✅] **No default datastore passwords** — all `generate:true`; baked-in `infini_rag_flow` defaults removed vs the atoolz template.
- [✅] Secrets cannot be committed (`.gitignore`: `tenants.json`, `principals.json`, `secrets/`, `.env*`, `*.key`, `*.pem`).
- [✅] Only the Gateway is public; RAGFlow UI/API/MCP, DB, Redis, ES, object store private.
- [✅] Audit logging: retrieval (principal, filters, mandatory filters, source ids, latency), denials (auth/unknown-tenant/invalid-metadata/**filter-bypass attempt**), ingest.
- [🟡] **Dangerous tools disabled/sandboxed** — `code_exec`/`exesql`/agent code tools are unreachable via the Gateway (Gateway calls only `/api/v1/retrieval` + document endpoints) and the **sandbox profile is NOT enabled** (`SANDBOX_ENABLED` unset). *Verify live:* the RAGFlow API token issued to the Gateway is least-privilege, and no agent/canvas execution endpoint is reachable.
- [⬜] RAGFlow API token scoped/rotated; TTL policy (later sprint: Gateway JWT/IdP).

## 3. Validation gates (PHASE D/E/F/G) — all live-only
- [🟡] RAGFlow private API (`validate_ragflow_api.py`) — script ready, **NOT RUN**.
- [🟡] Gateway REST (`validate_gateway_rest.py`) — ready, **NOT RUN**.
- [🟡] Gateway MCP (`validate_gateway_mcp.py`) — ready, **NOT RUN**.
- [🟡] Agent over MCP only (`agent_scenario_runner.py`) — ready, **NOT RUN**.
- [🟡] **Leakage/filter gate** (`run_leakage_gate.sh`): `leakage_rate==0` AND `filter_correctness==1.0` AND per-dimension (tenant/workspace/visibility/sensitivity/lifecycle/source_owner/product_scope) == 0 — ready, **NOT RUN**. *(Offline fixture proves the logic; live numbers pending.)*

## 4. Persistence & DR (PHASE H) — all live-only
- [✅] **Object storage = external Backblaze B2** (`STORAGE_IMPL=AWS_S3`); no Railway `minio` service / `minio_data` volume in production; no customer/native file on a Railway volume. *(Config done; live B2 I/O test pending.)*
- [🟡] **B2 upload + read test passes** (`validate_backblaze_storage.py`: list/write/read/list with the bucket-restricted app key) — **NOT RUN**.
- [🟡] **Redeploy-survival test passes** — uploaded B2 object still retrievable after `railway redeploy` (`persistence_check.sh` + `S3_VERIFY_KEY`) — **NOT RUN**.
- [🟡] **Delete behavior matches the chosen policy** — `B2_EXPECT_DELETE=true` ⇒ hard delete physically removes the object; unset ⇒ unpublish/archive **retains** it — **NOT RUN**.
- [🟡] **Separate buckets per environment** (`conqrai-knowledge-prod-staging` ≠ `conqrai-knowledge-prod`), each with its own **bucket-restricted** B2 Application Key (not master) — set live, verify with the B2 script.
- [🟡] Restart/redeploy every Railway service → MySQL/ES/Redis data persists — **NOT RUN**.
- [⬜] Restore from backup into a NEW Railway environment (MySQL/ES); B2 versioning restores objects — **NOT RUN**.
- [⬜] Reindex/rebuild ES from source of truth (MySQL + B2 raw files) — **NOT RUN**.
- [⬜] RPO/RTO documented & met incl. B2 (`BACKUP_RESTORE_RUNBOOK.md`).
- [❌] **No customer uploads until the B2 upload/read, redeploy-survival, and delete-policy tests pass LIVE.**

## 5. Quality (report-only, not blocking ship)
- [🟡] recall@3/5/10, MRR, nDCG, citation_precision, latency p50/p95, error_rate — measured live via the eval harness.

---

### Current verdict: **NO — not production-ready (yet).**
Implementation is in place and offline-verified; **go-live is blocked** on: (1)
custom fork image, (2) live execution of the leakage/API/MCP/agent gates, (3)
backup/restore + persistence drills, (4) **live Backblaze B2 upload/retrieve/
delete + redeploy-survival tests** (object storage is now B2 — config done, live
proof pending). Re-evaluate to **YES with restrictions** once §2–§4 pass live.
