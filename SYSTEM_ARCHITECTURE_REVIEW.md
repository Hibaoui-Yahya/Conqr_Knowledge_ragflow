# SYSTEM_ARCHITECTURE_REVIEW.md

**Subject:** RAGFlow (infiniflow/ragflow) — architecture review for the IndusIQ industrial knowledge‑base initiative
**Version analysed:** `0.26.0` (`pyproject.toml:3`), git HEAD `f671e7c` (2026‑06‑13)
**Repo location analysed:** `./ragflow` (shallow clone, 3,628 files)
**Author:** Architecture diagnostic, read‑only. No code in `ragflow/` was modified.

> Evidence convention: `path:line`. Paths are relative to the cloned repo root `ragflow/`.

---

## 1. High‑level architecture

RAGFlow is an open‑source, deep‑document‑understanding RAG engine. It is a **full‑stack, multi‑process, multi‑datastore** application designed to be deployed via Docker Compose. The authoritative architectural description lives in `CLAUDE.md` and is confirmed by code inspection.

```
                         ┌─────────────────────────────────────────────┐
   Browser  ─── HTTPS ──▶│ nginx (web/ static + reverse proxy)          │
                         │   /v1  → legacy + SDK APIs                    │
                         │   /api/v1 → RESTful APIs                      │
                         └───────────────┬─────────────────────────────┘
                                         │
            ┌────────────────────────────┼──────────────────────────────┐
            ▼                            ▼                               ▼
   ┌─────────────────┐        ┌────────────────────┐          ┌──────────────────┐
   │ API Server      │        │ Admin Server       │          │ MCP Server        │
   │ Quart async     │        │ (admin/ :9381)     │          │ (mcp/server :9382)│
   │ api/ragflow_... │        │ separate RBAC      │          │ exposes retrieval │
   └───────┬─────────┘        └────────────────────┘          └──────────────────┘
           │ enqueue tasks (Redis streams te.1/te.0.common)
           ▼
   ┌─────────────────────────────────────────────────────────┐
   │ Task Executors (rag/svr/task_executor.py) — N workers    │
   │ parse → chunk → embed → index → graphrag/raptor/mindmap  │
   └───────┬───────────────┬───────────────┬──────────────────┘
           ▼               ▼               ▼
   ┌────────────┐  ┌──────────────┐  ┌──────────────────────────────┐
   │ MySQL/PG   │  │ MinIO/OSS/S3 │  │ Doc engine (vector + FTS):    │
   │ (Peewee)   │  │ object store │  │ ES / Infinity / OpenSearch /  │
   │ metadata   │  │ raw files    │  │ OceanBase / SeekDB            │
   └────────────┘  └──────────────┘  └──────────────────────────────┘
           ▲
           └── Redis (cache, sessions, task queue), optional NATS
```

**Process types** (`CLAUDE.md`; `docker/launch_backend_service.sh`):
- **API Server** — `api/ragflow_server.py`, a **Quart** async HTTP server (Quart = async Flask). App factory: `api/apps/__init__.py:61`.
- **Task Executors** — `rag/svr/task_executor.py`, background workers driven by Redis streams (`te.1.common`, `te.0.common`), scaled by the `WS` env var.
- **Admin Server** — `admin/admin_server.py` (own auth/roles: `admin/auth.py`, `admin/roles.py`), enabled by `--enable-adminserver` (`docker/docker-compose.yml:29`).
- **MCP Server** — `mcp/server/server.py`, optional, exposes RAGFlow knowledge to external AI agents (`docker/docker-compose.yml:12‑20`).
- **Go components** — `go.mod`, `internal/`, `cmd/`, ports `GO_HTTP_PORT=9384` / `GO_ADMIN_PORT=9383` (`docker/.env:158‑159`). `API_PROXY_SCHEME=python` by default (`docker/.env:162`), i.e. the Go proxy is an optional "hybrid" deployment mode, not the default path.

**Key consequence (from `CLAUDE.md:24`):** task executors and the API server import *different code surfaces*. A change must be checked against the process it runs in.

---

## 2. Backend architecture

### 2.1 Framework & app factory
- **Quart** (async) app created in `api/apps/__init__.py:61`, CORS opened to `*` at line 62, OpenAPI via `QuartSchema` (line 65).
- Response/body timeouts raised to 600 s for slow LLMs (`api/apps/__init__.py:73‑74`).
- Sessions stored in **Redis** (`SESSION_TYPE=redis`, line 79). `MAX_CONTENT_LENGTH` default **1 GiB** (line 81‑83).
- Global error handler registered for all exceptions (`api/apps/__init__.py:69`) and 401/404/model exceptions (lines 386‑420).

### 2.2 Three coexisting API patterns (`api/apps/__init__.py:342‑378`)
1. **RESTful APIs** — `api/apps/restful_apis/*.py`, mounted under `/api/v1` (line 365). Newer pattern, Pydantic validation, service layer in `api/apps/services/`. 24 route modules: agent, bot, chat, chat_channel, chunk, connector, dataset, dify_retrieval, document, file, file2document, langfuse, mcp, memory, models, openai, plugin, provider, search, stats, system, task, tenant, user.
2. **Legacy APIs** — `api/apps/*_app.py` (now mostly consolidated; `llm_app.py` remains), mounted under `/v1/<page_name>`.
3. **SDK APIs** — `api/apps/sdk/*.py`, mounted under `/v1/`.
- Blueprints are **auto‑discovered** by globbing `*_app.py`, `*sdk/*.py`, `*restful_apis/*.py` (`search_pages_path`, line 342) and registered dynamically (`register_page`, line 351). Backward‑compat routes added explicitly (`api/apps/backward_compat.py`, registered at line 383).

### 2.3 Service layer (`api/db/services/`)
Business logic wraps Peewee models. Notable services (one line each):
- `knowledgebase_service` — datasets/KBs; `document_service` — documents & ingestion triggers; `file_service` / `file2document_service` — file system & file↔doc linkage.
- `dialog_service` — chat assistant config + retrieval‑augmented answering; `conversation_service` — chat sessions; `chat_channel_service` — external chat channels.
- `search_service` — saved searches; `task_service` — ingestion task queue records.
- `llm_service` (exposes `LLMBundle`), `tenant_llm_service`, and the **TenantModel\*** family (`tenant_model_provider/instance/group/group_mapping/service`) — model provider/instance governance.
- `canvas_service` + `user_canvas_version` — agent workflows + **version history**.
- `mcp_server_service` — registered MCP servers; `connector_service` — external data‑source connectors; `memory_service` — agent/conversation memory.
- `evaluation_service` — RAG evaluation runs; `chunk_feedback_service` — thumbs‑up/down retrieval weighting; `doc_metadata_service` — per‑document metadata; `pipeline_operation_log_service` — ingestion pipeline audit log.
- `api_service`, `langfuse_service`, `system_settings_service`, `common_service`, `user_service`.
- RESTful service layer mirrors this in `api/apps/services/`.

### 2.4 ORM & connections (`api/db/db_models.py`)
- **Peewee** (not SQLAlchemy). Pooled, retrying connections for **MySQL / PostgreSQL / OceanBase** (`RetryingPooledMySQLDatabase:260`, `RetryingPooledPostgresqlDatabase:333`, `RetryingPooledOceanBaseDatabase:404`). Engine selected by config (`PooledDatabase:484`, `DatabaseMigrator:490`).
- Custom field types: `JSONField:76`, `ListField:95`, `SerializedField:99`.
- Connection cleanup on every request teardown (`api/apps/__init__.py:423‑427`).

### 2.5 Core processing (`rag/`)
- **Ingestion DAG**: `rag/flow/pipeline.py` (`Pipeline` extends `agent.canvas.Graph`). Stages File → Parser → Chunker → Tokenizer → Extractor, data passed via Pydantic `*FromUpstream` schemas (`CLAUDE.md:38`).
- **Search**: `rag/nlp/search.py` `Dealer` class — vector + BM25 + rerank; `insert_citations` at `search.py:242` attaches `[ID:n]` references; `KGSearch` extends for graph retrieval.
- **LLM factory**: `rag/llm/` — `chat_model.py`, `embedding_model.py`, `rerank_model.py`, `cv_model.py` (image→text), `sequence2txt_model.py` (ASR), `tts_model.py`, `ocr_model.py`. Unified through `LLMBundle`.
- **GraphRAG**: `rag/graphrag/` — subgraph extraction, Leiden community detection (depends on `graspologic`), entity resolution, community summaries indexed as chunks.

---

## 3. Frontend architecture (`web/`)

- **React 18 + TypeScript, built with Vite 7** (`web/package.json:7‑16,192`). Note: `web/CLAUDE.md` and `AGENTS.md` still say "UmiJS" — **stale documentation**; the build is Vite (`vite.config.ts`).
- **UI:** shadcn/ui (Radix primitives) + Tailwind CSS; `lucide-react` icons.
- **Server state:** `@tanstack/react-query` (`package.json:69`); **local state:** Zustand (`:137`, agent canvas store).
- **Routing:** `react-router` v7 (`:118`), lazy pages.
- **i18n:** `react-i18next` + `i18next-browser-languagedetector` (`:89‑90,112`), 17 language files in `web/src/locales/` (README claims 17 languages).
- **Agent canvas:** `@xyflow/react` (`:75`); **graph viz:** `@antv/g6` (`:33`).
- **Rich content:** `lexical` editor, `react-pdf-highlighter` (`:115`), `react-markdown` + `rehype-katex`, `monaco-editor`, `react-audio-voice-recorder` (`:105`, in‑browser voice capture), `xlsx`, `pptx-preview`.
- **HTTP layering** (`web/CLAUDE.md`): hooks (`hooks/use-*-request.ts`) → services (`services/*-service.ts`) → single axios instance (`utils/next-request.ts`, handles token + 401 redirect). Two proxy prefixes: `webAPI='/v1'` (legacy) and `restAPIv1='/api/v1'`.
- **Pages** (`web/src/pages/`): admin, agent, agents, chunk, dataflow-result, dataset, datasets, document-viewer, files, home, login-next, memories, memory, next-chats, next-search, next-searches, skills, user-setting. The `next-*` prefixes indicate an in‑progress UI rewrite running alongside older pages.

---

## 4. Database architecture

Two distinct stores:

### 4.1 Relational metadata DB — MySQL (default) / PostgreSQL / OceanBase
~45 Peewee models in `api/db/db_models.py`. Core groups:
- **Identity & tenancy:** `User:707` (incl. `is_superuser:725`), `Tenant:750`, `UserTenant:775` (role join), `InvitationCode:787`.
- **Models/providers:** `LLMFactories:799`, `LLM:813`, `TenantLLM:832`, `TenantLangfuse:854`, plus `TenantModelProvider/Instance/Model/Group/GroupMapping:1370‑1415`.
- **Knowledge:** `Knowledgebase:867` (similarity_threshold, vector_similarity_weight, parser_id, parser_config, pagerank, graphrag/raptor/mindmap task ids), `Document:905`, `File:935`, `File2Document:950`, `Task:959`.
- **Chat/agents:** `Dialog:977` (chat assistant; meta_data_filter, top_n/top_k, do_refer), `Conversation:1013`, `APIToken:1025`, `API4Conversation:1037`, `UserCanvas:1058`, `CanvasTemplate:1076`, `UserCanvasVersion:1090`.
- **Integrations/ops:** `MCPServer:1103`, `Search:1117`, `PipelineOperationLog:1162`, `Connector:1188`, `Connector2Kb:1208`, `ChatChannel:1218`, `SyncLogs:1255`, `SystemSettings:1362`.
- **Evaluation:** `EvaluationDataset:1276`, `EvaluationCase:1292`, `EvaluationRun:1307`, `EvaluationResult:1324`.
- **Memory:** `Memory:1340`.

### 4.2 Document engine — vector + full‑text store
Pluggable via `DOC_ENGINE` (`docker/.env:20`): **Elasticsearch 8.11.3** (default), **Infinity**, **OpenSearch**, **OceanBase**, **SeekDB**. Connectors in `rag/utils/` (`es_conn`, `infinity_conn`, etc.). Stores chunk text, full‑text tokens, embedding vectors, and `pagerank_fea` weight. Switching engines requires `docker compose down -v && up -d` (`CLAUDE.md:135`).

### 4.3 Object storage
MinIO by default; pluggable `STORAGE_IMPL` for Aliyun OSS / S3 / Azure Data Lake (`docker/.env:231‑237`). Raw uploaded files live here; metadata + locations in MySQL.

---

## 5. Authentication and authorization

### 5.1 Authentication (`api/apps/__init__.py:96‑234`)
- Three token types: **JWT** (itsdangerous `URLSafeTimedSerializer`, `:189`), **API token** (`APIToken.token`, `:215`), **Beta token** (`APIToken.beta`, `:174`), plus a **session‑cookie fallback** (`_load_user_from_session:112`).
- `login_required` decorator (`:237`) enforces *authentication only*. `current_user` is a `LocalProxy` resolving the user per request (`:234`).
- Registration toggle `REGISTER_ENABLED` (`docker/.env:243`, default **1 = open**); `DISABLE_PASSWORD_LOGIN` for SSO (`docker/.env:306`). OAuth/OIDC supported via session login (`login_user:285`).

### 5.2 Authorization
- **Tenancy** modelled by `UserTenant` (`db_models.py:775`) with `role` ∈ `UserTenantRole` = **OWNER / ADMIN / NORMAL / INVITE** (`api/db/__init__.py:23‑27`).
- Resource access is **tenant‑scoped at the service layer** (queries filter by `tenant_id`), and KB sharing is **coarse**: `Knowledgebase.permission` ∈ `me|team` (`db_models.py:876`).
- **No granular, per‑resource RBAC** is enforced at the route/decorator level — `login_required` carries no role/permission argument for KBs, documents, or chats. The Admin server has a separate role system (`admin/roles.py`) for platform administration only.

### 5.3 Notable auth observations
- JWT uses `URLSafeTimedSerializer.loads(...)` **without `max_age`** (`:190`) → signed access tokens **do not expire** by time; revocation relies on rewriting `access_token` to `INVALID_<hex>` on logout (`:138`).
- CORS `allow_origin="*"` (`:62`) combined with cookie sessions is permissive.
- All datastore default passwords are the shared literal `infini_rag_flow` (`docker/.env:42,82,103,111,138,146`); the file warns to change them (`docker/.env:1‑6`) but ships them hard‑coded.

---

## 6. File storage and document ingestion

1. **Upload** → file persisted to object store; `File` + `Document` + `File2Document` rows created (`db_models.py:905,935,950`). Default size limit 1 GiB (`docker/.env:209`).
2. **Trigger** → setting `Document.run=1` (`db_models.py:928`) enqueues `Task` rows; the API publishes to Redis streams.
3. **Task executor** (`rag/svr/task_executor.py`) consumes the stream, runs the ingestion DAG (`rag/flow/pipeline.py`): **File → Parser (`deepdoc/parser/`) → Chunker (`rag/app/`) → Tokenizer (full‑text tokens + embeddings) → Extractor (optional LLM)**, then bulk‑indexes chunks into the doc engine. `DOC_BULK_SIZE=4`, `EMBEDDING_BATCH_SIZE=16` (`docker/.env:216,220`).
4. **Progress** tracked on `Document.progress/progress_msg` and `Task.progress` (`db_models.py:920‑921,970‑971`); pipeline events logged via `PipelineOperationLog` (`db_models.py:1162`).

**Parsers** (`deepdoc/parser/`): pdf (vision OCR + layout + table), docx, excel, ppt, markdown, html, epub, json, txt, plus pluggable PaddleOCR / **MinerU** / **DocLing** / `tcadp` / `opendataloader` / `figure_parser`. PDF deep‑parsing is the project's signature capability.
**Chunkers** (`rag/app/`): naive, paper, book, qa, table, manual, laws, presentation, one, resume, email, **picture** (image), **audio** (ASR transcript), tag.

---

## 7. RAG / retrieval / embedding pipeline

- **Embeddings** (`rag/llm/embedding_model.py`): factory over 30+ providers; default deployment can run a local **TEI** service with `Qwen/Qwen3-Embedding-0.6B` or `BAAI/bge-m3` (`docker/.env:181‑189`).
- **Retrieval** (`rag/nlp/search.py`, `Dealer`): hybrid **vector + BM25**, weighted by `vector_similarity_weight` (default 0.3, `db_models.py:882`) with a `similarity_threshold` gate (default 0.2, `db_models.py:881`).
- **Rerank** (`rag/llm/rerank_model.py`): optional cross‑encoder rerank model (`rerank_id` per tenant/dialog).
- **Citations**: `Dealer.insert_citations` (`search.py:242‑329`) inserts `[ID:n]` markers by token‑similarity matching answer sentences to chunks; `do_refer` flag on `Dialog` (`db_models.py:1002`) toggles reference insertion; `positions` (page/bbox) carried on chunks (`search.py:735,916,971`) enabling source highlighting in the PDF viewer.
- **Metadata filtering** at query time via `Dialog.meta_data_filter` (`db_models.py:993`).
- **Advanced indexing** per KB: **GraphRAG**, **RAPTOR** (hierarchical clustering), **Mindmap** (`db_models.py:889‑894`).
- **Tokenizer** (`rag/nlp/rag_tokenizer.py`): subclasses `infinity.rag_tokenizer.RagTokenizer`; CJK + Latin oriented (`is_chinese`, `tradi2simp`). No Arabic/RTL morphological tokenization (see Industrial Fit doc).

---

## 8. Agent / chat workflow

- **Chat (Dialog) path:** `Dialog` config (`db_models.py:977`) → `dialog_service` retrieves from `kb_ids`, builds a grounded prompt (`prompt_config` with `empty_response`, `db_models.py:991`), calls the chat model, inserts citations, persists to `Conversation`.
- **Agent (Canvas) path:** `agent/canvas.py` `Canvas` (extends `Graph`) executes a DAG of components in topological order. Components in `agent/component/` (Begin, LLM, `agent_with_tools`, Categorize, Switch, Iteration/Loop, Message, Invoke, variable aggregator/assigner, string/list/data ops). Tools in `agent/tools/` (Retrieval, DuckDuckGo/Google/Tavily/SearXNG, ArXiv/PubMed/GoogleScholar/Wikipedia, code_exec, exesql, email, github, finance/weather, deepl). Pre‑built templates in `agent/templates/`. Plugins via `pluginlib` (`agent/plugin/`).
- **Versioning:** agent canvases are versioned (`UserCanvasVersion`, `db_models.py:1090`; `user_canvas_version` service).
- **Memory:** `Memory` model (`db_models.py:1340`) + `memory_service` + SDK `modules/memory.py`.

---

## 9. API structure

- **RESTful** `/api/v1/*` (24 modules, §2.2) with Pydantic validation — preferred surface for integration.
- **SDK/HTTP** `/v1/*` — used by the Python SDK (`sdk/python/ragflow_sdk/`), which exposes `retrieve()` → `POST /retrieval` (`sdk/.../ragflow.py:187,223`), datasets, documents (`list_chunks`), chunks, chat, `session.ask` (`modules/session.py:40`), agents, memory.
- **OpenAI‑compatible** endpoint `restful_apis/openai_api.py` and **Dify retrieval** `restful_apis/dify_retrieval_api.py` for third‑party agent frameworks.
- **MCP** server (`mcp/server/server.py`) + client (`mcp/client/`), and `restful_apis/mcp_api.py` to register external MCP servers.
- **OpenAPI** spec auto‑generated by `QuartSchema`.

---

## 10. Background jobs / async processing

- **Redis Streams** as the task queue; priority streams `te.1.common` (high) and `te.0.common` (normal), consumer groups for load distribution (`CLAUDE.md:22`). Workers: `rag/svr/task_executor.py`, count via `WS`.
- Long‑running indexing jobs: GraphRAG, RAPTOR, Mindmap (tracked by dedicated task‑id columns on `Knowledgebase`).
- Connector sync jobs log to `SyncLogs` (`db_models.py:1255`).
- Optional **NATS** service configured (`docker/.env:148‑149`).
- `ThreadPoolExecutor` workers tunable via `THREAD_POOL_MAX_WORKERS=128` (`docker/.env:303`).

---

## 11. Observability and logs

- **LLM tracing:** **Langfuse** integration — `TenantLangfuse` model (`db_models.py:854`), `langfuse_service`, `restful_apis/langfuse_api.py`.
- **Pipeline audit:** `PipelineOperationLog` (`db_models.py:1162`) records ingestion operations; `pipeline_operation_log_service`.
- **App logs:** file logs mounted at `docker/ragflow-logs` (`docker-compose.yml:41`); `LOG_LEVELS` per‑logger override (`docker/.env:222‑229`).
- **Metrics:** docker‑compose includes Prometheus hints (`extra_hosts host.docker.internal`, `docker-compose.yml:53`) but **no bundled Prometheus/Grafana stack** and no first‑class application metrics endpoint observed.
- **No centralized structured logging / no distributed tracing / no alerting** shipped by default.

---

## 12. Deployment architecture

- **Primary:** Docker Compose. `docker/docker-compose-base.yml` brings up MySQL, the selected doc engine, Redis, MinIO; `docker/docker-compose.yml` adds `ragflow-cpu`/`ragflow-gpu` (`COMPOSE_PROFILES=${DOC_ENGINE},${DEVICE}`, `docker/.env:28`). Optional profiles: `tei-cpu/gpu` (embeddings), `sandbox` (code exec), `kibana`.
- **Ports:** web 80/443, API 9380, admin 9381, MCP 9382, Go 9383/9384 (`docker/.env:151‑159`).
- **Images:** `infiniflow/ragflow:v0.26.0`; since v0.22 the image excludes embedding models (`docker/.env:164`).
- **Kubernetes:** `helm/` chart present.
- **Dockerfiles:** `Dockerfile`, `Dockerfile.deps`, `Dockerfile_tei`, `Dockerfile.scratch.oc9`.
- **Local (non‑Docker) dev:** `uv sync --python 3.13 --all-extras` + `download_deps.py` + `launch_backend_service.sh` (`CLAUDE.md:70‑90`). **Requires Python 3.13** (`pyproject.toml:7`), Linux‑oriented; see Diagnostic report for Windows blockers.

---

## 13. Security assumptions (as shipped)

The default configuration assumes a **trusted, single‑org, internal network**:
- Shared default passwords for every datastore (`docker/.env`), open CORS (`*`), open self‑registration (`REGISTER_ENABLED=1`).
- Non‑expiring signed access tokens (§5.3).
- Coarse KB permissions (`me|team`) and no per‑endpoint RBAC.
- Code‑execution tool runs in an optional sandbox (`SANDBOX_ENABLED`, `docker/.env:251`) — **off by default**, and `exesql`/`code_exec` agent tools can run arbitrary SQL/code if enabled.
- Secrets (model API keys) stored per tenant in `TenantLLM`; optional column crypto via `RAGFLOW_CRYPTO_*` (`docker/.env:296‑299`), **disabled by default**.

These are reasonable for a self‑hosted demo but **must be hardened** for multi‑client industrial deployment (see Issue Register & Roadmap Phase 6).

---

## 14. Current limitations (architecture‑level)

1. **Authorization is coarse** — tenant + `me|team` only; no project/site/role‑scoped access control, no row‑level security on chunks.
2. **No knowledge‑lifecycle/approval state machine** — `Document.status` is valid/wasted; there is no draft → review → approve → publish workflow nor expert sign‑off on content (only a retrieval‑weight feedback toggle).
3. **No content/document versioning** — only agent *canvases* are versioned (`UserCanvasVersion`); documents and chunks are not.
4. **Hard dependency on a gitee.com git fork** (`graspologic`, `pyproject.toml:55`) blocks reproducible installs outside China (confirmed failure, see Diagnostic).
5. **Linguistic coverage** centred on Chinese/English; no Arabic/Darija tokenization (lexical retrieval for Arabic is weak).
6. **Observability is minimal** beyond Langfuse LLM tracing; no metrics/alerting/tracing stack.
7. **Single‑org tenancy model** — "multi‑tenant" = multiple users under one tenant; not hardened multi‑client isolation.
8. **Two parallel API generations and two parallel UI generations** (`*_app` vs `restful_apis`; `*` vs `next-*` pages) increase surface area and maintenance cost.
9. **Heavy resource footprint** — 16 GB+ RAM, 50 GB+ disk recommended (`CLAUDE.md:143`); default embedding model needs ~25 GB RAM/VRAM (`docker/.env:186`).

> Cross‑reference: detailed, severity‑ranked findings in `ISSUE_REGISTER.md`; suitability scoring in `INDUSTRIAL_USE_CASE_FIT.md`.
