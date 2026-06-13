# ISSUE_REGISTER.md

**Subject:** Structured issue & risk register for RAGFlow `0.26.0`, assessed for the IndusIQ industrial knowledge‑base use case.
**Convention:** `path:line` evidence. Severity = impact on *our* industrial deployment. Complexity = engineering effort to address (S ≤ 2d, M ≤ 1–2w, L ≤ 1mo, XL > 1mo). Priority = recommended order (P1 highest).

> "bug" = something broken vs its own intent. "gap" issues (missing capability for our use case) are tagged in Category and elaborated in `INDUSTRIAL_USE_CASE_FIT.md`.

---

## Critical

| ID | Sev | Category | Description | Evidence | Impact | Recommended fix | Cx | Pri |
|----|-----|----------|-------------|----------|--------|-----------------|----|----|
| C‑01 | Critical | DevOps/Architecture | Backend depends on a **gitee.com git fork** (`graspologic`) as a *main* dependency; install fails outside CN networks. | `pyproject.toml:55`; `uv sync` failure in DIAGNOSTIC_REPORT §1/§5 | Cannot install/build backend reproducibly; CI/onboarding/air‑gapped installs break. | Vendor graspologic to an internal mirror or PyPI; make GraphRAG an optional extra so core installs without it. | M | P1 |
| C‑02 | Critical | Security | Ships **insecure default secrets** for every datastore (`infini_rag_flow`) + open CORS `*` + open self‑registration. | `docker/.env:42,82,103,111,138,146,243`; `api/apps/__init__.py:62` | Trivial compromise if deployed as‑is; multi‑client data exposure. | Mandatory secret generation on first boot; restrict CORS to known origins; default `REGISTER_ENABLED=0` for prod profile. | M | P1 |
| C‑03 | Critical | AI/Data | **No expert validation / knowledge‑approval lifecycle.** Content is `valid/wasted` only; no draft→review→approve→publish, no expert sign‑off. | `Document.status` `db_models.py:929`; `chunk_feedback_service.py` is weight‑tuning only; `approve|publish|draft` search hits only canvas/agent files | Core IndusIQ requirement (human validation before publishing) is absent. | Build a knowledge‑lifecycle state machine + reviewer roles + approval UI/API. | XL | P1 |

## High

| ID | Sev | Category | Description | Evidence | Impact | Recommended fix | Cx | Pri |
|----|-----|----------|-------------|----------|--------|-----------------|----|----|
| H‑01 | High | Security/Architecture | **No granular RBAC**: only tenant roles (OWNER/ADMIN/NORMAL/INVITE) + coarse KB `me\|team`. `login_required` enforces auth, not permissions. | `api/db/__init__.py:23‑27`; `db_models.py:876`; `api/apps/__init__.py:237‑282` | Can't scope access by site/line/department/role; over‑broad reads; fails enterprise governance. | Add resource‑scoped RBAC (KB/document/project × role) and permission decorators. | XL | P2 |
| H‑02 | High | Security | **Access tokens never expire** — JWT decoded with `URLSafeTimedSerializer.loads()` without `max_age`; revocation only via DB rewrite on logout. | `api/apps/__init__.py:190,138` | Leaked token valid indefinitely; weak session hygiene. | Add token TTL + refresh; verify `max_age`; support rotation/revocation lists. | M | P2 |
| H‑03 | High | Data/Governance | **No document/chunk version history**; re‑parse/edit overwrites silently. Only agent canvases are versioned. | `Document` `db_models.py:905‑932` (no version field); `UserCanvasVersion:1090` exists only for canvases | No audit of knowledge changes; can't roll back bad edits; fails traceability needs. | Add content versioning (doc + chunk revisions, who/when/why), soft‑delete. | L | P2 |
| H‑04 | High | AI/Retrieval | **Arabic/Darija tokenization absent.** Tokenizer is CJK+Latin (`is_chinese`, `tradi2simp`); lexical/BM25 leg won't tokenize Arabic; relies entirely on embedding model. | `rag/nlp/rag_tokenizer.py:18‑57` | Weak hybrid retrieval for Arabic/Darija content & queries — a stated requirement. | Add Arabic normalization/segmentation; choose strong multilingual embeddings; validate hybrid weights per language. | L | P2 |
| H‑05 | High | Governance/Observability | **No comprehensive audit trail** (who created/edited/deleted/approved knowledge, who queried what). Only Langfuse LLM traces + pipeline log. | `TenantLangfuse:854`; `PipelineOperationLog:1162`; no generic audit table | Fails industrial compliance/traceability; incident forensics impossible. | Add append‑only audit log across entities + access logging. | L | P2 |
| H‑06 | High | AI | **No agent‑proposed knowledge‑update + human‑validation loop.** Agents retrieve only; there is no "suggest correction/new knowledge → expert approves → publish" path. | `agent/tools/retrieval.py`; absence confirmed by repo‑wide search (FUNCTIONALITY_MAP §11) | A flagship IndusIQ capability is missing. | Build "knowledge suggestion" entity + agent tool to submit + reviewer queue (depends on C‑03). | XL | P2 |
| H‑07 | High | UX/Build | **Frontend type‑check & lint are red** on the shipped branch (build passes only because Vite skips types). | DIAGNOSTIC §2–3 (`tsc` exit 2; eslint 75 errors/134 warnings); `knowledge-service.ts:20` `getMetaKeys` unbound | Latent bugs (e.g. dead status comparisons `log-table.tsx:75‑87`), unreliable refactors, no green CI gate. | Fix TS errors; wire `getMetaKeys`; add `type-check`+`lint` to CI as required. | M | P2 |

## Medium

| ID | Sev | Category | Description | Evidence | Impact | Recommended fix | Cx | Pri |
|----|-----|----------|-------------|----------|--------|-----------------|----|----|
| M‑01 | Med | AI/Retrieval | **No confidence/groundedness score** surfaced; hallucination control limited to `empty_response` + threshold gate. | `Dialog.prompt_config` `db_models.py:991`; `similarity_threshold:995` | Industrial users can't judge answer trust; ungrounded answers may slip through. | Add per‑answer groundedness/confidence scoring + "insufficient evidence" guardrail. | M | P3 |
| M‑02 | Med | Data/Governance | **No industrial taxonomy** (site/line/machine/product/department) as first‑class metadata; only free‑form per‑doc metadata + `meta_data_filter`. | `doc_metadata_service`; `Dialog.meta_data_filter:993`; KB has no taxonomy fields | Hard to organize/filter by industrial entity; weak governance. | Add structured metadata schema + facets + filtered retrieval + UI. | L | P3 |
| M‑03 | Med | AI/Ingestion | **No native video ingestion**; audio works via ASR but video needs external pre‑processing. | parsers `deepdoc/parser/` (no video); ASR `sequence2txt_model.py` | Training/troubleshooting videos can't be ingested directly. | Add video → audio (ASR) + keyframe (CV) pipeline component. | M | P3 |
| M‑04 | Med | Architecture/Maint. | **Two parallel API generations** (`*_app.py` vs `restful_apis/`) and **two UI generations** (`*` vs `next-*`). | `api/apps/__init__.py:342‑378`; `web/src/pages` (next‑*) | Duplicated surface, drift, confusion for integrators. | Pick RESTful + next‑UI as canonical; deprecate legacy with a timeline. | L | P3 |
| M‑05 | Med | Security | **Code/SQL execution agent tools** can run arbitrary code/SQL; sandbox is opt‑in. | `agent/tools/code_exec.py`, `exesql.py`; `docker/.env:251` (`SANDBOX_ENABLED` off) | RCE/data‑exfil risk if agents are exposed to untrusted input. | Force sandbox for code_exec; allowlist DBs for exesql; disable by policy. | M | P3 |
| M‑06 | Med | Observability | **No metrics/alerting/tracing stack** shipped (only Langfuse + file logs). | SYSTEM_ARCH §11; `docker-compose.yml:53` (Prometheus hint only) | Hard to run reliably for clients; no SLOs. | Add Prometheus/Grafana, healthchecks, structured logs, alerting. | L | P3 |
| M‑07 | Med | Security | **Secrets at rest unencrypted** by default (model API keys in `TenantLLM`). | `docker/.env:296‑299` (`RAGFLOW_CRYPTO_ENABLED` off) | Key leakage on DB compromise. | Enable column crypto / external secret manager by default for prod. | M | P3 |
| M‑08 | Med | Performance/Cost | Default embedding model needs **~25 GB RAM/VRAM**; full stack 16 GB+/50 GB+. | `docker/.env:186`; `CLAUDE.md:143` | Mis‑provisioning, high cost, slow ingest. | Default to a small multilingual model (e.g. bge‑small/m3 tier) + sizing guide. | S | P3 |
| M‑09 | Med | Data | Changing `DOC_ENGINE` requires `down -v` (**deletes volumes**). | `CLAUDE.md:135` | Accidental data loss. | Document/guard with migration tooling + backups; warn in UI. | S | P3 |
| M‑10 | Med | Reliability | Backend crashes at import if MySQL/ES/Redis/MinIO unreachable (`init_settings()` at import time). | `api/apps/__init__.py:40` | Brittle startup; poor failure messages. | Add readiness checks, retries, and clear diagnostics. | S | P3 |

## Low

| ID | Sev | Category | Description | Evidence | Impact | Recommended fix | Cx | Pri |
|----|-----|----------|-------------|----------|--------|-----------------|----|----|
| L‑01 | Low | Documentation | Stale stack docs (UmiJS vs Vite); Python version stated as 3.10‑3.13 in `CLAUDE.md` but `>=3.13` in pyproject. | `web/CLAUDE.md`; `AGENTS.md:10`; `pyproject.toml:7` vs `CLAUDE.md:139` | Onboarding confusion. | Reconcile docs; add root `.env.example`. | S | P4 |
| L‑02 | Low | UX | Defaults are Chinese‑oriented (`TZ=Asia/Shanghai`, default language Chinese when `LANG` zh). | `docker/.env:198`; `db_models.py:716,872` | Minor friction for non‑CN teams. | Localize defaults per deployment. | S | P4 |
| L‑03 | Low | Testing | 284 Python test files exist but **could not run** here; coverage/quality of integration tests unverified; FE tests not run. | DIAGNOSTIC §1 | Unknown test health. | Stand up CI that actually runs both suites. | M | P4 |
| L‑04 | Low | UX | Dead status comparisons in data‑source log filter (enum vs string literals). | `log-table.tsx:75‑87` (TS2367) | Log filtering by status silently broken. | Fix enum comparisons. | S | P4 |

---

## Theme rollup (mapped to your focus list)

- **Broken functionality:** H‑07, L‑04 (FE type/lint, dead comparisons, unbound `getMetaKeys`).
- **Poor error handling / startup:** M‑10.
- **Missing validation:** legacy `*_app.py` use `@validate_request`; RESTful uses Pydantic — inconsistent (M‑04).
- **Weak retrieval quality / citations / chunking:** citations exist (`search.py:242`) but no confidence (M‑01); Arabic weak (H‑04); chunking is configurable (positive).
- **Missing metadata / taxonomy:** M‑02.
- **Missing permissions / RBAC:** H‑01.
- **Missing expert validation:** C‑03, H‑06.
- **Security vulns:** C‑02, H‑02, M‑05, M‑07.
- **Scaling:** M‑06, M‑08.
- **Docker/deploy:** C‑01, M‑09.
- **Missing tests (verified):** L‑03.
- **Bad UX for industrial teams:** M‑02, L‑02 (no industrial framing/taxonomy).
- **Poor agent integration:** actually a strength (SDK `/retrieval`, MCP, Dify, OpenAI) — gap is the *write/propose* loop (H‑06).
- **Lack of audit/versioning:** H‑03, H‑05.
- **Missing observability:** M‑06.
