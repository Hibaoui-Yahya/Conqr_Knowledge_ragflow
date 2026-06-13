# ARCHITECTURE_DECISION_RECORD — ConqrAI Knowledge Layer

**Status:** Accepted (Sprint 1 approved); **amended by T10b (2026‑06‑13)** — Conqr Knowledge is a **standalone product**; Conqr Hub is **one optional source**, not the source of truth. The T10b amendment below supersedes any earlier "Hub is the source of truth" wording in this document.
**Date:** 2026‑06‑13
**Supersedes:** the IndusIQ‑scoped `IMPLEMENTATION_PLAN.md` / `IMPROVEMENT_ROADMAP.md` (industrial taxonomy + Arabic/Darija are **out of scope**).
**Owner:** yahya.hibaoui@conqrai.com
**Engine analysed:** RAGFlow `0.26.0` (cloned at `./ragflow`, HEAD `f671e7c`). Evidence cited as `path:line` relative to `ragflow/`.

---

## Context

ConqrAI is a SaaS suite of AI web apps:
- **Conqr Time** — timesheets, holidays, work‑time, HR/time processes.
- **Conqr Hub** — Confluence‑like knowledge platform; **one optional source/channel** for Conqr Knowledge (not a hard dependency — see T10b amendment).
- **Conqr CRM** — AI CRM, workflows, customer knowledge, lessons learned.
- **Conqr Top Talent** — HR/talent‑selection platform.

**Conqr Knowledge** is a **standalone product** (the knowledge operating system) that a customer can buy and use on its own. It owns the product layer (native knowledge management, source/connector management, metadata normalization, permissions, lifecycle, retrieval contract, agent access, audit hooks). RAGFlow is the underlying **engine** (ingestion, parsing, chunking, embedding, indexing, retrieval, citations, evaluation foundation). Conqr Knowledge agents and the suite apps query knowledge through APIs/MCP. RAGFlow is **not** itself a governed knowledge product (no lifecycle/approval, coarse RBAC — see `INDUSTRIAL_USE_CASE_FIT.md`); Conqr Knowledge supplies that product layer on top.

---

## T10b amendment — Conqr Knowledge is a standalone product (supersedes Hub‑as‑source‑of‑truth)

**Core principle (replaces "Conqr Hub is the source of truth"):**
> *Conqr Knowledge is the standalone knowledge product and knowledge operating system. Conqr Hub is one optional source. External KB providers are optional sources. RAGFlow remains the underlying ingestion, parsing, indexing, retrieval, and citation engine.*

A customer can **buy and use only Conqr Knowledge** — with no Conqr Hub, CRM, Time, or Top Talent. Through its own UI/API, Conqr Knowledge supports: upload knowledge, create knowledge manually, organize knowledge, manage knowledge bases (including **agent‑specific** KBs), validate/publish knowledge, retrieve knowledge, and expose knowledge to agents.

**Three modes (all first‑class):**
1. **Standalone** — the customer uses only Conqr Knowledge; they upload/create/organize/validate/retrieve knowledge directly. **No Conqr Hub dependency.**
2. **Suite‑integrated** — Conqr Hub/CRM/Time/Top Talent (and other ConqrAI apps) **push or sync** knowledge into Conqr Knowledge; their agents retrieve from it.
3. **External‑source** — Conqr Knowledge **connects to third‑party sources** (Confluence, Notion, SharePoint, Google Drive, OneDrive, websites/crawl, existing customer KBs, internal APIs, document repositories, CRM/ERP/helpdesk, future connectors). External sources are **optional integrations and must never become mandatory dependencies.**

**Layering:**
- **Conqr Knowledge (product layer):** source management, native knowledge management, connector management, metadata normalization, permissions, lifecycle, retrieval contract, agent access, audit hooks.
- **RAGFlow (engine):** ingestion, parsing, chunking, embedding, indexing, retrieval, citations, evaluation foundation.

**Impact on earlier ADRs:** ADR‑2 and ADR‑3 below are re‑scoped — Hub draft write‑back and Hub publish→index are the **suite‑mode** path (mode 2), *one* option among many, not the canonical/only path. In standalone mode, creation, validation/publish, and lifecycle happen **natively inside Conqr Knowledge**. The `source_owner`/`sync_mode`/`lifecycle_state` metadata (ADR‑6, expanded by T10b) makes knowledge **source‑agnostic** so all three modes share one retrieval contract and one governance model. This sprint delivers **architecture + metadata + evaluation‑readiness only** — no actual connectors and no full standalone product build yet.

---

## Decisions

### ADR‑1 — RAGFlow runs **headless** as the knowledge index/retrieval engine
RAGFlow is used via its **APIs only** (`/api/v1`, `/v1`, MCP `:9382`, Dify, OpenAI‑compatible). Its own web UI is **not** exposed to ConqrAI end‑users. No major RAGFlow UI work; no fork of its retrieval/parsing core.
- *Evidence it fits headless:* SDK `retrieve()` → `POST /retrieval` (`sdk/.../ragflow.py:187,223`); MCP server (`mcp/server/server.py`); Dify (`restful_apis/dify_retrieval_api.py`); OpenAI‑compatible (`restful_apis/openai_api.py`).

### ADR‑2 — RAGFlow is a **derived index**, never the system of record (re‑scoped by T10b)
RAGFlow holds a **derived, searchable copy** of knowledge; deleting/rebuilding an index must never lose knowledge. **T10b correction:** the system of record is **Conqr Knowledge** (the product layer). For *native* knowledge it is the canonical store; for *suite* sources (Hub/CRM/…) and *external* sources (Confluence/Notion/…) the originating system holds the canonical copy and Conqr Knowledge tracks provenance via `source_owner`/`source_id`/`source_url`/`content_hash`. Hub is **one** such source, not "the" source of truth.
- *Consequence:* approval/lifecycle is owned by the **product layer** (Conqr Knowledge), implemented natively for standalone mode and reconciled with source lifecycle in suite/external modes — see `lifecycle_state` (ADR‑6/T10b). Building the full lifecycle remains deferred (architecture + metadata only this sprint).

### ADR‑3 — Write/validation happens in the **product layer**; Hub draft write‑back is the suite‑mode option (re‑scoped by T10b)
Agents **retrieve** from the index but **write** new/updated/corrected knowledge into **Conqr Knowledge** (the product layer), where it enters `lifecycle_state` `draft → in_review → approved → published`. Only **published** content is retrievable in validated mode (gated by `lifecycle_state`).
```
Standalone:  Agent/User ─create/propose─► Conqr Knowledge (DRAFT) ─review/publish─► index (published)
Suite mode:  Agent ─propose─► Conqr Hub (DRAFT) ─publish in Hub─► sync ─► Conqr Knowledge ─► index
External:    Connector ─pull/scheduled─► Conqr Knowledge (status synced) ─► index
```
- *Consequence:* unapproved/AI‑generated content **never** becomes retrievable until published. In standalone mode this is enforced **natively** in Conqr Knowledge (no Hub needed); the Hub draft write‑back is **one** option used only in suite mode.

### ADR‑4 — A **ConqrAI Knowledge Gateway** brokers all access (apps/agents never call RAGFlow directly)
A thin ConqrAI service sits in front of RAGFlow and:
- injects `tenant_id` and taxonomy filters,
- enforces `visibility` / `sensitivity` / `product_scope` (the security/governance RAGFlow lacks — Issues H‑01/H‑05),
- holds RAGFlow service credentials (apps hold ConqrAI tokens, not RAGFlow keys),
- exposes a **stable retrieval contract** + an **MCP tool** reused by all four apps' agents,
- emits audit events.
- *Evidence retrieval can be filtered:* `metadata_condition` / `meta_data_filter` supported across `restful_apis/{dataset,document,chat,dify_retrieval,openai,chunk,bot}_api.py` and `services/dataset_api_service.py`.

### ADR‑5 — **Tenant isolation = one RAGFlow tenant (and index) per ConqrAI tenant**
RAGFlow indexes are named per tenant (`index_name(tenant_id)`, used e.g. in `chunk_feedback_service.py:187`). We map **one RAGFlow tenant per ConqrAI customer**, giving **index‑level isolation** out of the box. API keys are per‑tenant (`APIToken`, `db_models.py:1025`). Within a tenant, `workspace_id`/`product_scope`/`visibility` are **metadata filters**, not separate indexes.
- *Alternative rejected:* single shared index with `tenant_id` as a metadata filter only — weaker isolation, higher cross‑tenant leakage risk.

### ADR‑6 — **Source‑agnostic knowledge taxonomy stored as document/chunk metadata** (no schema fork; expanded by T10b)
The taxonomy is implemented as RAGFlow document metadata (`doc_metadata_service`) propagated to chunks and queried via `metadata_condition`. **T10b** makes it **source‑agnostic** so native, suite, and external knowledge share one model. Canonical fields:

| Field | Values / purpose | Maps to |
|-------|------------------|---------|
| `tenant_id` | ConqrAI customer | RAGFlow tenant + index (ADR‑5) |
| `workspace_id` | space within tenant | metadata filter |
| `product_scope` | `knowledge` \| `hub` \| `crm` \| `time` \| `top_talent` \| `shared` | metadata filter (`knowledge` = standalone Conqr Knowledge) |
| `source_owner` | `conqr_knowledge` \| `conqr_hub` \| `conqr_crm` \| `conqr_time` \| `conqr_top_talent` \| `confluence` \| `notion` \| `sharepoint` \| `google_drive` \| `onedrive` \| `website` \| `api` \| `external_kb` \| `other` | which system owns the canonical copy; filter/provenance |
| `source_type` | `knowledge_doc` \| `manual_note` \| `uploaded_file` \| `agent_knowledge` \| `hub_page` \| `crm_lesson` \| `crm_account` \| `time_policy` \| `talent_doc` \| `confluence_page` \| `notion_page` \| `sharepoint_doc` \| `drive_file` \| `website_page` \| `api_record` \| `external_kb_article` | metadata filter + UI badge |
| `source_id` | ID in the originating system | back‑link |
| `source_url` | canonical URL/deep‑link of the source | citation deep‑link |
| `sync_mode` | `native` \| `push` \| `pull` \| `scheduled` \| `manual_import` | how it entered Conqr Knowledge |
| `sync_status` | `synced` \| `pending` \| `failed` \| `deleted` \| `archived` | connector/sync health |
| `last_synced_at` | timestamp of last sync | freshness |
| `content_hash` | xxhash of content | incremental re‑index/dedup |
| `version` | source version at index time | dedup/freshness |
| `lifecycle_state` | `draft` \| `in_review` \| `approved` \| `published` \| `archived` \| `deprecated` | retrieval gating (only `published` in validated mode) |
| `visibility` | `private` \| `team` \| `workspace` \| `tenant` | gateway enforcement |
| `sensitivity` | `public` \| `internal` \| `confidential` \| `restricted` | gateway enforcement |
| `owner` | owner user id | filter/audit |
| `team` | owning team id | filter |
| `tags` | free tags | filter/boost |

- *Evidence:* RAGFlow `Document.content_hash` (`db_models.py:926`) already supports change detection for incremental re‑index. `sync_mode=native` covers standalone Conqr Knowledge (no external system); `push`/`pull`/`scheduled` cover suite and external connectors; `lifecycle_state` replaces the old binary `status` so standalone validation/publish is first‑class.

### ADR‑7 — **Ingestion is mode‑dependent; `sync_mode` records how each item arrived**
- **Native (standalone):** `sync_mode=native` — knowledge is uploaded/created/validated directly in Conqr Knowledge; no external system involved. This is the baseline and requires no connectors.
- **Suite push:** `sync_mode=push` — Hub/CRM/Time/Top Talent emit publish/update/unpublish events → upsert/delete with metadata (incremental via `content_hash`). Optional.
- **External pull/scheduled:** `sync_mode=pull|scheduled` — connectors to Confluence/Notion/SharePoint/Drive/website/API/external KBs (built on RAGFlow **Connectors** `Connector`/`Connector2Kb`, `db_models.py:1188`; `connector_service`; logged to `SyncLogs`). Optional; **never a mandatory dependency**.
- **Manual import:** `sync_mode=manual_import` — one‑off import of an existing KB/export.
- *T10b scope:* no actual Confluence/Notion/SharePoint connectors are built this sprint — only the metadata + evaluation are made connector‑ready.

### ADR‑8 — **Reuse RAGFlow's evaluation framework** for a ConqrAI retrieval eval set
We build a cross‑app ground‑truth set on `EvaluationDataset/Case/Run/Result` (`db_models.py:1276‑1338`) instead of Arabic/Darija. See `RETRIEVAL_EVAL_DATASET_CONQRAI.md`.

### ADR‑9 — **Do not fork; extend around the engine**
Standardize on the **RESTful `/api/v1`** surface; treat legacy `*_app.py` as deprecated for our integration. Keep parsing/retrieval core untouched; all ConqrAI logic lives in the Gateway + metadata + sync, plus minimal, additive backend changes (Sprint 1).

---

## Out of scope (explicit, per approved direction)
- Industrial machine/line/site/product taxonomy.
- Arabic/Darija retrieval.
- Full approval workflow inside RAGFlow (owned by Hub).
- Major UI redesign.
- Forking RAGFlow retrieval/parsing core.

## Consequences
**Positive:** fast path to a shared, governed‑at‑the‑edge knowledge layer; human validation reused from Hub; strong tenant isolation; agents integrate via one MCP/REST contract; no fork → easy upstream updates.
**Negative / risks:** the Gateway becomes a critical dependency (must be HA + audited); RAGFlow security defaults must be hardened before exposure (Sprint 1 T2); sync correctness (dedup, deletes, freshness) is now our responsibility; per‑tenant index model has provisioning/ops cost at scale.

## Open questions (need product/business decision)
1. **Tenant granularity:** confirm one RAGFlow tenant per ConqrAI customer (vs per workspace).
2. **Sensitivity model:** exact `sensitivity` levels and which roles may retrieve each.
3. **Hub draft API:** does Hub expose a draft‑create API + publish webhook today, or must we build it?
4. **Embeddings/LLM hosting:** cloud vs self‑hosted (data residency for customer knowledge).
5. **Citation deep‑links:** confirm `source_id` → app deep‑link scheme per app.
