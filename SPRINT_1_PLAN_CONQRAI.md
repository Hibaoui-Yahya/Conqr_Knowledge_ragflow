# SPRINT 1 — Implementation Plan (exact files) — ConqrAI

**Scope (approved):** T1, T2, T3, T5, T10. RAGFlow changes are **additive, behind flags, no core fork**.
**Repo:** `./ragflow` (paths below relative to it). Status: **planned — awaiting go‑ahead to edit code.**
**Branch:** create `conqrai/sprint-1` (the clone has no git history of our own; init a branch before edits).

Legend: ➕ new file · ✏️ edit · 🔬 verify/no‑edit.

---

## T1 — Unblock reproducible backend install (Issue C‑01) · M

**Root cause:** `graspologic` is a **main** dependency pinned to **gitee.com** (`pyproject.toml:55`); the clone fails outside CN. It is only used by GraphRAG.

**Exact files**
- ✏️ `pyproject.toml`
  - `:55` remove `graspologic @ git+https://gitee.com/...` from `[project].dependencies`.
  - add `[project.optional-dependencies].graph = ["graspologic>=<ver>"]` (prefer a PyPI release; else mirror the fork to an internal index via `[tool.uv.sources]` near `:228`).
- ✏️ `uv.lock` — regenerate (`uv lock`).
- ✏️ `rag/graphrag/general/leiden.py` — make `graspologic`/`hierarchical_leiden` import **lazy** (import inside the function) with a clear error if the `graph` extra isn't installed.
- ✏️ `rag/graphrag/general/community_reports_extractor.py` — same lazy‑import guard.
- ✏️ `rag/graphrag/general/entity_embedding.py` — same lazy‑import guard.
- 🔬 `Dockerfile.deps` / `Dockerfile` — confirm the image build installs the `graph` extra (GraphRAG stays available in Docker).

**Steps:** (1) check if a PyPI `graspologic` satisfies the 3 call sites above; (2) move dep to optional extra; (3) lazy‑import in the 3 files; (4) `uv lock`; (5) `uv sync --python 3.13` (core, no `--all-extras`); (6) smoke import.

**Test**
- `uv sync --python 3.13` succeeds **without** network access to gitee.
- `python -c "import rag.nlp.search; import api.apps"` works.
- `python -c "import rag.graphrag.general.leiden"` works; calling Leiden without the extra raises a clear, actionable error; with `uv sync --extra graph` it works.

**Rollback:** revert `pyproject.toml` + `uv.lock`; the lazy imports are harmless to keep.

---

## T2 — Secure production profile + `.env.example` + secret bootstrap (Issue C‑02) · M

**Root cause:** shipped insecure defaults — shared datastore passwords (`docker/.env:42,82,103,111,138,146`), open CORS `*` (`api/apps/__init__.py:62`), open registration (`REGISTER_ENABLED=1`, `docker/.env:243`; read at `common/settings.py:228`), auto‑generated SECRET_KEY warning (`common/settings.py:195`).

**Exact files**
- ➕ `.env.example` (repo root) — documents **every** required var (datastore creds, `RAGFLOW_SECRET_KEY`, `REGISTER_ENABLED`, `CORS_ALLOW_ORIGINS`, `DOC_ENGINE`, embedding/model keys, `TZ`) with placeholders, **no real secrets**.
- ➕ `docker/docker-compose.prod.yml` — overlay that: sets `REGISTER_ENABLED=0`, requires secrets from env (no literals), pins `RAGFLOW_SECRET_KEY`, sets `CORS_ALLOW_ORIGINS`, adds TLS notes/healthchecks.
- ✏️ `api/apps/__init__.py:62` — replace `cors(app, allow_origin="*")` with origins from `CORS_ALLOW_ORIGINS` env (comma‑split; default to deny‑all/empty in prod). Keep `*` only when an explicit `RAGFLOW_DEV=1` flag is set.
- ✏️ `common/settings.py` — around `:162/:173/:195` ensure `RAGFLOW_SECRET_KEY` is **required** in prod (fail fast instead of auto‑generating); around `:228` keep `REGISTER_ENABLED` env‑driven (default `0` for prod overlay).
- ✏️ `docker/entrypoint.sh` — if `RAGFLOW_SECRET_KEY`/passwords unset **and** prod profile, generate strong secrets once (write to a mounted secrets file) or fail with guidance.
- 🔬 `docker/.env` — leave dev defaults but add a header pointer to the prod overlay + `.env.example`.
- ✏️ `conf/service_conf.yaml.template` — ensure it reads creds from env, not literals.

**Steps:** add overlay + example; env‑drive CORS; make SECRET_KEY mandatory in prod; bootstrap/validate secrets in entrypoint.

**Test**
- Prod overlay boots only when secrets are provided; missing `RAGFLOW_SECRET_KEY` → fail‑fast with a clear message.
- CORS: request from an unlisted origin is rejected; listed origin allowed.
- `REGISTER_ENABLED=0` → registration endpoint refuses new signups.

**Rollback:** overlay + example are additive; revert the CORS/settings edits to restore prior behavior.

---

## T3 — Green frontend type‑check + lint (Issue H‑07, L‑04) · M

**Root cause:** `tsc --noEmit` fails (exit 2) and ESLint reports 209 problems (75 errors); build passes only because Vite skips types.

**Exact files (type errors)**
- ✏️ `web/src/services/knowledge-service.ts:20,57‑58` — `getMetaKeys` is imported/bound but **not defined** in the api map → TS2339. Add `getMetaKeys` to the endpoint definitions (`web/src/utils/api.ts`) pointing at the backend metadata‑keys route (🔬 confirm route in `api/apps/restful_apis/document_api.py`), or remove the binding if unused.
- ✏️ `web/src/pages/user-setting/data-source/constant/index.tsx:2272,2275` — TS2322: option `value: boolean` vs expected `string`; fix the `FormFieldConfig.options` typing (allow `boolean|string` or coerce to string).
- ✏️ `web/src/pages/user-setting/data-source/data-source-detail-page/log-table.tsx:75,79,83,87` — TS2367: `RunningStatus` enum compared to string literals `"1","2","4","5"` (always false → **broken status filter**). Compare against the enum members.
- ✏️ `web/src/pages/user-setting/setting-model/components/llm-header.tsx:17` — TS7006: type the `e` parameter.

**Exact files (lint errors, representative)**
- ✏️ `.eslintrc.cjs` — the `check-file/folder-naming-convention` rule flags `src/utils/__tests__` (Jest convention) → add an exception for `__tests__`/`__mocks__`.
- ✏️ `web/src/utils/register-server.ts:1` — remove the unused `eslint-disable` (`guard-for-in`) directive.
- Run `npx eslint src --ext .ts,.tsx --fix` for the 14 auto‑fixable errors; resolve remaining `no-console`/`no-use-before-define` warnings as policy allows.

**Steps:** fix the 4 type‑error clusters; wire/remove `getMetaKeys`; fix lint config + directives; `--fix`.

**Test**
- `npm run type-check` exits 0.
- `npm run lint` exits 0 (or 0 errors, warnings within agreed budget).
- `npm run build` still exits 0.

**Rollback:** isolated FE PR; `git revert`.

---

## T5 — Health / readiness endpoints (Issue M‑10) · S

**Root cause:** backend resolves all datastores at import (`settings.init_settings()` `api/apps/__init__.py:40`; `api/ragflow_server.py:96`); no liveness/readiness probe.

**Exact files**
- ➕ `api/apps/health_app.py` — a tiny blueprint (auto‑discovered by the `*_app.py` globber, `api/apps/__init__.py:343`) exposing:
  - `GET /v1/health/live` → process up (no deps).
  - `GET /v1/health/ready` → checks MySQL (Peewee `close_connection`/simple query), Redis (`rag/utils/redis_conn`), doc engine (`settings.docStoreConn` ping), MinIO/storage → `200` all‑ok else `503` with per‑dependency status.
- 🔬 `api/ragflow_server.py:96‑105` — confirm readiness reflects `init_settings()`/`init_web_db()` completion.
- ✏️ `docker/docker-compose.yml` / `docker-compose.prod.yml` — add container `healthcheck` hitting `/v1/health/ready`.
- 🔬 `helm/` — add readiness/liveness probes (follow‑up if Helm is used).

**Steps:** add blueprint + per‑dependency checks; wire compose healthchecks.

**Test**
- All deps up → `/v1/health/ready` 200 with `{mysql:ok, redis:ok, doc_engine:ok, storage:ok}`.
- Stop ES → `/ready` 503 naming the failed dependency; `/live` still 200.

**Rollback:** delete the blueprint file; remove healthcheck lines.

---

## T10 — ConqrAI retrieval evaluation set (replaces Arabic/Darija) · M

> **Amended by T10b** (separate commit `T10b standalone-conqr-knowledge-and-external-sources`): the eval set is now **source‑agnostic** — it covers standalone **Conqr Knowledge** (native), suite sources, and **external** sources, with the expanded metadata model (`source_owner`, `sync_mode`, `lifecycle_state`, …) and leakage tests across tenant/visibility/sensitivity/lifecycle_state/source_owner. Conqr Knowledge is the standalone product; Hub and external providers are optional sources. See the ADR and `RETRIEVAL_EVAL_DATASET_CONQRAI.md`.

Build a cross‑app ground‑truth set on RAGFlow's evaluation models and run a baseline. **Full design + schema + examples + metrics in `RETRIEVAL_EVAL_DATASET_CONQRAI.md`.**

**Exact files / anchors**
- 🔬 `api/db/db_models.py:1276‑1338` — `EvaluationDataset/Case/Run/Result` (no model changes needed; `EvaluationCase.metadata` `:1300` carries app/product_scope tags).
- 🔬 `api/db/services/evaluation_service.py` — runner; confirm it computes retrieval metrics; extend metrics if needed (recall@k/MRR/nDCG/citation‑precision).
- ➕ `test/data/conqrai_eval/*.json` (or a seed script) — the curated cases (≥40, see proposal).
- ➕ a small seed/CLI to load the dataset via the evaluation API.

**Test**
- Dataset loads; an `EvaluationRun` completes against a seeded KB; `metrics_summary` populated.
- Baseline recall@5 / MRR recorded per `product_scope`; report committed.

**Rollback:** dataset/seed are additive (test data only).

---

## Sprint 1 sequencing

```
T1 ─┬─► (backend installable) ─► T5
    └─► T2 (secure prod profile)
T3  ── independent (frontend) ── can start immediately
T10 ── after T1 (needs a running backend + KB) ── start data curation in parallel now
```
- **Day 1 parallel:** T3 (FE) + T1 (deps) + start T10 case curation.
- **Then:** T2 (after T1 boots), T5 (after T1), T10 run (after a KB exists).

## Sprint 1 exit criteria
1. `uv sync --python 3.13` works offline‑of‑gitee; backend imports. (T1)
2. Prod profile boots with mandatory secrets, scoped CORS, registration off. (T2)
3. `type-check` + `lint` + `build` all green; data‑source status filter fixed. (T3)
4. `/v1/health/ready` reflects real dependency health; compose healthchecks pass. (T5)
5. A committed ConqrAI baseline retrieval‑quality report. (T10)
