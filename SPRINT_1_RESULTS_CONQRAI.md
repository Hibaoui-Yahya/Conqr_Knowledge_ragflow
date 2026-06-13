# Sprint 1 Results — ConqrAI Knowledge Layer (RAGFlow stabilization)

**Branch:** `conqrai/sprint-1` (in `./ragflow`). 5 commits, one per task.
**Date:** 2026-06-13. **No code reverted; no docs deleted.**

| Commit | Task |
|--------|------|
| `1de8930` | T1 install / graphrag optional |
| `338ea16` | T3 frontend gates |
| `3cf8cba` | T2 prod security profile |
| `5521fff` | T5 health/readiness |
| `6763bcf` | T10 ConqrAI eval dataset |

---

## Environment blocker (affects what could be runtime-verified)
The RAGFlow **backend cannot be installed on this Windows host**: `infinity-sdk`
(a core dep) pulls `datrie`, a C-extension with **no Windows/Python-3.13 wheel**
(needs MSVC to build). This is unrelated to any Sprint-1 change and is why
RAGFlow targets Docker/Linux. Consequently the backend import/run tests and the
evaluation run must be executed in the Docker/Linux image. Everything that
**could** be verified here was (lock resolution, ruff, frontend build/type/lint,
JSON/seed dry-run) — results below are real, not assumed.

---

## What changed and why

### T1 — Reproducible install (no gitee)
- `pyproject.toml`: removed `graspologic @ git+https://gitee.com/...` from core
  deps; added optional extra `[project.optional-dependencies].graph =
  ["graspologic>=3.4.1"]`; added uv `override-dependencies = ["beartype>=0.20.0"]`
  because public graspologic pins `beartype<0.19` (the gitee fork existed only to
  relax that). `uv.lock` regenerated → graspologic **v3.4.4 from PyPI**.
- `rag/graphrag/general/leiden.py`, `entity_embedding.py`: graspologic imported
  **lazily** inside the functions with a clear error: *"GraphRAG requires the
  optional 'graph' extra (graspologic). Install it with: uv sync --extra graph"*.
- `community_reports_extractor.py`: documented (pulls graspologic transitively
  via `leiden.run()`, guarded there).

### T2 — Secure production profile (opt-in, dev defaults unchanged)
- `common/settings.py`: `is_production()` (gated on `RAGFLOW_DEPLOYMENT_MODE=
  production`). In prod: `RAGFLOW_SECRET_KEY` mandatory (fail fast); registration
  defaults OFF.
- `api/apps/__init__.py`: CORS now env-driven — `CORS_ALLOW_ORIGINS` allowlist,
  `*` only with `RAGFLOW_DEV=1`, otherwise deny + warn.
- `docker/docker-compose.prod.yml` (new): sets prod mode; `${VAR:?...}` makes
  `compose up` refuse to start without `RAGFLOW_SECRET_KEY` / `CORS_ALLOW_ORIGINS`;
  adds readiness healthchecks.
- `docker/entrypoint.sh`: prod fail-fast on missing/weak secret or default
  datastore passwords.
- `.env.example` (new): all required vars, placeholders only.
- `docker/.env`: header → `.env.example` + prod overlay; `RAGFLOW_DEV=1` keeps
  local/dev CORS permissive.
- `conf/service_conf.yaml.template`: **already** env-driven via the entrypoint
  `${VAR:-default}` substitution — no change needed.

### T3 — Frontend gates (named errors fixed; see caveat)
- `log-table.tsx`: replaced dead `=== '5'/'1'/'4'/'2'` comparisons (always false
  vs the `RunningStatus` name-enum) with `RunningStatusOld.*`; widened
  `IDataSourceLog.status` to `RunningStatus | RunningStatusOld`. **Real bug fix.**
- `llm-header.tsx`: typed the onClick event param.
- `api.ts` + `dataset_api.py`: wired `getMetaKeys` → new `GET
  /datasets/metadata/keys` route delegating to `DocMetadataService.
  get_metadata_keys_by_kbs` with per-KB tenant accessibility filtering.
- `dynamic-form.tsx`: allow `string | boolean` option values; coerce to string
  at the two consumers that require strings (fixes `constant/index.tsx`).
- `.eslintrc.cjs`: scoped override so Jest `__tests__`/`__mocks__` bypass the
  KEBAB_CASE folder rule. `register-server.ts`: removed an unused eslint-disable.

### T5 — Health / readiness
- `api/apps/health_app.py` (new, auto-discovered → `/v1/health`):
  `/v1/health/live` (200, no deps) and `/v1/health/ready` (DB + Redis + doc
  engine + storage; 200 all-ok else 503 naming failures; unauthenticated).
- `docker/docker-compose.yml` + prod overlay: container healthchecks → `/v1/health/ready`.
- Helm probes: deferred follow-up (chart untouched to keep the change minimal).

### T10 — ConqrAI retrieval eval dataset
- `test/data/conqrai_eval/`: `conqrai_retrieval_eval.json` (originally 19 cases;
  **expanded to 35 by the later T10b commit** — see below), `seed_conqrai_eval.py`
  (loads via `EvaluationService`; `--dry-run`), `README.md`, `BASELINE_REPORT.md`.

---

## How to run

### Production profile
```bash
cp ragflow/.env.example ragflow/docker/.env   # then fill in real secrets
export RAGFLOW_SECRET_KEY=$(openssl rand -hex 32)
export CORS_ALLOW_ORIGINS="https://app.conqrai.com"
docker compose -f docker/docker-compose.yml -f docker/docker-compose.prod.yml up -d
# Missing RAGFLOW_SECRET_KEY / CORS_ALLOW_ORIGINS -> compose refuses to start.
```

### Health checks
```bash
curl -fsS http://<host>:9380/v1/health/live      # {"status":"alive"}
curl -fsS http://<host>:9380/v1/health/ready      # 200 all-ok, else 503 + failed[]
```

### Eval dataset
```bash
# structural validation (no backend):
PYTHONPATH=$(pwd) python test/data/conqrai_eval/seed_conqrai_eval.py --tenant-id x --user-id y --dry-run
# seed (backend running) + map placeholder doc/chunk ids first (see README):
PYTHONPATH=$(pwd) python test/data/conqrai_eval/seed_conqrai_eval.py --tenant-id <T> --user-id <U> --kb-ids kb1,kb2
```

### GraphRAG (optional)
```bash
uv sync --python 3.13 --extra graph   # installs graspologic; verify in Linux
```

---

## Linux (Docker) validation — T1 CONFIRMED ✅
Ran the full T1 acceptance in a Linux container (`ghcr.io/astral-sh/uv:python3.13-bookworm`,
repo bind-mounted):
- ✅ `uv sync --frozen --python 3.13` — **Installed 467 packages, SYNC_EXIT=0**, including
  **`Built datrie==0.8.3`** (the C-extension that fails on Windows). No gitee; graspologic
  excluded from core.
- ✅ `import rag.graphrag.general.leiden` — works without graspologic.
- ✅ Lazy guard — `leiden.run()` without the extra raises the exact message
  *"GraphRAG requires the optional 'graph' extra (graspologic). Install it with: uv sync --extra graph"*.
- ✅ `uv sync --extra graph` + `import graspologic` — both succeed (de-risks public
  graspologic v3.4.4 + beartype 0.20 override on Py3.13).
- ⚠️ `import rag.nlp.search` standalone — fails on a **pre-existing circular import**
  (`REDIS_CONN` in `rag.utils.redis_conn`), unrelated to T1; does not occur under the
  app's normal bootstrap order.

## Still NOT run here (need a 16 GB+ Linux/CI host)
- `pytest -m "p0 or p1"` — needs the backend env + live services.
- Live `/v1/health/*` and a real `EvaluationRun` — need the full stack; the local
  Docker VM has only ~8 GB RAM (ES+MySQL+MinIO+Redis+ragflow won't fit reliably).

What WAS verified on Windows host: `uv lock` + `uv lock --check` (no gitee), `ruff` on all
changed Python (clean), `npm run build` (exit 0), the seed `--dry-run`.
The frontend `tsc`/`eslint` gates do NOT reach 0 — see Risks.

---

## T10b addendum (follow-up commit, post product correction)
A product clarification arrived after Sprint 1: **Conqr Knowledge is a standalone
product**; Conqr Hub and external KB providers are **optional** sources (three modes:
standalone / suite-integrated / external). A single scoped commit
`T10b standalone-conqr-knowledge-and-external-sources` updated the architecture/roadmap
docs (Hub reframed as one optional source), expanded the metadata model to be
**source-agnostic** (`source_owner`, `source_url`, `sync_mode`, `sync_status`,
`last_synced_at`, `lifecycle_state`, …), and grew the eval set from **19 → 35 cases**
(29 positive / 6 leakage) adding native Conqr Knowledge, external-source, and
mixed-source cases plus leakage tests across tenant/visibility/sensitivity/
lifecycle_state/source_owner. No connectors and no standalone product were built —
architecture + metadata + evaluation-readiness only. Validated via
`seed_conqrai_eval.py --dry-run` (35 cases, enums valid).
