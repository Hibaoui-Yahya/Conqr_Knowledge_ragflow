# IMPLEMENTATION_PLAN — ConqrAI Knowledge Layer

**Subject:** Implementation plan for using RAGFlow `0.26.0` as the headless ConqrAI knowledge layer.
**Supersedes:** the IndusIQ `IMPLEMENTATION_PLAN.md`. Architecture: `ARCHITECTURE_DECISION_RECORD_CONQRAI.md`. Phases: `ROADMAP_CONQRAI_KNOWLEDGE_OS.md`. Sprint 1 detail: `SPRINT_1_PLAN_CONQRAI.md`.
**Convention:** file paths relative to `ragflow/` (or noted as ConqrAI‑side / new). Difficulty S/M/L/XL.

> **T10b amendment:** Conqr Knowledge is a **standalone product**; Conqr Hub and all external providers are **optional** sources. The "Hub → index" tasks below are the **suite‑mode** path only. Standalone **native** knowledge management (upload/create/organize/validate/publish in Conqr Knowledge itself, incl. agent‑specific KBs) is the baseline (task **K0** below). External connectors (Confluence/Notion/SharePoint/Drive/website/API) are optional and **not built this sprint**. All paths share the source‑agnostic metadata model (`source_owner`/`sync_mode`/`lifecycle_state`, ADR‑6/T10b).

---

## Workstreams

| WS | Name | Where it lives | Notes |
|----|------|----------------|-------|
| WS‑A | RAGFlow stabilization | `ragflow/` (additive) | Sprint 1 (T1, T2, T3, T5, T10) |
| WS‑B | Knowledge Gateway | **new ConqrAI service** | broker, RBAC, audit, retrieval contract, MCP tool |
| WS‑C | Taxonomy & metadata | `ragflow/` metadata + Gateway | SaaS fields (ADR‑6) via `metadata_condition` |
| WS‑D | Source ingestion (native / suite / external) | Conqr Knowledge + Gateway + connectors | native upload/create; optional suite push; optional external pull |
| WS‑E | Evaluation | `ragflow/` `evaluation_service` + dataset | `RETRIEVAL_EVAL_DATASET_CONQRAI.md` |
| WS‑F | Governance/ops | Gateway + `ragflow/` config | RBAC, audit, security, monitoring, backups |

> **Rule:** all ConqrAI‑specific logic lives in **WS‑B/D (Gateway + sync)**. RAGFlow changes are **additive and minimal** (config, optional deps, health, metadata plumbing). No retrieval/parsing fork.

---

## Task list (post‑Sprint‑1, mapped to roadmap phases)

### Phase 1 — Gateway + tenant + taxonomy
- **K1 — Knowledge Gateway skeleton** (WS‑B, **L**, ConqrAI‑side). Auth (ConqrAI tokens), routing to RAGFlow `/api/v1`, per‑tenant RAGFlow credential store. *Depends:* T1, T2.
- **K2 — Tenant provisioning automation** (WS‑B, **M**). "ConqrAI customer → RAGFlow tenant + KB + API token" via RAGFlow admin/API (`APIToken` `db_models.py:1025`; `tenant_api.py`).
- **K3 — Taxonomy metadata schema** (WS‑C, **M**). Validate ADR‑6 fields on ingest (`doc_metadata_service`); reject unknown/invalid. *Files:* `api/db/services/doc_metadata_service.py`, `restful_apis/document_api.py`.
- **K4 — Filtered retrieval contract v1** (WS‑B+C, **M**). Gateway builds `metadata_condition` from {tenant, product_scope, visibility, sensitivity, tags}; calls retrieval; normalizes response with citations (`source_type`/`source_id`/deep‑link). *Evidence:* `metadata_condition` supported in `restful_apis/{dataset,document,dify_retrieval,openai}_api.py`.

### Phase 1 (baseline) — Native standalone knowledge management (T10b)
- **K0 — Native Conqr Knowledge management** (WS‑D, **L**, ConqrAI‑side). Conqr Knowledge UI/API to upload files, create manual notes, organize, manage KBs (incl. **agent‑specific** KBs), and validate/publish — writing to RAGFlow with `sync_mode=native` + `lifecycle_state`. **No Hub/external dependency.** This is the standalone product baseline; everything else (suite/external) is additive.

### Phase 2 — Source ingestion: suite + external (optional; T10b‑amended)
- **K5 — Suite push webhook → upsert** (WS‑D, **M**). Hub/CRM/Time/Top‑Talent publish/update → upsert with metadata (`sync_mode=push`); skip if `content_hash` unchanged.
- **K6 — Unpublish/delete + reconciliation** (WS‑D, **M**). Remove on delete/unpublish (`sync_status=deleted`); nightly drift reconciliation per `source_owner`.
- **K7 — Backfill + external connectors (future)** (WS‑D, **M→L**). One‑time import of an existing source; scaffold external connectors (Confluence/Notion/SharePoint/Drive/website/API) on RAGFlow Connectors with `sync_mode=pull|scheduled`. **Optional, never mandatory; connectors NOT built this sprint.**

### Phase 3 — Agents
- **K8 — MCP + OpenAI tool for retrieval** (WS‑B, **M**). Expose Gateway retrieval as an MCP tool (reuse `mcp/server/`) + OpenAI‑compatible tool; SDK examples for each app.
- **K9 — Answer grounding/confidence (light)** (WS‑B, **M**, Issue M‑01). Citation coverage + score in Gateway response; "insufficient evidence" path.
- **K10 — Agent → Hub draft write‑back** (WS‑D, **M**, ADR‑3). Agent tool calls Hub draft API with provenance; **never** writes RAGFlow. Drafts → Hub review → publish → K5 re‑index.

### Phase 4 — Governance
- **K11 — Gateway RBAC** (WS‑F, **L**, H‑01). roles × tenant/workspace/visibility/sensitivity.
- **K12 — Audit log** (WS‑F, **L**, H‑05). index writes, retrievals, draft write‑backs.
- **K13 — Security hardening** (WS‑F, **L**, C‑02/H‑02/M‑05/M‑07). token TTL/rotation, secrets manager, encryption at rest, sandbox for code tools, CVE scan.
- **K14 — Monitoring + backups** (WS‑F, **L**, M‑06/M‑09).

### Phase 5 — Advanced (later)
- **K15 GraphRAG** (needs T1), **K16 similar‑case**, **K17 cross‑app linking**, **K18 eval dashboard**.

---

## Dependencies

```
T1,T2 ─► K1 ─► K2,K4
K3 ───► K4 ─► K5 ─► K6,K7
K4 ───► K8 ─► K9,K10
K1.. ─► K11,K12,K13,K14 (pull security forward before external exposure)
T1 ───► K15
```

## Testing strategy
- **WS‑A (Sprint 1):** see `SPRINT_1_PLAN_CONQRAI.md` per‑task tests.
- **Gateway:** unit tests for filter construction (tenant/visibility/sensitivity → `metadata_condition`); contract tests against a RAGFlow test instance; **negative tests** for cross‑tenant/visibility leakage (must return empty).
- **Sync:** idempotency (re‑publish same content_hash = no‑op), delete propagation, reconciliation drift detection.
- **Eval (WS‑E):** `evaluation_service` runs on the ConqrAI eval set; track recall@k/MRR/nDCG/citation‑precision per `product_scope` (`RETRIEVAL_EVAL_DATASET_CONQRAI.md`).
- **Gates:** RAGFlow CI (`pytest -m "p0 or p1"`, ruff, FE type‑check/lint/build) + Gateway CI.

## Rollback strategy
- RAGFlow changes are **additive + flagged**; revert = disable flag / `git revert` the PR; `uv.lock`/`pyproject.toml` revert for T1.
- Gateway is a separate deployable; roll back independently.
- Index is **derived** (ADR‑2) → safe to rebuild from Hub at any time; always back up before destructive ops (no `DOC_ENGINE` switch without backup, M‑09).

## Difficulty rollup
Sprint 1: T1 M · T2 M · T3 M · T5 S · T10 M. Phase 1: K1 L · K2 M · K3 M · K4 M. Phase 2: K5 M · K6 M · K7 M. Phase 3: K8 M · K9 M · K10 M. Phase 4: K11–K14 L each.
