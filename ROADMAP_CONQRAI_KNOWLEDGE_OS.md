# ROADMAP — ConqrAI Knowledge OS

**Subject:** Phased roadmap to use RAGFlow `0.26.0` as the headless knowledge layer for the ConqrAI suite (Time, Hub, CRM, Top Talent).
**Supersedes:** `IMPROVEMENT_ROADMAP.md` (IndusIQ). Architecture per `ARCHITECTURE_DECISION_RECORD_CONQRAI.md`.
**Principle (T10b‑amended):** **Conqr Knowledge is the standalone knowledge product/OS**; RAGFlow = the underlying engine (ingestion/parsing/index/retrieval/citations); the Knowledge Gateway = the brokered, governed access layer. Conqr Hub is **one optional source**; external KB providers (Confluence/Notion/SharePoint/Drive/website/API/external KB) are **optional** sources. Three modes: **standalone** (no Hub), **suite‑integrated** (apps push/sync), **external‑source** (connectors). Extend, don't fork.

> **T10b note:** phrases below like "publish in Hub → index" describe **suite mode** only. In **standalone mode** create/validate/publish happen natively in Conqr Knowledge; in **external mode** connectors pull content. All three share one source‑agnostic metadata model (`source_owner`, `sync_mode`, `lifecycle_state`, …) — see the ADR.

Issue IDs reference `ISSUE_REGISTER.md`.

---

## Phase 0 — Stabilization (**Sprint 1, approved**) — *make RAGFlow installable, secure, observable*

Tasks **T1, T2, T3, T5, T10** (exact files in `SPRINT_1_PLAN_CONQRAI.md`).
- **T1** unblock backend install (graspologic / GraphRAG optional) — C‑01.
- **T2** secure prod profile + `.env.example` + secret bootstrap — C‑02.
- **T3** green frontend type‑check + lint (keeps engine maintainable) — H‑07.
- **T5** `/health` + `/ready` endpoints — M‑10.
- **T10** ConqrAI retrieval evaluation set (replaces Arabic/Darija) — see `RETRIEVAL_EVAL_DATASET_CONQRAI.md`.

**Exit:** clean reproducible install; secure defaults; CI gates green; health probes; a baseline retrieval‑quality number for ConqrAI content.

---

## Phase 1 — Knowledge Gateway + tenant model (2–3 weeks) — *the brokered access layer*

- **ConqrAI Knowledge Gateway** service (new, in ConqrAI stack): single entry for retrieval; injects `tenant_id` + taxonomy filters; enforces `visibility`/`sensitivity`/`product_scope`; holds RAGFlow service creds; emits audit events (ADR‑4).
- **Tenant provisioning:** automate "create ConqrAI customer → create RAGFlow tenant + KB(s) + API key" (ADR‑5).
- **SaaS taxonomy metadata (ADR‑6):** define + validate the metadata schema; thread it through ingest + `metadata_condition` retrieval.
- **Stable retrieval contract v1:** request {query, tenant, product_scope, source_owner, filters, top_k, rerank} → response {chunks, scores, citations(source_owner/source_type/source_id/source_url)}.
- **Native standalone knowledge management (T10b):** Conqr Knowledge's own UI/API to upload, create manually, organize, manage KBs (incl. **agent‑specific** KBs), and validate/publish — `sync_mode=native`, no Hub or external dependency.

**Exit:** a **standalone** Conqr Knowledge customer (no Hub) can create/validate/retrieve knowledge; and any suite app can query the Gateway for tenant‑isolated, filtered, cited results.

---

## Phase 2 — Source ingestion: native + suite + external (2–3 weeks) — *source‑agnostic indexing* (T10b‑amended)

- **Native (baseline):** content created/uploaded in Conqr Knowledge is indexed directly (`sync_mode=native`). No connectors required.
- **Suite push (optional):** Hub/CRM/Time/Top‑Talent publish/update/unpublish events → upsert/delete with metadata (`sync_mode=push`, ADR‑7).
- **External pull (optional, future connectors):** Confluence/Notion/SharePoint/Drive/website/API/external‑KB via RAGFlow Connectors (`sync_mode=pull|scheduled`). **Never mandatory.** *(Connectors are NOT built in this sprint — metadata + eval are made connector‑ready only.)*
- **Incremental sync** via `content_hash`; deletes/archival via `sync_status`; reconciliation job; `last_synced_at`/freshness metrics.

**Exit:** content from any enabled source (native, suite, external) is retrievable with correct `source_owner` provenance and citations; disabling all external/suite sources still leaves a fully working standalone product.

---

## Phase 3 — Agent integration across the suite (3–4 weeks) — *one knowledge layer, four apps*

- **MCP tool + OpenAI‑compatible tool** exposing Gateway retrieval; SDK snippets for Time/CRM/Hub/Top‑Talent agents (ADR‑1).
- **Answer grounding:** require citations + confidence; refuse when ungrounded (Issue M‑01, light version).
- **Agent → Hub draft write‑back (ADR‑3):** agent tool that creates a **Hub draft** (new/correction) with provenance; never writes to RAGFlow. Drafts flow through Hub review → publish → re‑index.
- **Per‑app retrieval profiles:** product_scope routing (e.g., CRM agent defaults to `crm`+`shared`).

**Exit:** agents in all four apps retrieve from the same layer and can propose knowledge that lands as Hub drafts.

---

## Phase 4 — Governance hardening for SaaS (3–5 weeks) — *enterprise‑ready edges*

- **RBAC at the Gateway (H‑01):** roles (viewer/contributor/agent/admin) × tenant/workspace/visibility/sensitivity — enforced in the Gateway, not RAGFlow.
- **Audit trail (H‑05):** append‑only log of index writes, retrievals (who/what/filters), draft write‑backs.
- **Security hardening (C‑02, H‑02, M‑05, M‑07):** token TTL/rotation, secrets manager, encryption at rest, force sandbox for any code tools, CVE scanning (Trivy).
- **Monitoring/backups (M‑06, M‑09):** Prometheus/Grafana, alerting, scheduled backups of MySQL/index/object store; guard `DOC_ENGINE` switches.

**Exit:** passes an internal security review; full audit; recoverable; monitored.

---

## Phase 5 — Advanced knowledge intelligence (later) — *differentiation*

- **GraphRAG** over the corpus (requires T1 graspologic fix) — entity graph across customer/account/lessons.
- **Similar‑case retrieval** (CRM lessons learned, recurring issues).
- **Cross‑app knowledge linking** via `source_type`/`source_id`.
- **Multimodal** (diagrams/screenshots/voice notes) where useful.
- **Evaluation dashboard** on `evaluation_service`, tracking quality per app/product_scope over time.

---

## Sequencing & dependencies

```
Phase 0 (Sprint 1: T1,T2,T3,T5,T10)
   └─► Phase 1 (Gateway + tenant + taxonomy)   ── needs T1 (install), T2 (secure), metadata_condition
         └─► Phase 2 (Hub → index sync)          ── needs taxonomy + Gateway
               └─► Phase 3 (agents + Hub draft write‑back)
                     └─► Phase 4 (RBAC, audit, security, monitoring) — pull security forward before any external exposure
                           └─► Phase 5 (GraphRAG, similar‑case, dashboards) — needs T1
```

**Deferred (not now):** industrial taxonomy, Arabic/Darija, in‑RAGFlow approval workflow, UI redesign, core fork.
