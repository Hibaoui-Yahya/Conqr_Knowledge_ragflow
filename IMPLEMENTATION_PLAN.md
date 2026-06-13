# IMPLEMENTATION_PLAN.md

**Subject:** Concrete first‑wave implementation plan for adapting RAGFlow `0.26.0` to IndusIQ.
**Scope:** The first 10 tasks (Phase 1 stabilization + the seeds of Phase 2–3 governance). No code has been changed yet — this plan awaits approval.
**Convention:** file paths relative to `ragflow/`. Difficulty: S/M/L/XL as in `ISSUE_REGISTER.md`.

---

## Recommended first 10 tasks (in execution order)

### T1 — Unblock reproducible backend install (Issue C‑01) · **M** · no deps
**Why first:** nothing else backend can be built/tested until this is fixed.
**Files:** `pyproject.toml:55` (the `graspologic` git line), `uv.lock`, `download_deps.py`, `Dockerfile.deps`.
**Steps:** (1) confirm whether a maintained `graspologic` wheel on PyPI satisfies the GraphRAG code (`rag/graphrag/`); (2) if yes, replace the gitee pin with the PyPI version; (3) else mirror the fork to an internal index and point `[tool.uv.sources]` at it; (4) move it (and GraphRAG) behind an optional extra `[project.optional-dependencies].graph` so `uv sync` (core) succeeds without it; (5) regenerate `uv.lock`; (6) verify `uv sync --python 3.13` and a core import smoke test.
**Test:** `uv sync` succeeds; `python -c "import rag.nlp.search"` works; GraphRAG import guarded.
**Rollback:** revert `pyproject.toml`/`uv.lock`.

### T2 — Root `.env.example` + secret bootstrap + prod profile (Issues C‑02, L‑01) · **M** · after T1
**Files:** new `.env.example` (root), `docker/.env`, `docker/entrypoint.sh`, `api/apps/__init__.py:62` (CORS), `conf/service_conf.yaml.template`.
**Steps:** generate random secrets on first boot if unset; add `docker-compose.prod.yml` overlay with `REGISTER_ENABLED=0`, restricted `CORS_ALLOW_ORIGINS`, TLS notes; document all required env vars.
**Test:** prod profile boots with generated secrets; CORS rejects unlisted origin.
**Rollback:** keep dev defaults; overlay is additive.

### T3 — Green frontend gates: fix type‑check + lint, wire `getMetaKeys` (Issue H‑07, L‑04) · **M** · independent (FE)
**Files:** `web/src/pages/user-setting/data-source/constant/index.tsx:2272‑2275`, `.../data-source-detail-page/log-table.tsx:75‑87`, `.../setting-model/components/llm-header.tsx:17`, `web/src/services/knowledge-service.ts:20` (register `getMetaKeys` endpoint), `web/src/utils/register-server.ts:1`, `.eslintrc.cjs` (fix `check-file` rule for `__tests__`).
**Steps:** fix the `FormFieldConfig.options.value` typing, correct `RunningStatus` enum comparisons, type the `e` param, bind `getMetaKeys` to its backend route (`restful_apis/document_api.py` metadata keys), run `--fix`.
**Test:** `npm run type-check` and `npm run lint` exit 0; `npm run build` still green.
**Rollback:** git revert FE commit.

### T4 — CI pipeline (Issue L‑03) · **M** · after T1, T3
**Files:** `.github/workflows/*` (new), reuse `run_tests.py`, `pyproject.toml` markers, `web/package.json` scripts.
**Steps:** jobs for backend `ruff` + `pytest -m "p0 or p1"`, frontend `type-check`+`lint`+`build`+`jest`, Trivy scan (config `.trivyignore` exists). Required checks on PRs.
**Test:** CI green on a no‑op PR; red when a known error reintroduced.
**Rollback:** disable workflow.

### T5 — Startup readiness & health endpoints (Issue M‑10) · **S** · after T1
**Files:** `api/apps/__init__.py:40` (`settings.init_settings()`), `api/ragflow_server.py`, add `/health`/`/ready` route.
**Steps:** wrap datastore connects with retry + actionable errors; add liveness/readiness endpoints for compose/k8s healthchecks.
**Test:** start with ES down → clear error + `/ready` 503; all up → 200.
**Rollback:** revert wrapper.

### T6 — Industrial taxonomy: structured metadata schema (Issue M‑02, seeds Phase 3) · **L** · after T1, T2
**Files:** `api/db/db_models.py` (new `KnowledgeMetadataSchema` / extend `doc_metadata`), `api/db/services/doc_metadata_service.py`, `api/apps/restful_apis/document_api.py` + `dataset_api.py`, retrieval filter in `rag/nlp/search.py` (metadata filter path) and `Dialog.meta_data_filter` (`db_models.py:993`), FE `web/src/pages/dataset` metadata UI.
**Steps:** define schema for site/line/machine/product/department/equipment‑class + category (maintenance/quality/production/safety); validate on ingest; expose facet filters; thread filters into retrieval.
**Test:** ingest tagged docs; retrieval filtered by `machine=X & department=maintenance` returns only matching chunks.
**Rollback:** schema is additive; feature‑flag the UI.

### T7 — Document/chunk version history (Issue H‑03) · **L** · after T6
**Files:** new `DocumentVersion`/`ChunkRevision` models in `api/db/db_models.py`, `document_service.py`, `chunk_*` services, ingestion `rag/svr/task_executor.py` (snapshot on re‑parse), FE `chunk` page (history/diff).
**Steps:** capture revision on edit/re‑parse (who/when/why), soft‑delete, rollback API + UI.
**Test:** edit a chunk → prior revision retrievable; rollback restores it.
**Rollback:** versioning is write‑side additive; can disable capture.

### T8 — Knowledge lifecycle state machine + reviewer role (Issue C‑03; needs RBAC seed H‑01) · **XL** · after T6, T7
**Files:** `api/db/db_models.py` (add `lifecycle_state` to `Document`/insight entity + `Approval` table), `api/db/__init__.py:23` (add `EXPERT_REVIEWER` role), new `api/apps/restful_apis/review_api.py`, `api/db/services/` review service, retrieval gating in `rag/nlp/search.py` (only `published` in validated mode), FE review queue page.
**Steps:** states draft→in‑review→approved→published→deprecated; approval/rejection with comments; publish gate; reviewer dashboard.
**Test:** non‑published content excluded from validated retrieval; approve → becomes retrievable; audit recorded.
**Rollback:** default state `published` to preserve current behavior when feature‑flagged off.

### T9 — Confidence/groundedness scoring + guardrail (Issue M‑01) · **M** · after Phase‑1
**Files:** `rag/nlp/search.py` (post‑retrieval scoring), `api/db/services/dialog_service.py` (answer assembly), `Dialog.prompt_config` (`db_models.py:991`), FE chat answer component.
**Steps:** compute groundedness (citation coverage + similarity) per answer; show confidence; return `empty_response` when below threshold.
**Test:** ungrounded query → guardrail message + low confidence; grounded query → high confidence + citations.
**Rollback:** feature‑flag; default to current behavior.

### T10 — Arabic/Darija retrieval spike (Issue H‑04) · **M (spike) → L** · parallel, after Phase‑1
**Files:** `rag/nlp/rag_tokenizer.py:18` (Arabic normalization/segmentation hook), embedding selection (`rag/llm/embedding_model.py`, `docker/.env:189`), evaluation via `evaluation_service`.
**Steps:** add Arabic normalization (diacritics/alef/teh‑marbuta) + segmentation for the BM25 leg; benchmark multilingual embeddings (bge‑m3 vs Qwen3) on a small FR/AR/Darija eval set; tune hybrid weights per language.
**Test:** Arabic/Darija eval set retrieval@k improves vs embedding‑only baseline; documented.
**Rollback:** tokenizer hook gated by language; revert weights.

---

## Step‑by‑step implementation order & dependencies

```
T1 ──┬─► T2 ──► (prod ready)
     ├─► T5
     └─► T4 ◄── T3 (FE)            T3 independent of backend
T1 ──► T6 ──► T7 ──► T8            governance chain (critical for IndusIQ)
T6 ──► T9 (confidence uses filters/citations)
T1 ──► T10 (Arabic spike, parallel)
```
- **Parallelizable now:** T3 (frontend) ∥ T1/T2/T5 (backend) ∥ T10 spike.
- **Strict chain:** T1 → T6 → T7 → T8 (taxonomy → versioning → lifecycle).
- **T8 needs an RBAC seed** (add `EXPERT_REVIEWER` role) — minimal version inline; full RBAC (H‑01) is a later XL.

---

## Risks

- **T1:** PyPI graspologic may diverge from the fork's API → GraphRAG breakage. *Mitigation:* make it optional; pin a known‑good version; smoke test graphrag.
- **T6/T8:** schema/state changes touch retrieval + ingestion + UI → regression risk. *Mitigation:* feature flags, additive migrations, default to current behavior when off.
- **T8:** retrieval gating could hide existing content. *Mitigation:* backfill existing docs to `published`.
- **T10:** dialect data scarcity → hard to evaluate. *Mitigation:* curate a small labelled set with experts first.
- **General:** two API/UI generations (M‑04) → implement on the **RESTful + next‑UI** surface to avoid dead‑ends.

## Testing strategy

- **Unit:** services + new models (`pytest -m p1`); FE jest for new components.
- **Integration:** ingest→retrieve with taxonomy filters; lifecycle transitions; version rollback (against a Docker stack).
- **Eval:** `evaluation_service` runs per language/taxonomy, tracked over time (T9/T10).
- **Security:** CORS/registration/token TTL tests (T2); Trivy in CI (T4).
- **Gates:** `type-check`+`lint`+`build`+`pytest` required green (T4).

## Rollback strategy

- All schema changes are **additive migrations** with feature flags; defaults preserve current behavior.
- Each task is an isolated PR behind a flag; revert = disable flag or `git revert` the PR.
- Take a DB + index + MinIO backup before running migrations in any shared environment (ties to M‑09).

## Estimated difficulty (rollup)

| Task | Difficulty | Phase |
|------|-----------|-------|
| T1 | M | 1 |
| T2 | M | 1 |
| T3 | M | 1 |
| T4 | M | 1 |
| T5 | S | 1 |
| T6 | L | 3 (seed) |
| T7 | L | 3 |
| T8 | XL | 3 |
| T9 | M | 2 |
| T10 | M→L | 2/5 |

**First sprint (week 1–2):** T1, T2, T3, T5 (+ start T4, T10 spike). **Second sprint:** T4 done, T6, T9. **Then:** T7 → T8.
