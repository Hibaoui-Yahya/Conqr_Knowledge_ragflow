# ConqrAI Knowledge OS — Production Readiness Checklist

Legend: ✅ done & verified offline · 🟡 implemented, awaiting live execution ·
⬜ not started / live-only · ❌ blocker.

**Go-live rule (binding):** No customer production until every item in
*Security*, *Validation gates*, and *Persistence/DR* is ✅ **and executed live**.
A single red leakage gate blocks ship.

---

## 1. Build & artifacts
- [✅] Gateway builds & starts with uvicorn (`conqr_knowledge.gateway.main:app`) — 273 offline tests green, app imports, routes present.
- [✅] Production fail-fast verified: Gateway refuses to start without `CK_TENANTS_FILE`/`CK_PRINCIPALS_FILE`/`CK_CORS_ALLOW_ORIGINS`.
- [✅] Gateway MCP tool implemented; offline leakage/override tests green.
- [✅] `deploy/railway/` split topology (api/worker separate by default).
- [✅] **RAGFlow image = thin overlay on stock `infiniflow/ragflow:v0.26.0`** (Dockerfile = FROM stock + COPY B2-enabled `service_conf`). **No custom fork build / GHCR push needed** — Railway builds it. Healthcheck = stock `/v1/system/healthz`. *(Replaces the old fork-image blocker; local validation ran on stock and passed all gates.)*
- [🟡] Gateway secret files (`tenants.json`, `principals.json`) authored & mounted (live).

## 2. Security (PHASE C)
- [✅] `REGISTER_ENABLED=0` set in scaffold.
- [✅] `RAGFLOW_DEPLOYMENT_MODE=production`, `RAGFLOW_DEV=0` set.
- [✅] `RAGFLOW_SECRET_KEY` mandatory (`generate:true`). Datastore passwords are all generated (no defaults), so the stock image's lack of the fork's default-password refusal is moot.
- [✅] `CORS_ALLOW_ORIGINS` / `CK_CORS_ALLOW_ORIGINS` = explicit allowlist, no wildcard.
- [✅] **No default datastore passwords** — all `generate:true`; baked-in `infini_rag_flow` defaults removed vs the atoolz template.
- [✅] Secrets cannot be committed (`.gitignore`: `tenants.json`, `principals.json`, `secrets/`, `.env*`, `*.key`, `*.pem`).
- [✅] Only the Gateway is public; RAGFlow UI/API/MCP, DB, Redis, ES, object store private.
- [✅] Audit logging: retrieval (principal, filters, mandatory filters, source ids, latency), denials (auth/unknown-tenant/invalid-metadata/**filter-bypass attempt**), ingest.
- [🟡] **Dangerous tools disabled/sandboxed** — `code_exec`/`exesql`/agent code tools are unreachable via the Gateway (Gateway calls only `/api/v1/retrieval` + document endpoints) and the **sandbox profile is NOT enabled** (`SANDBOX_ENABLED` unset). *Verify live:* the RAGFlow API token issued to the Gateway is least-privilege, and no agent/canvas execution endpoint is reachable.
- [⬜] RAGFlow API token scoped/rotated; TTL policy (later sprint: Gateway JWT/IdP).

## 3. Validation gates (PHASE D/E/F/G)
Executed on the **LOCAL Docker stack** (stock RAGFlow v0.26.0 @ localhost:9380) 2026-06-14 — all PASS. **Still must be re-run on Railway** before go-live (same scripts, Railway hosts).
- [🟡] RAGFlow private API (`validate_ragflow_api.py`) — **8/8 PASS (local)**; Railway run pending.
- [🟡] Gateway REST (`validate_gateway_rest.py`) — **8/8 PASS (local)**; p95≈3.1s (see Findings); Railway run pending.
- [🟡] Gateway MCP (`validate_gateway_mcp.py`) — **11/11 PASS (local)**; Railway run pending.
- [🟡] Agent over MCP only (`agent_scenario_runner.py`) — **8/8 PASS (local)**; Railway run pending.
- [🟡] **Leakage/filter gate** (`run_leakage_gate.sh`): **PASS (local)** — `security_leakage_rate==0`, all 7 per-dimension leakage==0, `filter_correctness==1.0`, `error_rate==timeout_rate==0`; Railway run pending.

## 4. Persistence & DR (PHASE H) — all live-only
- [✅] **Object storage = external Backblaze B2** (`STORAGE_IMPL=AWS_S3`); no Railway `minio` service / `minio_data` volume in production; no customer/native file on a Railway volume. *(Config done; live B2 I/O test pending.)*
- [✅] **B2 upload + read test PASSES (executed 2026-06-14)** — real SigV4 list/write/read round-trip against `ConqrKnowledge`, HTTP 200, bytes match; probe cleaned up. Key `005ed3b7d9cca7d000000000b`, bucket-restricted, caps `listBuckets,listFiles,readFiles,writeFiles`.
- [✅] **Production B2 key provisioned** — bucket-restricted Application Key (NOT master), validated via native auth; wired into `.env` (git-ignored).
- [✅] **Delete policy = RETAIN (prod)** — prod key omits `deleteFiles` (verified: caps list has no deleteFiles), so unpublish/archive cannot physically delete. Hard delete is opt-in only.
- [🟡] **Redeploy-survival test** — uploaded B2 object still retrievable after `railway redeploy` (`persistence_check.sh` + `S3_VERIFY_KEY`) — needs a live Railway deploy; **NOT RUN**.
- [🟡] **Separate staging bucket** — production = `ConqrKnowledge` (done); a separate staging bucket + its own key still to be created. **Master key (exposed in chat) must be rotated** (safe — rotating master does not invalidate the prod app key).
- [🟡] Restart/redeploy every Railway service → MySQL/ES/Redis data persists — **NOT RUN**.
- [⬜] Restore from backup into a NEW Railway environment (MySQL/ES); B2 versioning restores objects — **NOT RUN**.
- [⬜] Reindex/rebuild ES from source of truth (MySQL + B2 raw files) — **NOT RUN**.
- [⬜] RPO/RTO documented & met incl. B2 (`BACKUP_RESTORE_RUNBOOK.md`).
- [❌] **No customer uploads until the B2 upload/read, redeploy-survival, and delete-policy tests pass LIVE.**

## 5. Quality (report-only, not blocking ship)
- [🟡] recall@3/5/10, MRR, nDCG, citation_precision, latency p50/p95, error_rate — measured live via the eval harness.

---

### Current verdict: **YES, with restrictions — pending the Railway cutover run.**
Functionally validated end-to-end on a local stack (D/E/F/G all PASS incl. the
blocking leakage gate) and Backblaze B2 is provisioned + proven (list/write/read).
The fork-image blocker is **removed** (stock thin-overlay). What remains before
**customer** production:
1. Deploy to Railway (`railway up` — incurs cost; needs project init) — CLI authed, ready.
2. Re-run D/E/F/G **on Railway** (same scripts) — must stay green.
3. Phase H on Railway: redeploy/restart persistence + B2 object-survival + a backup/restore drill.
4. Add the serving-path doc-metadata cache (Gateway REST p95≈3.1s locally — see Findings).
5. Create the separate staging bucket; **rotate the exposed B2 master key**.
Until 1–3 pass on Railway, do **not** onboard customer data.
