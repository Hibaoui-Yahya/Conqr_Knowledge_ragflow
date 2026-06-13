# IMPROVEMENT_ROADMAP.md

**Subject:** Phased roadmap to evolve RAGFlow `0.26.0` into the IndusIQ industrial AI knowledge‑base platform.
**Principle:** Extend around the retrieval/ingestion/agent core; **do not fork** it. Add governance, lifecycle, taxonomy, RBAC, and Arabic/Darija as layers. Each phase ends in a demoable, deployable increment.

Issue IDs reference `ISSUE_REGISTER.md`.

---

## Phase 1 — Stabilization (1–2 weeks) — *make it reliable and reproducible*

Goal: a clean, secure‑by‑default, reproducibly‑installable system with green gates.

- **Unblock backend install (C‑01):** mirror/vendor `graspologic` to PyPI or an internal index; make GraphRAG an *optional extra* so core installs without the gitee dependency.
- **Reliable Docker path:** verify `docker compose` brings up the full stack from a prebuilt image; document a one‑command local bring‑up; add a root `.env.example` (L‑01).
- **Security defaults (C‑02):** first‑boot secret generation, restrict CORS to configured origins, default `REGISTER_ENABLED=0` in a prod profile.
- **Green frontend gates (H‑07):** fix `tsc` errors (`data-source/constant/index.tsx`, `log-table.tsx:75‑87`, `llm-header.tsx:17`), wire `getMetaKeys` (`knowledge-service.ts:20`), fix lint errors; add `type-check`+`lint`+`build` to CI.
- **CI that runs tests (L‑03):** stand up backend `pytest` (p0/p1) and frontend `jest` in CI; record baseline coverage.
- **Startup robustness (M‑10):** readiness checks + clear errors when MySQL/ES/Redis/MinIO are down.
- **Docs:** reconcile UmiJS→Vite, Python 3.13, sizing guide (M‑08).

**Exit criteria:** fresh clone → `docker compose up` works; CI green; no insecure defaults in prod profile.

---

## Phase 2 — Knowledge‑base MVP (2–4 weeks) — *prove the core loop on IndusIQ data*

Goal: an internal pilot KB with high‑quality ingest → retrieve → cite, plus the first expert touchpoint.

- **Dataset structure & upload flow:** validated multi‑format upload (PDF/DOCX/XLSX/PPTX/MD/images/audio), progress UX.
- **Document parsing & chunk inspection:** expose parser/chunker selection per dataset; chunk review/edit UI (exists — harden it).
- **Search & retrieval tuning:** hybrid + rerank; per‑dataset threshold/weight presets; retrieval test harness.
- **Citations everywhere:** ensure `do_refer` on; surface source + page highlight in answers.
- **Confidence scoring v1 (M‑01):** add a groundedness score + "insufficient evidence" guardrail to chat answers.
- **Basic expert‑insight capture (seed of C‑03):** a simple "expert note" content type + a `pending` flag, even before the full workflow.

**Exit criteria:** pilot users get cited, grounded answers on real IndusIQ docs; experts can submit notes.

---

## Phase 3 — Industrial adaptation (3–6 weeks) — *make it speak factory*

Goal: organize and govern knowledge by industrial entities, with the full expert‑validation lifecycle.

- **Industrial taxonomy (M‑02):** first‑class structured metadata — **site / line / machine / product / department / equipment‑class** — with schema validation, facet filters, and metadata‑scoped retrieval.
- **Category model:** maintenance / quality / production / safety / CMMS‑GMAO / OEE‑TRS tagging.
- **Expert approval workflow (C‑03):** lifecycle state machine **draft → in‑review → approved → published → deprecated**, reviewer roles, approval/rejection with comments, publish gate before content is retrievable in "validated" mode.
- **Version history (H‑03):** document & chunk revisions (who/when/why), diff, rollback, soft‑delete.
- **Correction/feedback workflow:** route user/expert corrections into the review queue (not just weight tuning).
- **Industrial templates:** ingestion + chat presets for maintenance SOPs, troubleshooting guides, quality NCRs, machine manuals.

**Exit criteria:** knowledge is filterable by industrial entity; nothing publishes without expert approval; full change history.

---

## Phase 4 — Agent integration (3–5 weeks) — *agents consume and improve knowledge*

Goal: external agents retrieve grounded knowledge and propose improvements under human control.

- **Retrieval API hardening:** stable `/retrieval` contract (filters by taxonomy + validation state), API keys scoped per agent/app.
- **Agent tool interface:** publish IndusIQ retrieval as an MCP tool + OpenAI‑compatible tool; SDK examples for CMMS/quality agents.
- **LangGraph/Dify integration:** wire RAGFlow retrieval into existing agent orchestration (Dify endpoint already exists; add LangGraph adapter if used).
- **Answer grounding:** enforce citation + confidence in agent answers; refuse when ungrounded.
- **Agent‑proposed knowledge updates (H‑06):** a "knowledge suggestion" entity + agent tool to submit new/corrected knowledge → lands in the Phase‑3 review queue.
- **Human validation layer:** expert dashboard to triage agent + user suggestions; approve → publish (+ version).

**Exit criteria:** an agent answers a maintenance question with cited, validated knowledge and can file a reviewed improvement suggestion.

---

## Phase 5 — Advanced intelligence (6–10 weeks) — *differentiated industrial AI*

Goal: move from retrieval to reasoning over industrial knowledge.

- **GraphRAG / knowledge graph:** entity graph of machines/parts/faults/causes; enable graph‑aware retrieval (`rag/graphrag/`, `KGSearch`). (Resolve C‑01 first.)
- **Root‑cause pattern detection:** mine recurring fault→cause→fix patterns across incidents.
- **Similar‑incident search:** retrieve historically similar breakdowns/NCRs by symptom + machine context.
- **Multimodal defect/image search (A gap):** embed defect images for visual similarity (machine‑photo → similar defects).
- **Audio/video transcription at scale (M‑03):** video→audio(ASR)+keyframe(CV) ingestion; searchable transcripts.
- **Automatic expert‑insight extraction:** propose candidate insights from transcripts/tickets for expert review.
- **Evaluation dashboard:** build on `evaluation_service`; track retrieval/answer quality per language and per taxonomy over time, incl. **Arabic/Darija (H‑04)**.

**Exit criteria:** measurable accuracy gains; graph + similar‑incident features in pilot; Arabic/Darija evaluated.

---

## Phase 6 — Production readiness (ongoing, overlapping) — *enterprise‑grade for clients*

Goal: secure, observable, recoverable, multi‑client.

- **Security hardening (C‑02, H‑02, M‑05, M‑07):** token TTL/rotation, secret manager, forced sandbox for code tools, encryption at rest, dependency CVE scanning (Trivy config exists `.trivyignore`).
- **RBAC (H‑01):** resource‑scoped roles (viewer/contributor/expert‑reviewer/admin) × KB/project/site; permission decorators on routes.
- **Audit logs (H‑05):** append‑only audit across create/edit/delete/approve/query; access logging.
- **Backups (M‑09):** scheduled MySQL/ES/MinIO backups + restore runbooks; guard engine switches.
- **Monitoring (M‑06):** Prometheus/Grafana, healthchecks, alerting, SLOs.
- **CI/CD:** build/test/scan/deploy pipelines; staged environments.
- **Docker production setup:** TLS, secrets, resource limits, HA for stateful services.
- **Performance optimization (M‑08):** right‑size embeddings, queue/throughput tuning, caching.
- **Tenant isolation:** if multi‑client, harden tenant boundaries (separate indexes/buckets/keys) or per‑client deployments.

**Exit criteria:** passes a security review; recoverable from backup; monitored with alerts; client‑ready.

---

## Sequencing notes

- **Phases 1 → 3 are the critical path** to a usable, governed IndusIQ MVP. Phase 6 items (RBAC, audit, security) should be pulled *forward* selectively before any external client exposure.
- **Phase 3 (lifecycle/taxonomy)** is the biggest differentiator and the biggest build — start its design during Phase 2.
- **C‑01** blocks GraphRAG (Phase 5) and clean installs (Phase 1) — fix early.
- **Arabic/Darija (H‑04)** spans C and Phase 5 evaluation — begin a spike in Phase 2 to de‑risk.
