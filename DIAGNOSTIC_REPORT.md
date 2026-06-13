# DIAGNOSTIC_REPORT.md

**Subject:** Local diagnostics for RAGFlow `0.26.0`
**Host:** Windows 11 Pro (10.0.26200), PowerShell + Git Bash
**Toolchain detected:** Python 3.11.9, Node v22.14.0, Docker 29.1.3, uv (hermes), pnpm, npm
**Date:** 2026‑06‑13

> Important environment note: `pyproject.toml:7` requires **Python `>=3.13,<3.14`**; the host default is 3.11.9. `uv` manages a 3.13 toolchain itself, so this alone is not blocking — but it means **no non‑Docker run is possible with the system Python**.

---

## 1. Commands executed & results

| # | Command | Result | Notes |
|---|---------|--------|-------|
| 1 | `git clone --depth 1 https://github.com/infiniflow/ragflow.git ragflow` | ✅ Success | 3,628 files, HEAD `f671e7c`, v0.26.0 |
| 2 | Tool probes (`python/node/docker/uv/pnpm/npm --version`) | ✅ | versions above |
| 3 | `uv --directory ragflow sync --python 3.13 --all-extras` | ❌ **Failed (exit 1)** | git clone of `graspologic` from **gitee.com** failed — TLS/network (`schannel: server closed abruptly`, `early EOF`, `fetch-pack: invalid index-pack output`) |
| 4 | `npm --prefix ragflow/web install` | ✅ Success (exit 0) | node_modules installed |
| 5 | `npm run build` (web, `vite build --mode production`) | ✅ **Success (exit 0)** | production bundle builds |
| 6 | `npm run type-check` (`tsc --noEmit`) | ❌ **Failed (exit 2)** | multiple TS errors (see §2) |
| 7 | `npx eslint src --ext .ts,.tsx` | ❌ **Failed (exit 1)** | **209 problems: 75 errors, 134 warnings** |
| 8 | `uvx ruff check . --statistics` (backend) | ✅ **Clean (exit 0)** | no violations under project ruff config |

### Not executed (with reasons)
- **`uv run pytest` (backend unit/integration, 284 test files):** blocked — backend dependencies never installed (cmd #3). Cannot import `api/`, `rag/`, `agent/` without the environment.
- **Backend build / `launch_backend_service.sh`:** blocked — same dependency failure; also it is a bash launcher expecting Linux + running MySQL/ES/Redis/MinIO.
- **`docker build` / `docker compose up`:** **not attempted by choice.** The full stack pulls multi‑GB images (ES 8.11.3, MinIO, MySQL, ragflow:v0.26.0 which is large) and needs 16 GB+ RAM / 50 GB+ disk (`CLAUDE.md:143`). This would be long‑running and resource‑heavy on the dev laptop; recommended to run separately and is the canonical path that *should* work (it bundles a Linux Python 3.13 env and avoids the gitee issue if the image is prebuilt). The compose topology was validated by reading `docker/docker-compose.yml`, `docker-compose-base.yml`, and `docker/.env`.
- **DB migrations:** not run — requires a live MySQL and the backend env. Migrations are applied at startup by `docker/migration.sh` / `init.sql` and the `DatabaseMigrator` (`db_models.py:490`).

---

## 2. Frontend type-check failures (`tsc --noEmit`, representative)

```
src/pages/user-setting/data-source/constant/index.tsx(2272,5)  TS2322  FormFieldConfig: options.value boolean not assignable to string
src/pages/user-setting/data-source/constant/index.tsx(2275,3)  TS2322  (same)
src/pages/user-setting/data-source/data-source-detail-page/log-table.tsx(75,48) TS2367  RunningStatus enum vs "5" — no overlap
src/pages/user-setting/data-source/data-source-detail-page/log-table.tsx(79,47) TS2367  enum vs "1"
src/pages/user-setting/data-source/data-source-detail-page/log-table.tsx(83,44) TS2367  enum vs "4"
src/pages/user-setting/data-source/data-source-detail-page/log-table.tsx(87,46) TS2367  enum vs "2"
src/pages/user-setting/setting-model/components/llm-header.tsx(17,23)  TS7006  Parameter 'e' implicitly 'any'
src/services/knowledge-service.ts(20,3)  TS2339  Property 'getMetaKeys' does not exist on API map
```
**Interpretation:** The repo ships with a **type‑check‑red main branch**. The production build passes only because `vite build` transpiles without type‑checking. `getMetaKeys` referenced but not registered (`knowledge-service.ts:20`) indicates an unfinished metadata‑keys endpoint binding. The `log-table.tsx` comparisons against string literals `"1","2","4","5"` against a `RunningStatus` enum are dead/incorrect comparisons (status filtering for the data‑source log will not match).

## 3. Frontend lint failures (ESLint, 75 errors / 134 warnings)

Representative error classes:
- `check-file/folder-naming-convention` — `src/utils/__tests__` folder violates KEBAB_CASE rule (rule misconfigured vs Jest convention).
- `Unused eslint-disable directive` — e.g. `src/utils/register-server.ts:1` (`guard-for-in`).
- `no-console` (warnings), `@typescript-eslint/no-use-before-define` (warnings), implicit‑any patterns.

14 errors are auto‑fixable (`--fix`).

## 4. Backend lint (ruff)

Clean (exit 0) against the project config (`pyproject.toml:243‑249`, line‑length 200, `ASYNC`/`ASYNC1` selected, `E402` ignored, `rag/svr/discord_svr.py` excluded). The Python source is lint‑consistent; this is a positive signal of code hygiene.

---

## 5. Missing dependencies / install blockers

1. **`graspologic @ git+https://gitee.com/infiniflow/graspologic.git@38e680c` (`pyproject.toml:55`)** — a **main (non‑optional)** dependency hosted on **gitee.com**. Cloning fails from this network (TLS reset / early EOF). This single line blocks the *entire* `uv sync`, hence all backend diagnostics. gitee.com is frequently slow/blocked outside mainland China.
2. The default install also pulls a very large ML dependency set (`anthropic`, `cohere`, `dashscope`, `crawl4ai`, `browser-use`, `bio`, `akshare`, OCR/vision stacks, etc.) via `--all-extras` — heavy and slow even when networks are healthy.
3. Image embedding models are **not** in the Docker image since v0.22 (`docker/.env:164`) — embeddings need an external service (TEI/cloud) configured.

## 6. Configuration issues

- **All datastore passwords default to `infini_rag_flow`** (`docker/.env:42,82,103,111,138,146`) — ships with insecure defaults despite the in‑file warning.
- **Open self‑registration** by default (`REGISTER_ENABLED=1`, `docker/.env:243`).
- **CORS `allow_origin="*"`** (`api/apps/__init__.py:62`) with cookie sessions.
- **`TZ=Asia/Shanghai`** default (`docker/.env:198`) — must be set per deployment region.
- Default embedding model `Qwen/Qwen3-Embedding-0.6B` needs **~25 GB RAM/VRAM** (`docker/.env:186`) — easy to mis‑provision.
- Stale dev docs: `web/CLAUDE.md`/`AGENTS.md` say **UmiJS** but the build is **Vite** (`web/package.json`).

## 7. Build issues

- Frontend **type‑check and lint are red** (§2–3) though the bundle builds. CI quality gates would fail on `type-check`/`lint`.
- No `.env.example` at repo root for non‑Docker backend; configuration knowledge is spread across `docker/.env`, `conf/service_conf.yaml.template`, and `pyproject.toml`.

## 8. Runtime issues (inferred / cannot fully verify locally)

- App not started locally (deps blocked). Runtime behavior assessed by code reading only. The backend assumes MySQL+ES+Redis+MinIO all reachable at boot; missing any will crash `settings.init_settings()` (`api/apps/__init__.py:40`).
- LLM timeouts raised to 600 s (`api/apps/__init__.py:73`), implying historically slow/hanging LLM calls.

## 9. Security issues (summary; full list in ISSUE_REGISTER.md)

- Insecure default secrets, open CORS, open registration.
- Non‑expiring signed access tokens (`URLSafeTimedSerializer.loads` without `max_age`, `api/apps/__init__.py:190`).
- Agent `code_exec`/`exesql` tools enable arbitrary code/SQL; sandbox is **opt‑in** (`docker/.env:251`).
- Secrets at rest unencrypted unless `RAGFLOW_CRYPTO_ENABLED` set (`docker/.env:296`, default off).
- `MAX_CONTENT_LENGTH` 1 GiB upload (`api/apps/__init__.py:81`) — DoS/abuse surface without rate limiting.

## 10. Performance risks

- Default embedding model RAM/VRAM ~25 GB; ES JVM + OB/Infinity all memory‑hungry (`MEM_LIMIT≈8 GB`, `docker/.env:65`).
- GraphRAG/RAPTOR are expensive LLM‑heavy batch jobs.
- Single Redis‑stream queue; throughput bounded by `WS` workers and `THREAD_POOL_MAX_WORKERS=128`.
- `insert_citations` does token‑level similarity per answer — O(sentences × chunks) cost per response (`search.py:242`).

## 11. Data risks

- No document/chunk versioning → edits/re‑parses overwrite silently.
- Switching `DOC_ENGINE` requires `down -v` (**volume wipe**, `CLAUDE.md:135`) — accidental data loss if misused.
- No backup tooling shipped for MySQL/ES/MinIO; operator responsibility.
- Coarse permissions → over‑broad read access to KBs within a tenant.

## 12. Unclear / undocumented behavior

- Relationship/cutover plan between legacy `*_app.py` and `restful_apis/` (and `*` vs `next-*` pages) is undocumented.
- The **Go** components (ports 9383/9384, `API_PROXY_SCHEME=hybrid`) are barely documented; default is pure‑Python.
- `getMetaKeys` frontend binding has no server counterpart wired (`knowledge-service.ts:20`).
- Exact behavior of `chunk_feedback` weighting on retrieval ranking is opt‑in and lightly documented.

---

## 13. Diagnostic conclusion

The **frontend builds and the backend source is lint‑clean**, indicating a healthy, actively maintained codebase. However, **(a)** the backend is **not installable as‑is on this host** due to the gitee `graspologic` pin, **(b)** the frontend **type‑check and lint gates are failing** on the shipped branch, and **(c)** the default configuration is **insecure for production**. None of these are fatal — all are addressable in a Stabilization phase (see `IMPROVEMENT_ROADMAP.md` Phase 1). The intended and reliable path to a running system is **Docker Compose with a prebuilt image**, which sidesteps the local install blockers.
