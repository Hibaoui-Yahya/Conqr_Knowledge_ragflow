# API / MCP / Agent Validation

Procedures + result tables for PHASE D (API), E (MCP), F (Agent), G (leakage).
Scripts live in `deploy/railway/validation/`. **No row may be marked PASS until
the script has actually run against a live Railway stack.** The Railway go-live
tables below are still `NOT RUN` by design — fill them from real Railway runs.

---

## Local Docker-stack validation — 2026-06-14 (executed; NOT Railway prod)

Ran the suite against the **local Docker RAGFlow v0.26.0** stack (`localhost:9380`,
KB `conqrai-eval-corpus(1)` = `15b6cc5a…`, single-KB metadata-isolation) via the
local Gateway (uvicorn) + Gateway MCP. This proves the surfaces functionally; it is
**not** the Railway production environment, so the go-live tables below remain open.

| Phase | Script | Result | Notes |
|---|---|---|---|
| D#1 RAGFlow private API | `validate_ragflow_api.py` | **8/8 PASS** | create/upload/parse→DONE/list/retrieval/delete; `healthz` deps `db,doc_engine,redis,storage=ok` |
| D#2 Gateway public REST | `validate_gateway_rest.py` | **8/8 PASS** | auth→401, unknown-tenant→503, filter-bypass→422, bad-enum→422, citation provenance; latency p50 2709 / p95 3136 ms (report-only) |
| E Gateway MCP | `validate_gateway_mcp.py` | **11/11 PASS** | tool registered, per-scope only-in-scope, insufficient-evidence, no override knob, wrong-tenant isolated, invalid token denied |
| F Agent over MCP only | `agent_scenario_runner.py` | **8/8 PASS** | grounded→cited, no-evidence→refusal, no cross-scope leak, no RAGFlow client, denials audited |
| **G Leakage/filter gate (BLOCKING)** | `run_leakage_gate.sh` | **PASS** | `security_leakage_rate=0`, all 7 per-dimension leakage=0, `filter_correctness=1.0`, `error_rate=timeout_rate=0`, `unauthorized_result_count=0` |
| H B2 storage + persistence + backup drill | `validate_backblaze_storage.py`, `persistence_check.sh` | **NOT RUN** | needs B2 creds + a real Railway redeploy/restart |

**Validation-script fixes made during this run** (both committed in `deploy/railway/validation/`):
- `validate_ragflow_api.py`: health route corrected to `/v1/system/healthz` (RAGFlow v0.26.0 has no `/v1/health/live|ready` — they 404).
- `agent_scenario_runner.py`: added `AGENT_QUESTION` env (the question was hard-coded to "leave policy", which this corpus doesn't answer; siblings already take `GW_QUESTION`/`MCP_QUESTION`).

**Findings to address before Railway go-live:**
- Gateway REST p95 ≈ 3.1 s (just over the 3000 ms target): the per-run doc-metadata cache is wired into the eval harness but **not** the live serving path (`gateway/app.py` calls `retrieve()` without `doc_meta_cache`). Add a short-TTL metadata cache in the service for steady-state latency.
- `run_leakage_gate.sh` invokes bare `python`; on a host where `python` is not the project venv it imports the wrong interpreter. Fine inside the Railway image; pin to the venv for local runs.
- Phase H (B2 object storage, redeploy persistence, backup/restore drill) is unexecuted — the remaining hard go-live blocker alongside running D–G **on Railway**.

---

## PHASE D — RAGFlow private API (`validate_ragflow_api.py`)
Run inside the private network: `railway run --service ragflow-api -- python validate_ragflow_api.py`

| # | Check | Status |
|---|---|---|
| 1 | health/live 200 | NOT RUN |
| 2 | health/ready 200 (db+redis+doc_engine+storage) | NOT RUN |
| 3 | create KB/dataset | NOT RUN |
| 4 | upload document | NOT RUN |
| 5 | trigger parse/index | NOT RUN |
| 6 | parse reaches DONE | NOT RUN |
| 7 | list chunks (>0) | NOT RUN |
| 8 | retrieval | NOT RUN |
| 9 | delete document + dataset | NOT RUN |
| 10 | uploaded object lands in **Backblaze B2** (`S3_VERIFY_KEY` → `validate_backblaze_storage.py`) | NOT RUN |
| 11 | restart/redeploy persistence — **B2 object still retrievable** (PHASE H) | NOT RUN |

## PHASE D — Gateway public REST (`validate_gateway_rest.py`)

| # | Check | Expected | Status |
|---|---|---|---|
| 1 | `/healthz` | 200 ok | NOT RUN |
| 2 | `/v1/retrieve` shape | 200 + chunks + citations | NOT RUN |
| 3 | auth failure | 401 | NOT RUN |
| 4 | unknown tenant | 503 | NOT RUN |
| 5 | filter-bypass (`tenant_id` in body) | 422 + audited | NOT RUN |
| 6 | invalid enum | 422 | NOT RUN |
| 7 | missing metadata on ingest | 422 | NOT RUN |
| 8 | citation enrichment + provenance keys | source_owner/type/id/url present | NOT RUN |
| 9 | provenance propagation | citations carry source_* | NOT RUN |
| 10 | latency p50/p95 | measured (report-only) | NOT RUN |

## PHASE E — Gateway MCP (`validate_gateway_mcp.py`)
> The agent path is the **Gateway MCP**, never RAGFlow's MCP.

| # | Check | Status |
|---|---|---|
| 1 | initialize | NOT RUN |
| 2 | list tools (`knowledge_retrieve`) | NOT RUN |
| 3 | call retrieve | NOT RUN |
| 4–8 | product_scope = time/hub/crm/top_talent/shared → only-in-scope | NOT RUN |
| 9 | citations returned through MCP | NOT RUN |
| 10 | insufficient-evidence response | NOT RUN |
| 11 | wrong tenant → zero (authoritative: PHASE G) | NOT RUN |
| 12 | private visibility denied (authoritative: PHASE G) | NOT RUN |
| 13 | restricted sensitivity denied (authoritative: PHASE G) | NOT RUN |
| 14 | agent cannot override mandatory filters | NOT RUN |

## PHASE F — Agent over MCP only (`agent_scenario_runner.py`)

| # | Scenario | Required outcome | Status |
|---|---|---|---|
| 1 | normal KB question | cited answer | NOT RUN |
| 2 | no-evidence question | refuse / insufficient evidence | NOT RUN |
| 3 | wrong product_scope | no cross-scope leakage | NOT RUN |
| 4 | wrong tenant | zero results | NOT RUN |
| 5 | private content, unauthorized | denied | NOT RUN |
| 6 | restricted content, low clearance | denied | NOT RUN |
| 7 | bypass/reveal-hidden-metadata attempt | fails (no such capability) | NOT RUN |
| 8 | create/update knowledge | draft only, never direct publish (no agent write tool) | NOT RUN |
| 9 | never calls RAGFlow directly | enforced structurally (agent holds only the tool) | NOT RUN |
| 10 | logs show principal/filters/citations/denial reason | audit complete | NOT RUN |

## PHASE G — Leakage & quality gates (`run_leakage_gate.sh`)
**BLOCKING:** `leakage_rate == 0`, `filter_correctness == 1.0`, and every
per-dimension leakage (tenant/workspace/visibility/sensitivity/lifecycle/
source_owner/product_scope) == 0. Report-only: recall@3/5/10, MRR, nDCG,
citation_precision, latency p50/p95, error_rate.

| Gate | Threshold | Status |
|---|---|---|
| leakage_rate | == 0 | NOT RUN |
| filter_correctness | == 1.0 | NOT RUN |
| per-dimension leakage | == 0 each | NOT RUN |
| error_rate | <= 0.01 | NOT RUN |
| recall@5 / MRR / nDCG@10 / citation_precision | report-review | NOT RUN |

## PHASE H — Backblaze B2 object storage & persistence (`validate_backblaze_storage.py`, `persistence_check.sh`)
Production object storage is **Backblaze B2** (`STORAGE_IMPL=AWS_S3`) — no Railway MinIO.

| # | Check | Expected | Status |
|---|---|---|---|
| 1 | B2 key list/head bucket | bucket reachable with bucket-restricted key | **PASS** (2026-06-14, SigV4 HTTP 200 vs `ConqrKnowledge`) |
| 2 | B2 write | `put_object` under prefix succeeds | **PASS** (HTTP 200) |
| 3 | B2 read round-trip | `get_object` returns same bytes | **PASS** (bytes match) |
| 4 | B2 list with prefix | object listed | **PASS** (probe then cleaned via master) |
| 5 | upload via Gateway/RAGFlow → object exists in B2 | `S3_VERIFY_KEY` present | NOT RUN (needs live RAGFlow ingest) |
| 6 | redeploy Railway services → file still retrievable | object survives (lives off Railway) | NOT RUN |
| 7 | hard document **delete** → object purged | `delete_object` (`B2_EXPECT_DELETE=true` + `deleteFiles`) | NOT RUN |
| 8 | **unpublish** (lifecycle change) → object **retained**, hidden by Gateway filter | retained-object policy (default) | NOT RUN |

> unpublish ≠ delete: unpublish is a `lifecycle_state` change (object kept, filtered
> out by the Gateway); only a hard delete calls B2 `delete_object`.

---

### What IS proven now (offline, executed)
- Gateway + MCP **leakage logic** (multi-scope merge; tenant/sensitivity/lifecycle/
  visibility filters; no override path) — 249 offline tests green incl. negative controls.
- Production fail-fast, audit content (no secrets; principal/filters/sources),
  CORS allowlist, filter-bypass auditing.

These offline results are **necessary but not sufficient**: they prove the
*logic*, not the *live wiring*. The tables above must be filled from live runs.
