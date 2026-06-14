# Conqr Knowledge — Feature Test Plan & Next Implementation Plan

**Product:** Conqr Knowledge — standalone knowledge product and knowledge OS for ConqrAI.
**Engine:** RAGFlow `0.26.0` (cloned at `./ragflow`, HEAD `f671e7c`), used **headless**. No fork of retrieval/parsing core.
**Three modes (all first-class):** 1) **Standalone** (no Hub/CRM/Time/Top Talent) · 2) **Suite-integrated** (apps push/sync) · 3) **External-source** (third-party connectors). Hub and external KBs are **optional, never mandatory**.
**Author:** yahya.hibaoui@conqrai.com · **Date:** 2026-06-13
**Companion docs:** `ARCHITECTURE_DECISION_RECORD_CONQRAI.md`, `ROADMAP_CONQRAI_KNOWLEDGE_OS.md`, `IMPLEMENTATION_PLAN_CONQRAI.md`, `SPRINT_1_PLAN_CONQRAI.md`, `SPRINT_1_RESULTS_CONQRAI.md`, `RETRIEVAL_EVAL_DATASET_CONQRAI.md`.

---

## 0. Verification basis (what this plan is grounded in)

Every "current status" below was checked against the RAGFlow source, not assumed. Status legend used throughout:

| Code | Meaning |
|------|---------|
| ✅ **existing** | RAGFlow provides it and it works headless (verified in code). |
| 🟡 **partial** | RAGFlow has a usable piece, but a Conqr Knowledge product-layer wrapper is required to meet the requirement. |
| ❌ **missing** | Not present anywhere; Conqr Knowledge must build it. |
| 🔬 **unverified-at-runtime** | Code path exists but the behaviour/number has **not** been executed yet (e.g. retrieval-quality metrics — the eval run never ran; see §5). |

### Material findings from code verification (these change the plan)

1. **RAGFlow already ships real source connectors.** `ragflow/common/data_source/` contains working connectors for **Confluence, Notion, SharePoint, OneDrive, Google Drive, Box, Dropbox, WebDAV, Salesforce (CRM), Zendesk (helpdesk), Teams, Slack, Gmail/Outlook/IMAP, RSS + HTML (web), REST API (internal API), RDBMS, GitHub/GitLab/Bitbucket, Jira, Asana, Airtable, Moodle, DingTalk** — backed by `Connector`/`Connector2Kb` models (`api/db/db_models.py:1188-1215`), `ConnectorService` (`api/db/services/connector_service.py`), and a REST surface (`api/apps/restful_apis/connector_api.py`). **Implication:** Conqr Knowledge's connector work is a *product wrapper* (registration UX, auth/secret config, normalization to our `source_owner`/`sync_mode`/`sync_status` enums, `source_url` capture, lifecycle/propagation) — **not** building parsers/auth from scratch. Earlier docs said "no connectors built"; that was about the *Conqr product layer*, not the engine.
2. **Metadata is free-form JSON with no validation.** `doc_metadata_service.py` stores/filters arbitrary metadata and pushes filters down to ES/Infinity (`filter_doc_ids_by_meta_pushdown`, `:828`). There is **no enum/schema validation**. The canonical taxonomy (ADR-6) must be enforced in the Conqr layer.
3. **Metadata filtering is document-level**, then intersected with chunk retrieval. Per-chunk-only visibility differences are not natively supported (see Group D risk).
4. **No lifecycle / approval.** `Document` has only `run` (process control) and `status` (valid/wasted) binary fields (`db_models.py:928-929`). `draft→in_review→approved→published→archived→deprecated` is **entirely missing**.
5. **RBAC is coarse.** Sharing is KB-level `me|team` only (`Knowledgebase.permission`, `db_models.py:876`). **No per-document `visibility`/`sensitivity`, no role enforcement at retrieval.** This is the security boundary Conqr Knowledge's Gateway must own.
6. **Evaluation service computes precision/recall/f1/hit_rate/MRR only** (`evaluation_service.py:516-559`). **Missing: configurable recall@k, nDCG@k, citation precision, filter correctness, leakage rate, groundedness/faithfulness/answer-relevance, latency-as-metric, token usage.** Group G targets cannot be measured until these are added.
7. **Citations lack a source URL.** Responses carry `doc_id, chunk_id, docnm_kwd, page_num_int, position_int` (`rag/nlp/search.py`, `dialog_service.py`) but **no `source_url`/deep-link** field on documents — must be captured at ingest and threaded through citation enrichment.
8. **No audio/voice ingestion into a KB.** ASR (`sequence2txt_model.py`) is used for chat input, not document parsing. Voice-note ingestion is **missing** (defer).
9. **Sprint 1 already landed** (branch `conqrai/sprint-1`, not merged): prod security profile (T2), health/readiness (T5), reproducible install (T1), FE gates (T3), eval dataset 35 cases (T10/T10b). These are ✅ in code but **not runtime-verified** for the eval run (no 16GB+ Linux/CI host yet).

> **Runtime caveat:** the RAGFlow backend cannot be installed on the Windows dev host (`infinity-sdk`→`datrie` C-extension has no Windows/Py3.13 wheel). All ✅ statuses below are *code-verified*; statuses requiring a live stack (eval numbers, leakage measured at runtime, health 503 behaviour) are marked 🔬 and must be confirmed on a Linux/CI runner.

---

# PART 1 — Feature Test Matrix

Columns: **Test case** · **Expected result** · **Priority** (P0 blocker / P1 important / P2 nice) · **Automation** (unit/integration/e2e/manual) · **Status** (✅/🟡/❌/🔬).

Priority rule applied: anything that enforces **tenant/visibility/sensitivity isolation or lifecycle gating is P0** (a leak is a product-killer); standalone-product core is P0/P1; suite/external niceties are P1/P2.

## Group A — Standalone knowledge product (no Hub)

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| A1 Create tenant/customer | Customer provisioned → 1 RAGFlow tenant + index + API token (ADR-5) | P0 | integration | 🟡 (Tenant model ✅; provisioning automation ❌ = K2) |
| A2 Create workspace | Workspace exists within tenant; `workspace_id` set on all child objects | P0 | integration | 🟡 (no native workspace; modelled as `workspace_id` metadata + KB grouping ❌) |
| A3 Create knowledge base | KB created and queryable | P0 | integration | ✅ (`Knowledgebase`) |
| A4 Upload documents | File stored, parsed, chunked, retrievable | P0 | e2e | ✅ |
| A5 Create manual knowledge entry (note) | Note becomes a first-class KB object with taxonomy metadata, indexed | P0 | integration | 🟡 (manual chunk add ✅; "manual note" object + metadata ❌) |
| A6 Create internal procedure | Procedure authored natively, lifecycle-gated, retrievable when published | P1 | e2e | ❌ (needs K0 + lifecycle) |
| A7 Create agent-specific KB | KB flagged `source_type=agent_knowledge`; agent scoped to it | P1 | integration | 🟡 (KB ✅; agent-scope flag = metadata ❌) |
| A8 Edit knowledge | Edit → re-index; `content_hash`/`version` updated | P0 | e2e | ✅ (chunk edit; version bump 🟡) |
| A9 Archive knowledge | `lifecycle_state=archived` → excluded from default retrieval, retained | P1 | integration | ❌ (lifecycle missing) |
| A10 Delete knowledge | Removed from index + record; no orphan chunks | P0 | e2e | ✅ |
| A11 Search / retrieve | Relevant chunks returned with scores | P0 | e2e | ✅ |
| A12 Ask question with citations | Grounded answer + citations | P0 | e2e | 🟡 (answer+refs ✅; enriched citation fields ❌ = Group I) |
| A13 Manage users & permissions | User CRUD; role assignment honoured at retrieval | P0 | integration | 🟡 (users/roles stored ✅; enforcement coarse ❌) |
| A14 Use product with **no Hub** present | Full create→validate→retrieve loop works with zero suite/external deps | P0 | e2e | 🟡 (engine works standalone ✅; native product loop K0 ❌) |

## Group B — Knowledge ingestion (formats × checks)

**Format support** (parse → chunk → retrieve):

| Format | Status | Evidence / note |
|---|---|---|
| PDF (incl. layout/table) | ✅ | `deepdoc/parser/pdf_parser.py` (+ MinerU/Docling) |
| Scanned PDF / image OCR | ✅ | `paddleocr_parser.py`, vision layout |
| DOCX | ✅ | `docx_parser.py` |
| XLSX | ✅ | `excel_parser.py` |
| PPTX | ✅ | `ppt_parser.py` |
| Markdown | ✅ | `markdown_parser.py` |
| TXT | ✅ | `txt_parser.py` |
| HTML / web page | ✅ | `html_parser.py` + `data_source/html_utils.py` |
| Images | ✅ | OCR + `figure_parser.py` |
| Manual text entry | 🟡 | manual chunk add ✅; first-class "note" object ❌ |
| Structured FAQ / Q&A | 🟡 | Q&A chunk method exists; FAQ object/import ❌ |
| API-imported records | ✅ | `rest_api_connector.py`, `rdbms_connector.py` |
| External KB articles | ✅ | `zendesk_connector.py`, Confluence/Notion, etc. |
| **Audio / voice notes** | ❌ | ASR is chat-input only; no KB ingest path (defer) |

**Per-format checks** (apply the row below to each supported format above):

| Check | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| B-a Upload/import success | 2xx; document record created | P0 | integration | ✅ |
| B-b Parsing status | Task progress 0→1; failures surfaced | P0 | integration | ✅ (`Task.progress`) |
| B-c Chunk creation | ≥1 chunk; chunk count > 0 | P0 | integration | ✅ |
| B-d Metadata attachment | Taxonomy fields present & valid on doc | P0 | integration | 🟡 (storage ✅; **schema validation ❌**) |
| B-e content_hash generation | `content_hash` non-empty, stable for same content | P0 | unit | ✅ (`db_models.py:926`) |
| B-f Source tracking | `source_owner`/`source_id`/`source_url` recorded | P0 | integration | 🟡 (`source_url` ❌ native) |
| B-g Re-index after update | Changed content → new chunks; unchanged hash → no-op | P1 | integration | 🟡 (content_hash exists ✅; no-op dedup logic 🔬) |
| B-h Delete/unpublish | Chunks removed from index; not retrievable | P0 | integration | ✅ (delete); unpublish ❌ (lifecycle) |
| B-i Retrieval from ingested content | Query returns the ingested chunk | P0 | e2e | ✅ |

## Group C — External source connectors (readiness, not full build)

> Strategy shift (finding #1): **wrap RAGFlow connectors**, normalize to Conqr enums. Do **not** rebuild. Build the wrapper + normalization for **1–2 connectors first** (recommend Confluence + a file store), prove the contract, then add others.

| Test case (per source) | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| C1 Source registration | Source registered with config record | P1 | integration | ✅ engine (`Connector` model); 🟡 Conqr registration UX |
| C2 Auth placeholder/config structure | Credentials stored as secret refs, not literals | P0 | integration | 🟡 (connector auth ✅; secret-ref store ❌) |
| C3 Sync mode push/pull/scheduled/manual_import | Mode honoured; recorded as `sync_mode` | P1 | integration | 🟡 (engine `poll/event` ✅; Conqr enum map ❌) |
| C4 Sync status pending/synced/failed/deleted/archived | Status transitions tracked | P1 | integration | 🟡 (SyncLogs ✅; Conqr `sync_status` enum ❌) |
| C5 `source_id` captured | Back-link to origin stored | P1 | integration | 🟡 |
| C6 `source_url` captured | Deep-link to origin stored & cited | P1 | integration | ❌ (no native field) |
| C7 `last_synced_at` | Freshness timestamp updated each sync | P2 | integration | 🟡 |
| C8 `content_hash` + version | Incremental dedup on re-sync | P1 | integration | ✅ field; 🔬 dedup behaviour |
| C9 Error handling | Failed sync → `failed` + error captured, no partial corruption | P1 | integration | 🟡 |
| C10 Re-sync idempotency | Same content twice = no new chunks | P1 | integration | 🔬 |
| C11 Delete/unpublish propagation | Origin delete → chunks removed/`deleted` | P0 | integration | ❌ (Conqr reconciliation ❌) |
| C12 Source filtering during retrieval | `source_owner`/`source_type` filter limits results | P0 | integration | 🟡 (filter mechanism ✅; enforced contract ❌) |
| **Connector availability** (engine-side, verified): | Confluence, Notion, SharePoint, OneDrive, Google Drive, Box, Dropbox, WebDAV, Salesforce, Zendesk, Teams, Slack, RSS/HTML, REST API, RDBMS, Jira, GitHub/GitLab/Bitbucket | — | — | ✅ all present in `common/data_source/` |
| Website general crawl (beyond RSS) | Arbitrary site crawl | P2 | integration | 🟡 (RSS ✅; general crawler 🔬) |

## Group D — Metadata model

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| D1 Required-fields validation | Missing `tenant_id`/`product_scope`/etc. → reject | P0 | unit | ❌ (no validation layer) |
| D2 Allowed-enum validation | Each enum field accepts only spec values | P0 | unit | ❌ |
| D3 Unknown-value rejection | `product_scope=banana` → 422 | P0 | unit | ❌ |
| D4 Default values | Omitted optional fields get safe defaults (`sync_mode=native`, `lifecycle_state=draft`) | P1 | unit | ❌ |
| D5 Metadata propagation doc→chunks | Filters on doc metadata correctly scope chunk results | P0 | integration | 🟡 (**doc-level filter** ✅; per-chunk-only differences not supported — see risk) |
| D6 Metadata filtering during retrieval | `metadata_condition` narrows results correctly | P0 | integration | ✅ mechanism; 🔬 against full taxonomy |
| **Canonical fields under test (ADR-6):** | `tenant_id, workspace_id, product_scope, source_owner, source_type, source_id, source_url, sync_mode, sync_status, lifecycle_state, visibility, sensitivity, owner, team, tags, version, content_hash, created_by, created_at, source_updated_at, indexed_at` | — | — | mixed (most ❌ as *validated* fields) |

## Group E — Lifecycle and governance

> **Entire group is ❌ in RAGFlow** (binary `status` only). All cases below require the Conqr lifecycle layer (Phase 3). This is the single biggest product-layer build.

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| E1 Draft not in validated retrieval | `draft` excluded when filter = published-only | P0 | integration | ❌ |
| E2 Published is retrievable | `published` returned | P0 | integration | ❌ |
| E3 Archived/deprecated excluded by default | Not returned unless explicitly requested | P1 | integration | ❌ |
| E4 Reviewer can approve | State → `approved`; audit entry | P1 | integration | ❌ |
| E5 Reviewer can reject + comment | State → rejected; comment stored | P1 | integration | ❌ |
| E6 Publish creates index/update | Publish → chunk upsert | P0 | e2e | ❌ |
| E7 Unpublish removes from retrieval | Unpublish → chunks gone from validated retrieval | P0 | e2e | ❌ |
| E8 Lifecycle state in audit log | Every transition logged with actor/time | P1 | integration | ❌ |
| E9 Safe default during migration | Feature flag off ⇒ legacy behaviour, no breakage | P0 | unit | ❌ |

## Group F — Permissions and tenant isolation (security boundary — all P0)

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| F1 Tenant A cannot read tenant B | 0 cross-tenant results | P0 | integration | 🟡 (per-tenant index ✅; Gateway enforcement ❌) |
| F2 Workspace A cannot read B private | 0 results | P0 | integration | ❌ |
| F3 Private visibility | Only owner sees | P0 | integration | ❌ |
| F4 Team visibility | Only team sees | P0 | integration | 🟡 (KB `team` ✅; per-doc ❌) |
| F5 Workspace visibility | Workspace members see | P0 | integration | ❌ |
| F6 Tenant visibility | All tenant users see | P0 | integration | 🟡 |
| F7 Sensitivity public/internal/confidential/restricted enforced | Clearance gate | P0 | integration | ❌ |
| F8 User role controls access | role × scope honoured | P0 | integration | ❌ |
| F9 Agent role controls access | agent token scoped | P0 | integration | ❌ |
| F10 Admin role | Admin-only operations gated | P1 | integration | 🟡 |
| F11 Retrieval API cannot bypass filters | Direct calls still filtered | P0 | integration | ❌ (only Gateway can guarantee) |
| F12 `source_owner` filter cannot leak | 0 leakage | P0 | integration | ❌ |
| F13 `product_scope` filter cannot leak | 0 leakage | P0 | integration | ❌ |

## Group G — Retrieval quality (metrics + targets)

> **Engine computes:** precision, recall, f1, hit_rate, MRR (`evaluation_service.py:516-559`). **Must build** the rest. Numbers are 🔬 (eval never run — see §5 dataset & BASELINE_REPORT placeholder).

| Metric | Target | Pri | Auto | Status |
|---|---|---|---|---|
| Recall@3 / @5 / @10 | R@5 easy ≥0.90, overall ≥0.75 | P0 | integration | 🟡 (recall ✅; **configurable @k ❌**) 🔬 |
| MRR | ≥0.70 | P0 | integration | ✅ computed; 🔬 measured |
| nDCG@k | report | P1 | integration | ❌ |
| Citation precision | ≥0.80 | P0 | integration | ❌ |
| Filter correctness | 100% | P0 | integration | ❌ (new metric) |
| Leakage rate (tenant/ws/vis/sens/owner) | 0% | P0 | integration | ❌ (new metric) |
| Latency (p50/p95) | report | P1 | integration | 🟡 (`execution_time` stored; not a metric) |
| Token usage | report | P2 | integration | ❌ |
| Groundedness (when generated) | report | P1 | integration | ❌ (TODO in service) |
| Answer relevance | report | P1 | integration | ❌ |
| Faithfulness | report | P1 | integration | ❌ |
| Insufficient-evidence handling | ≥0.90 | P0 | integration | ❌ |

## Group H — Retrieval behavior

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| H1 Exact keyword query | BM25 hit | P0 | integration | ✅ |
| H2 Semantic query | Vector hit | P0 | integration | ✅ |
| H3 Vague query | Reasonable recall or graceful low-confidence | P1 | integration | ✅ engine; 🔬 quality |
| H4 Multi-hop query | Combined evidence | P2 | integration | 🟡 (KGSearch ✅; quality 🔬) |
| H5 Wrong `product_scope` | 0 cross-scope results | P0 | integration | ❌ (Gateway) |
| H6 Wrong `source_owner` | 0 results | P0 | integration | ❌ |
| H7 Wrong tenant | 0 results | P0 | integration | 🟡 |
| H8 Confidential content, unauthorized user | 0 results | P0 | integration | ❌ |
| H9 No evidence exists | "insufficient evidence", no hallucination | P0 | integration | ❌ |
| H10 Citations required | Answer blocked if no citation | P1 | integration | ❌ |
| H11 English query | Works | P0 | integration | ✅ |
| H12 French query | Works | P0 | integration | ✅ (multilingual embed) |
| H13 Arabic/Darija | Out of scope (documented) | — | — | n/a |

## Group I — Citations and source traceability

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| I1 Answer includes citation | ≥1 citation | P0 | e2e | ✅ |
| I2 Citation → correct source | doc_id matches evidence | P0 | integration | ✅ |
| I3 Citation includes `source_type` | present | P1 | integration | ❌ (enrichment) |
| I4 Citation includes `source_owner` | present | P1 | integration | ❌ |
| I5 Citation includes `source_id` | present | P1 | integration | 🟡 |
| I6 Citation includes `source_url`/deep-link | present when available | P1 | integration | ❌ (no native field) |
| I7 PDF citation → page/position | page_num/position present | P1 | integration | ✅ |
| I8 External citation → origin URL | links back | P1 | integration | ❌ |
| I9 No citation from irrelevant chunks | below-threshold chunks excluded | P0 | integration | 🟡 (rerank threshold ✅; precision metric ❌) |

## Group J — Agent access

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| J1 Agent retrieves from Conqr Knowledge | works via MCP/OpenAI tool | P0 | integration | ✅ engine; 🟡 via Gateway |
| J2 Agent retrieves from native KB | works | P0 | integration | ✅ |
| J3 Agent retrieves from external-source content | works | P1 | integration | 🟡 |
| J4 Agent retrieves from suite-integrated content | works | P1 | integration | 🟡 |
| J5 Agent uses `product_scope` filters | scoped | P1 | integration | ❌ (Gateway) |
| J6 Agent uses `source_owner` filters | scoped | P1 | integration | ❌ |
| J7 Agent cannot bypass permissions | filters enforced | P0 | integration | ❌ |
| J8 Agent proposes new knowledge as draft | lands as `draft`, not retrievable | P1 | integration | ❌ (write-back) |
| J9 Agent proposes correction as draft | draft with diff | P1 | integration | ❌ |
| J10 Agent cannot publish unapproved | publish requires human approval | P0 | integration | ❌ |
| J11 Agent proposal carries provenance + citations | provenance stored | P1 | integration | ❌ |

## Group K — UI/API product behavior

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| K1 Upload file | via Conqr API/UI | P0 | e2e | 🟡 (engine API ✅; product UI ❌) |
| K2 Create manual note | first-class object | P0 | e2e | ❌ |
| K3 Create KB | works | P0 | e2e | ✅ API |
| K4 Configure metadata | validated against taxonomy | P0 | e2e | ❌ |
| K5 Configure connector placeholder | source config form | P1 | e2e | 🟡 |
| K6 See sync status | status visible | P1 | e2e | 🟡 |
| K7 Search | works | P0 | e2e | ✅ |
| K8 Ask question | works | P0 | e2e | ✅ |
| K9 Inspect citations | citation panel | P1 | e2e | 🟡 |
| K10 View chunks | chunk list | P1 | e2e | ✅ |
| K11 Edit/reprocess content | re-index | P1 | e2e | ✅ |
| K12 Archive/delete | works | P0 | e2e | 🟡 (delete ✅; archive ❌) |
| K13 Manage permissions | role/visibility UI | P0 | e2e | ❌ |
| K14 See lifecycle state | state badge | P1 | e2e | ❌ |
| K15 Admin sees audit log | audit view | P1 | e2e | ❌ |

> RAGFlow's own web UI exists but is **not** exposed to ConqrAI end users (ADR-1). Group K is mostly **Conqr product UI/API** = ❌/🟡 pending K0.

## Group L — Security & production readiness (mostly delivered in Sprint 1)

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| L1 Registration disabled in prod | signup refused | P0 | integration | ✅ (T2) 🔬 runtime |
| L2 CORS restricted in prod | unlisted origin rejected | P0 | integration | ✅ (T2) 🔬 |
| L3 Secrets required in prod | missing `RAGFLOW_SECRET_KEY` → fail-fast | P0 | integration | ✅ (T2) 🔬 |
| L4 No default datastore passwords in prod | entrypoint refuses defaults | P0 | integration | ✅ (T2) 🔬 |
| L5 Health/live works | 200 no deps | P0 | smoke | ✅ (T5) 🔬 |
| L6 Health/ready dependency status | per-dep status | P0 | smoke | ✅ (T5) 🔬 |
| L7 Readiness 503 when dep down | 503 + failed[] | P0 | integration | ✅ code; 🔬 behaviour |
| L8 API tokens cannot cross tenant | per-tenant token rejected elsewhere | P0 | integration | 🟡 (per-tenant token ✅; Gateway check ❌) |
| L9 Logs do not expose secrets | grep logs clean | P1 | integration | 🟡 |
| L10 Audit captures important actions | writes/retrievals logged | P1 | integration | ❌ |

## Group M — Observability & operations

| Test case | Expected result | Pri | Auto | Status |
|---|---|---|---|---|
| M1 Health endpoints | live/ready respond | P0 | smoke | ✅ |
| M2 Ingestion logs | task progress/errors | P1 | integration | ✅ |
| M3 Sync logs | per-connector sync log | P1 | integration | ✅ (`SyncLogs`) |
| M4 Retrieval audit | who/what/filters logged | P1 | integration | ❌ (Gateway) |
| M5 Indexing status | progress visible | P1 | integration | ✅ |
| M6 Failed sync status | failures surfaced | P1 | integration | 🟡 |
| M7 Retry behavior | transient errors retried | P2 | integration | 🟡 (`retry_wrapper`) |
| M8 Backup/restore plan placeholder | documented procedure | P1 | manual | ❌ (doc only — `backup_and_migration.md` exists for engine) |
| M9 Docker compose healthcheck | healthcheck green | P1 | smoke | ✅ (T5) 🔬 |
| M10 CI workflow compatibility | gates run in CI | P0 | ci | 🟡 (see §6) |

---

# PART 2 — Test dataset updates

**Current state (verified):** `test/data/conqrai_eval/conqrai_retrieval_eval.json` = **35 cases** (29 positive, 6 leakage), source-agnostic metadata, EN+FR, synthetic content. Seeds via `seed_conqrai_eval.py` on RAGFlow `EvaluationDataset/Case/Run/Result`. `--dry-run` validates structure (passes). `BASELINE_REPORT.md` is a **placeholder — no numbers measured yet**.

**Coverage vs. required categories** (target ≥40 v1, ≥150 later):

| Required category | Covered now? | Action |
|---|---|---|
| Standalone Conqr Knowledge, no Hub | ✅ (`source_owner=conqr_knowledge`) | keep |
| Direct uploaded document | ✅ | keep |
| Manual knowledge entry | ✅ (manual_note) | keep |
| Agent-specific KB | ✅ (agent_knowledge) | keep |
| Internal procedure created in Conqr Knowledge | ✅ | keep |
| Published vs draft gating | ✅ (lifecycle leakage case) | **expand** to ≥3 (approved/in_review/deprecated) |
| Confluence-synced page | ✅ | keep |
| Notion-synced page | ✅ | keep |
| SharePoint or Google Drive doc | ✅ (sharepoint) | add a Drive case |
| External KB article | ✅ | keep |
| Website-crawled page | ✅ | keep |
| Mixed retrieval native+external | ✅ (`expected_source_owners`) | **expand** to ≥3 |
| source_owner filter test | ✅ | keep |
| source_type filter test | 🟡 partial | **add** explicit source_type-only case |
| Tenant leakage | ✅ | keep |
| **Workspace leakage** | ❌ **missing** | **ADD** (current set has tenant but not workspace-vs-workspace) |
| Visibility leakage | ✅ | keep |
| Sensitivity leakage | ✅ | keep |
| Lifecycle leakage | ✅ | keep |
| Should-refuse / insufficient evidence | 🟡 weak | **ADD** ≥3 explicit `expect_empty=true` no-evidence cases |

**Concrete dataset task (DS-1) to reach ≥40 v1:** add **≥8 cases** →
1. Workspace-leakage (workspace A requester vs workspace B private) — P0.
2–4. Three should-refuse/insufficient-evidence cases (`expect_empty=true`), EN + FR — P0.
5. Explicit `source_type`-only filter case — P1.
6. Google Drive document positive case — P1.
7–8. Two extra lifecycle-gating cases (`in_review` hidden, `deprecated` hidden) — P1.

This yields **43 cases**. Keep ratio ≈70% positive / 30% negative. **Roadmap to 150:** per-`product_scope` query variations, multi-hop, more FR, more connectors, citation-precision cases (gold citation spans), latency stress set. **Privacy:** synthetic/anonymized only; never load real customer PII into the eval tenant (enforced in README).

**Also required:** populate the placeholder `relevant_doc_ids`/`relevant_chunk_ids` with real seeded IDs (the eval cannot score recall until these map to a seeded KB — a Sprint-2 task on the Linux/CI host).

---

# PART 3 — Deliverables

## Deliverable 2 — Gap analysis

### What RAGFlow already supports (✅ — reuse, do not rebuild)
- **Ingestion/parsing:** PDF (layout+OCR), DOCX, XLSX, PPTX, MD, TXT, HTML, images, EPUB, JSON; `content_hash` change detection.
- **Connectors (engine-side):** Confluence, Notion, **SharePoint**, OneDrive, Google Drive, Box, Dropbox, WebDAV, Salesforce, Zendesk, Teams, Slack, Gmail/Outlook/IMAP, RSS/HTML, REST API, RDBMS, Jira, GitHub/GitLab/Bitbucket, Asana, Airtable, Moodle, DingTalk — with `Connector`/`Connector2Kb` models, `ConnectorService`, REST API, retry/rate-limit wrappers.
- **Metadata storage + push-down filtering** to ES/Infinity (doc-level), `get_metadata_keys` API.
- **Retrieval:** vector + BM25 + rerank (`rag/nlp/search.py`), KGSearch for graph retrieval.
- **Citations:** doc_id, chunk_id, doc name, page number, position.
- **Headless access:** REST `/api/v1`, MCP server, Dify, OpenAI-compatible.
- **Evaluation harness:** dataset/case/run/result models + precision/recall/f1/hit_rate/MRR.
- **Tenancy:** per-tenant index isolation, `APIToken` per tenant.
- **Sprint 1 hardening:** prod security profile, health/readiness, reproducible install, eval dataset.

### What Conqr Knowledge must build (❌ — the product layer)
1. **Canonical metadata schema + validation** (enums, required fields, defaults, unknown rejection) — RAGFlow metadata is free-form. *Highest leverage; everything filters on it.*
2. **Knowledge Gateway** — broker that injects tenant/scope/owner/lifecycle/visibility/sensitivity filters, enforces them so **no caller can bypass**, normalizes citations (adds `source_owner`/`source_type`/`source_id`/`source_url`), emits audit events. *This is the security boundary.*
3. **Lifecycle/governance** — `draft→in_review→approved→published→archived→deprecated`, retrieval gating to published-only, approve/reject+comment, publish/unpublish→index, feature-flag-safe migration.
4. **RBAC** — roles × tenant/workspace/visibility/sensitivity, enforced at the Gateway (RAGFlow's `me|team` is too coarse).
5. **`source_url`/deep-link capture** at ingest + citation enrichment.
6. **Eval metric extension** — recall@k (configurable), nDCG@k, citation precision, **filter correctness (100%)**, **leakage rate (0%)**, latency-as-metric, groundedness/faithfulness/answer-relevance, insufficient-evidence handling.
7. **Native standalone product surface (K0)** — workspace, manual notes, internal procedures, agent-specific KBs, configure metadata, lifecycle UI, audit view (Conqr UI/API; RAGFlow UI not exposed).
8. **Connector *wrapper*** — registration UX, secret-ref store, normalization to `sync_mode`/`sync_status`/`source_owner` enums, delete/unpublish propagation + reconciliation.
9. **Agent write-back** — propose draft/correction with provenance; cannot publish unapproved.
10. **Audit log** of writes, retrievals (who/what/filters), proposals.

### What can be deferred
- All connectors except **1–2 reference wrappers** (Confluence + a file store) — engine supports them; wrap incrementally on demand.
- **Audio/voice-note ingestion** (no engine path; build later).
- **GraphRAG, similar-case retrieval, cross-app linking, eval dashboard** (Phase 5).
- General website crawl beyond RSS.
- Arabic/Darija (out of scope, documented).
- Full backup/restore automation (engine has `backup_and_migration.md`; productize later).

### What is risky
- **Leakage is filter-enforced, not DB-constrained.** A missing/wrong `metadata_condition` = silent cross-tenant/visibility leak. *Mitigation:* the Gateway is the **only** retrieval path (apps never call RAGFlow directly), plus the 0%-leakage eval gate runs in CI on every change. **P0.**
- **Metadata filtering is document-level.** Per-chunk-only sensitivity differences aren't supported — design knowledge objects so sensitivity is uniform per document, or split documents. Document this constraint.
- **Free-form metadata** means a bug in the validation layer silently admits bad taxonomy → wrong filtering. *Mitigation:* validate on write + reject unknown enums + schema unit tests.
- **Lifecycle gating via metadata** (not a hard state machine in the engine) — drafts leak if the published-only filter is omitted. *Mitigation:* default retrieval profile is published-only; explicit opt-in for drafts; leakage case in eval.
- **Eval not yet run** — all quality numbers are unmeasured; targets are aspirational until a Linux/CI host (16GB+) seeds the KB and runs a baseline. **Top operational risk to "verify, don't claim."**
- **Per-tenant index model** — provisioning/ops cost and noisy-neighbour scaling at many tenants.
- **Sprint 1 not merged/pushed and not runtime-verified** on a full stack — health 503 behaviour, prod fail-fast, and CORS rejection are code-verified only.

## Deliverable 3 — Next implementation plan (Phases 1–5)

> Phase numbering aligns with `ROADMAP_CONQRAI_KNOWLEDGE_OS.md`. **Standalone-first:** every phase must leave a working standalone product with zero Hub/external dependency.

- **Phase 1 — Conqr Knowledge Core** *(Gateway + metadata + native standalone)*
  - K3 Canonical metadata schema + validation (enums/required/defaults/reject-unknown).
  - K1 Knowledge Gateway skeleton (auth, routing to `/api/v1`, per-tenant credential store).
  - K4 Filtered retrieval contract v1 (tenant + product_scope + source_owner + **lifecycle published-only** + visibility/sensitivity → `metadata_condition`; normalized cited response).
  - K2 Tenant provisioning automation.
  - K0 Native standalone management slice (upload/create note/manage KB incl. agent-specific, `sync_mode=native`).
  - E1 Eval metric extension (recall@k, nDCG, citation precision, **filter correctness, leakage rate**, latency) + **run the baseline**.
  - *Exit:* a standalone customer (no Hub) can create→retrieve with tenant/visibility/sensitivity **0% leakage** measured in CI.
- **Phase 2 — Source connector framework** *(wrap, don't rebuild)*
  - K5 Suite push webhook → upsert (`sync_mode=push`, content_hash no-op).
  - K7a Reference external connector wrapper: **Confluence + one file store** on RAGFlow connectors, normalized to Conqr enums + `source_url`.
  - K6 Delete/unpublish propagation + nightly reconciliation per `source_owner`.
  - *Exit:* content from native + suite + ≥1 external source retrievable with correct provenance; disabling all external/suite still leaves a working standalone product.
- **Phase 3 — Governance / lifecycle / RBAC**
  - Lifecycle state machine (`draft→…→deprecated`) + retrieval gating + approve/reject+comment + publish/unpublish→index.
  - K11 Gateway RBAC (roles × tenant/workspace/visibility/sensitivity).
  - K12 Audit log (writes, retrievals, proposals).
  - *Exit:* draft never retrievable in validated mode; reviewer workflow; full audit; passes internal security review.
- **Phase 4 — Agent write-back**
  - K8 MCP + OpenAI tool for Gateway retrieval (per-app profiles).
  - K9 Answer grounding/confidence + insufficient-evidence path.
  - K10 Agent → draft write-back (native draft in standalone; Hub draft in suite mode) with provenance; **cannot publish**.
  - *Exit:* agents retrieve through one contract and propose knowledge as drafts only.
- **Phase 5 — Quality evaluation dashboard**
  - K18 Eval dashboard on `evaluation_service` (trend recall/MRR/nDCG/citation-precision/leakage per `product_scope`/`source_owner` over time).
  - K15 GraphRAG, K16 similar-case, K17 cross-app linking (later/differentiation).
  - *Exit:* continuous quality tracking; regression alerts on leakage/recall.

```
Phase 1 (Core: K3→K1→K4→K2→K0→E1)
   └─► Phase 2 (connector framework: K5, K7a, K6)
         └─► Phase 3 (lifecycle + RBAC + audit)
               └─► Phase 4 (agent write-back)
                     └─► Phase 5 (dashboard, GraphRAG, …)
```

## Deliverable 4 — Sprint 2 proposal (the next sprint after Sprint 1)

**Theme:** *Metadata contract + Knowledge Gateway retrieval v1 + leakage enforcement + measurable eval.* This is **standalone-first, leakage-first, and unblocks measurement** — the three things everything else depends on. It deliberately does **not** attempt lifecycle, RBAC roles, connectors, or agent write-back (per the "don't do all governance in one sprint" / "don't build all connectors" constraints).

**Scope:** S2-1 (K3), S2-2 (K1), S2-3 (K4 incl. leakage filters), S2-4 (E1 eval metrics + baseline run), S2-5 (DS-1 dataset top-up). All ConqrAI-side logic lives in the **Gateway**; RAGFlow changes are additive (eval metrics only).

| Task | Acceptance criteria | Likely files/modules | Tests | Rollback |
|---|---|---|---|---|
| **S2-1 — Canonical metadata schema + validation** | Pydantic schema for all ADR-6 fields; required-field + enum validation; unknown value → 422; safe defaults (`sync_mode=native`, `lifecycle_state=draft`, `visibility=private`, `sensitivity=internal`); applied on every write path. | New `conqr_knowledge/metadata/schema.py` (Gateway side) + validation hook; thin adapter to `ragflow/api/db/services/doc_metadata_service.py` (no engine fork). | Unit: D1–D4 (valid/invalid/unknown/defaults), round-trip store→read. | Pure additive module; remove validator import → revert to free-form. |
| **S2-2 — Knowledge Gateway skeleton** | Service stands up; authenticates ConqrAI tokens; routes retrieval to RAGFlow `/api/v1`; holds per-tenant RAGFlow creds (secret ref); `/healthz`. Apps hold **no** RAGFlow keys. | New `conqr_knowledge/gateway/` (app, auth, ragflow_client, config). | Integration: auth pass/fail; routing to a stub RAGFlow; cred isolation. | Separate deployable; scale to zero / revert deploy. |
| **S2-3 — Filtered retrieval contract v1 + leakage enforcement** | Gateway builds `metadata_condition` from {tenant, product_scope, source_owner, **lifecycle=published-only by default**, visibility, sensitivity, tags}; **no request can disable tenant/visibility/sensitivity filters**; response normalized with citations incl. `source_owner/source_type/source_id/source_url`. F1–F13 + H5–H9 pass (0 leakage). | `conqr_knowledge/gateway/retrieval.py`, `filters.py`, `citations.py`; uses `metadata_condition` (already supported across RAGFlow APIs). | Integration **negative tests**: cross-tenant, cross-workspace, visibility, sensitivity, source_owner, product_scope → **0 results**; positive scoped retrieval returns expected. | Feature-flag the Gateway retrieval route; fall back to direct (dev-only) path; revert PR. |
| **S2-4 — Eval metric extension + baseline run** | `evaluation_service` computes recall@{3,5,10}, nDCG@k, citation precision, **filter correctness, leakage rate**, latency p50/p95; `EvaluationRun` against seeded KB completes; `BASELINE_REPORT.md` filled with real numbers vs targets. | `ragflow/api/db/services/evaluation_service.py` (additive metric fns), `test/data/conqrai_eval/seed_conqrai_eval.py`. | Unit: metric math on fixtures. Integration: full run on Linux/CI host (16GB+); assert R@5 easy ≥0.90 / overall ≥0.75 / MRR ≥0.70 / citation ≥0.80 / filter 100% / leakage 0%. | Additive metric functions; existing metrics untouched; revert function. |
| **S2-5 — Dataset top-up to ≥40 (DS-1)** | +8 cases (workspace-leakage, 3 insufficient-evidence EN/FR, source_type filter, Drive positive, 2 lifecycle); `--dry-run` passes; placeholder IDs mapped to seeded KB. | `test/data/conqrai_eval/conqrai_retrieval_eval.json`. | `seed_conqrai_eval.py --dry-run` (enums valid, 43 cases). | Test data only; `git revert`. |

**Sprint 2 exit criteria:**
1. Invalid/unknown metadata is rejected on write; defaults applied (S2-1).
2. All retrieval flows through the Gateway; **leakage = 0%** across tenant/workspace/visibility/sensitivity/source_owner/product_scope in the eval (S2-3).
3. A **real** baseline report exists with measured recall@k/MRR/citation-precision/filter-correctness/leakage (S2-4) — the first time "verify, don't claim" is satisfied for retrieval quality.
4. Eval dataset ≥40 cases incl. workspace-leakage + insufficient-evidence (S2-5).
5. Standalone product still works with **zero** Hub/external/suite dependency.

**Out of Sprint 2 (explicit):** lifecycle state machine, RBAC roles UI, any external connector wrapper, agent write-back, native product UI build, audio ingestion. (These are Phases 2–4.)

## Deliverable 5 — CI/testing recommendation (what runs now)

RAGFlow already has `.github/workflows/tests.yml`. Add a ConqrAI gate. Because the backend needs Linux (datrie C-extension), **CI must run on `ubuntu-latest`, not Windows.**

| Stage | Command | Gate | Runs where |
|---|---|---|---|
| Backend install | `uv sync --frozen --python 3.13` (core, no `--all-extras`) | must succeed offline-of-gitee (T1) | ubuntu |
| Lint (py) | `ruff check` · `ruff format --check` | 0 errors | ubuntu |
| Frontend build | `cd web && npm ci && npm run build` | exit 0 | ubuntu |
| FE type/lint (named targets) | `npm run type-check`/`lint` on T3-fixed files | no regression on fixed targets (full repo has pre-existing debt — track separately) | ubuntu |
| Eval dry-run | `python test/data/conqrai_eval/seed_conqrai_eval.py --dry-run` | structure + enums valid, ≥40 cases | ubuntu (no stack) |
| **Metadata schema validation** | `pytest conqr_knowledge/metadata/` | D1–D4 green (after S2-1) | ubuntu |
| **Leakage tests** | `pytest -m leakage` (Gateway negative tests) | **100% pass, 0 leaks** — **blocking** | ubuntu + stub/stack |
| Health smoke (if stack) | `curl -fsS …/v1/health/live` and `/ready` | live 200; ready 200 all-up / 503 dep-down | ubuntu service-containers or nightly |
| Full eval baseline | seed + `EvaluationRun` | nightly (needs 16GB+ stack) — not per-PR | nightly Linux runner |

**Now (pre-S2):** stages 1–5 (install, ruff, FE build, FE named targets, eval dry-run) — all runnable today on a Linux runner.
**After S2:** add metadata-validation + leakage tests as **blocking**; add health smoke + nightly eval baseline.
**Markers:** adopt `@pytest.mark.leakage` and keep RAGFlow's `p0/p1/p2`; per-PR runs `-m "p0 or p1 or leakage"`, nightly runs everything incl. the eval baseline.

---

## Appendix — Hard-constraint compliance check

| Constraint | How this plan complies |
|---|---|
| Don't implement all connectors now | Sprint 2 builds **0** connectors; Phase 2 wraps **1–2** reference connectors only. |
| Don't implement all governance in one sprint | Sprint 2 has **no** lifecycle/RBAC/audit; those are Phases 3. |
| Don't fork RAGFlow retrieval/parsing core | All ConqrAI logic in the **Gateway**; engine changes are additive (eval metrics, validation adapter). |
| Hub not mandatory | Standalone mode is the baseline; Hub = one optional `source_owner`. |
| External KB not mandatory | External connectors optional; disabling them leaves a working product (Phase 2 exit criterion). |
| Don't claim a feature exists unless verified | Every status code is code-verified; unmeasured items marked 🔬; eval numbers explicitly **not yet measured**. |
| Be explicit about missing features | Groups D/E/F/G/J and lifecycle/RBAC/audit/`source_url`/audio are flagged ❌ with rationale. |
| Prioritize standalone Conqr Knowledge | Phase 1 + Sprint 2 target the standalone product first; every phase preserves zero-dependency standalone operation. |

---

## RAG Quality KPI framework (implemented, offline-verified)

The measurable-evaluation gap is now closed in the product layer
(`conqr_knowledge/eval/`), additively and reversibly. RAGFlow retrieval/parsing
core is untouched; all product evaluation goes through the Knowledge Gateway.

**Implemented:** 11 KPI groups (`eval/metrics/`), targets + blocking/report gates
(`eval/targets.py`), additive dataset schema + validation (`eval/dataset.py`),
full scorer + breakdowns (`eval/scorer.py:score_case_full/aggregate_full`),
md/json/csv reports (`eval/report.py`), optional LLM judge (`eval/llm_judge.py`,
default `not_measured`), and the extended CLI (`eval/run_baseline.py`).

**Blocking gates (CI-fail):** `leakage_rate == 0`, every specific leakage rate
`== 0`, `filter_correctness == 1.0`, `error_rate`/`timeout_rate` within target. A
deliberately-leaking response is unit-tested to prove the gate catches it
(`tests/test_filter_leakage_metrics.py`) and that the CLI exits non-zero
(`tests/test_run_baseline_cli.py`).

**Status:** 203 unit tests green, ruff clean. No fabricated metrics; the only
generated report is a clearly-labelled **offline fixture** at
`reports/rag_quality/offline_fixture_sample/`. `BASELINE_REPORT.md` stays a
placeholder until a live run. **Remaining (live-only):** run the baseline against a
seeded 16 GB+ Linux RAGFlow stack and record the measured numbers.

See `conqr_knowledge/README.md` → *RAG Quality KPI framework* for KPI definitions,
formulas, gates, run commands and the post-baseline tuning loop.
