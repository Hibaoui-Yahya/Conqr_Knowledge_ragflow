# API / MCP / Agent Validation

Procedures + result tables for PHASE D (API), E (MCP), F (Agent), G (leakage).
Scripts live in `deploy/railway/validation/`. **No row may be marked PASS until
the script has actually run against a live Railway stack.** All results below are
`NOT RUN` by design — fill them from real runs.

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
| 1 | B2 key list/head bucket | bucket reachable with bucket-restricted key | NOT RUN |
| 2 | B2 write | `put_object` under prefix succeeds | NOT RUN |
| 3 | B2 read round-trip | `get_object` returns same bytes | NOT RUN |
| 4 | B2 list with prefix | object listed | NOT RUN |
| 5 | upload via Gateway/RAGFlow → object exists in B2 | `S3_VERIFY_KEY` present | NOT RUN |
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
