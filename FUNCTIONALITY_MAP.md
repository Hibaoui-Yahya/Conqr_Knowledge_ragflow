# FUNCTIONALITY_MAP.md

**Subject:** Complete functionality map of RAGFlow `0.26.0`
**Repo:** `./ragflow` (HEAD `f671e7c`)
**Convention:** `path:line` evidence; paths relative to `ragflow/`.

---

## 1. Implemented features (by domain)

### Knowledge base / datasets
- Create/manage **Knowledge Bases** (datasets) with per‑KB embedding model, parser, parser config, similarity threshold, vector‑similarity weight, pagerank (`db_models.py:867‑902`; `knowledgebase_service`; `restful_apis/dataset_api.py`).
- **Document upload** (drag‑drop), file system with folders (`File`/`File2Document`, `db_models.py:935‑956`; `files` page; `file_service`).
- **Document parsing** with 15+ format parsers and selectable chunking method (`deepdoc/parser/`, `rag/app/`).
- **Chunk management:** view/edit/enable/disable chunks, keyword & manual chunk add, chunk listing (`chunk` page; `restful_apis/chunk_api.py`; SDK `modules/chunk.py`).
- **Per‑document metadata** (`doc_metadata_service`; `restful_apis/document_api.py`).
- **Advanced indexing:** GraphRAG, RAPTOR, Mindmap toggles per KB (`db_models.py:889‑894`; `rag/graphrag/`).
- **Re‑parse / re‑run** ingestion, progress tracking (`Document.run/progress`, `db_models.py:920‑928`).
- **Retrieval testing** UI ("retrieval‑documents", `web/src/pages/next-search/retrieval-documents`).

### Chat / assistants (Dialog)
- Create **chat assistants** bound to KBs, with system prompt, prologue, empty‑response text, temperature/top_p, top_n/top_k, rerank model, metadata filter, citation toggle (`Dialog`, `db_models.py:977‑1010`; `dialog_service`; `restful_apis/chat_api.py`).
- **Conversations** with message history + stored references for citations (`Conversation`, `db_models.py:1013‑1022`).
- **Thumbs up/down feedback** → optional retrieval‑weight tuning (`chunk_feedback_service`).
- **TTS** playback and **voice input** (browser recorder) in chat (`tts_model.py`; `react-audio-voice-recorder`).

### Agents (Canvas workflows)
- Visual **agent workflow builder** (xyflow canvas) with components (Begin, LLM, Agent‑with‑tools, Categorize, Switch, Iteration/Loop, Message, Invoke, variable/string/list/data ops) (`agent/component/`; `web/src/pages/agent`).
- **Tools:** Retrieval, web search (DuckDuckGo/Google/Tavily/SearXNG), academic (ArXiv/PubMed/GoogleScholar/Wikipedia), code exec, SQL exec, email, GitHub, finance, weather, translate (`agent/tools/`).
- **Templates** library of pre‑built agents (`agent/templates/`; `agents` page).
- **Agent versioning** (`UserCanvasVersion`, `db_models.py:1090`; `user_canvas_version`).
- **Skills** & **Memories** UI (newer) (`web/src/pages/skills`, `/memories`, `/memory`; `Memory` model; `memory_service`).

### Search (standalone)
- **Search app** (Perplexity‑style) with mindmap, retrieval documents, share (`web/src/pages/next-search`; `Search` model `db_models.py:1117`; `search_service`; `restful_apis/search_api.py`).

### Model / provider management
- Configure **LLM providers & keys** per tenant; default models for chat/embedding/rerank/ASR/img2txt/TTS/OCR (`Tenant`, `db_models.py:750‑772`; `TenantLLM`; `tenant_llm_service`; `restful_apis/provider_api.py`, `models_api.py`).
- New **TenantModel\*** provider/instance/group governance layer (`db_models.py:1370‑1415`; `tenant_model_*_service`).
- 30+ chat providers, 14+ ASR providers (`sequence2txt_model.py:53‑393`), embeddings, rerank, OCR, CV, TTS factories (`rag/llm/`).

### Integrations
- **MCP server** exposing retrieval to external agents + **MCP client** to consume external MCP servers (`mcp/server/server.py`, `mcp/client/`; `MCPServer` model; `mcp_server_service`).
- **OpenAI‑compatible API** (`restful_apis/openai_api.py`).
- **Dify retrieval API** (`restful_apis/dify_retrieval_api.py`).
- **Data‑source connectors** + scheduled sync (`Connector`/`Connector2Kb`, `db_models.py:1188‑1216`; `connector_service`; `SyncLogs`; `restful_apis/connector_api.py`; `user-setting/data-source` UI).
- **Chat channels** (external messaging) (`ChatChannel`, `db_models.py:1218`; `chat_channel_service`; `restful_apis/chat_channel_api.py`).
- **Langfuse** LLM tracing (`TenantLangfuse`; `langfuse_service`; `restful_apis/langfuse_api.py`).
- **Plugins** (`agent/plugin/`; `restful_apis/plugin_api.py`).
- **Bots / embeds** (`restful_apis/bot_api.py`; embed‑app modal in search/chat).

### Evaluation
- **RAG evaluation** framework: datasets, cases, runs, results (`db_models.py:1276‑1338`; `evaluation_service`).

### Administration
- **Admin server** (`admin/`) — CLI + HTTP, own auth (`admin/auth.py`), roles (`admin/roles.py`), user mgmt (`admin/user.py`), services (`admin/services.py`), routes (`admin/routes.py`), `ragflow_cli.py`.
- **System settings** (`SystemSettings`, `db_models.py:1362`; `system_settings_service`; `system_api.py`).
- **Sandbox** management for code execution (Admin > Sandbox Settings; `docker/.env:246‑282`).
- **Stats** endpoint (`restful_apis/stats_api.py`).

---

## 2. UI pages / modules (`web/src/pages/`)

| Page | Purpose |
|------|---------|
| `login-next` | Login / register / SSO |
| `home` | Landing/dashboard |
| `datasets`, `dataset` | KB list + KB detail (documents, config, retrieval test) |
| `files` | Personal file system (folders, uploads) |
| `chunk` | Chunk inspection/editing for a document |
| `document-viewer`, `dataflow-result` | Document/PDF viewer + ingestion pipeline results |
| `next-chats` | Chat assistants + conversation UI |
| `agent`, `agents` | Agent canvas editor + agent list/templates |
| `next-search`, `next-searches` | Standalone search app(s) |
| `skills`, `memories`, `memory` | Agent skills + memory management (newer) |
| `user-setting` | Profile, models/providers, data sources, team, API keys |
| `admin` | Admin console (in web) |

> Two UI generations coexist: legacy pages and `next-*` rewrites.

---

## 3. API endpoints (surfaces)

- **RESTful `/api/v1`** (`api/apps/restful_apis/`, 24 modules): `agent`, `bot`, `chat`, `chat_channel`, `chunk`, `connector`, `dataset`, `dify_retrieval`, `document`, `file`, `file2document`, `langfuse`, `mcp`, `memory`, `models`, `openai`, `plugin`, `provider`, `search`, `stats`, `system`, `task`, `tenant`, `user`.
- **SDK/HTTP `/v1`** (`api/apps/sdk/`): consumed by `sdk/python/ragflow_sdk` — datasets, documents, chunks, retrieval (`POST /retrieval`, `ragflow.py:223`), chat sessions (`session.ask`), agents, memory.
- **Legacy `/v1/<page>`** (`api/apps/*_app.py`): `llm_app.py` + backward‑compat shims (`api/apps/backward_compat.py`).
- **OpenAI‑compatible** & **Dify** retrieval surfaces (above).
- **MCP** transports: Streamable HTTP (`/mcp`) and legacy SSE (`/sse`, `/messages/`) on port 9382 (`docker/docker-compose.yml:23‑25`).

> Full per‑route enumeration is generated at runtime via OpenAPI (`QuartSchema`, `api/apps/__init__.py:65`).

---

## 4. Backend services (`api/db/services/`)

`knowledgebase_service`, `document_service`, `doc_metadata_service`, `file_service`, `file2document_service`, `dialog_service`, `conversation_service`, `chat_channel_service`, `canvas_service`, `user_canvas_version`, `search_service`, `task_service`, `llm_service`, `tenant_llm_service`, `tenant_model_provider/instance/model/group/group_mapping_service`, `mcp_server_service`, `connector_service`, `memory_service`, `evaluation_service`, `chunk_feedback_service`, `pipeline_operation_log_service`, `api_service`, `langfuse_service`, `system_settings_service`, `user_service`, `common_service`. (RESTful equivalents in `api/apps/services/`.)

---

## 5. Database models / tables (`api/db/db_models.py`)

~45 tables. Grouped list with line refs in `SYSTEM_ARCHITECTURE_REVIEW.md` §4.1. Highlights:
`user`, `tenant`, `user_tenant`, `invitation_code`, `llm_factories`, `llm`, `tenant_llm`, `tenant_langfuse`, `knowledgebase`, `document`, `file`, `file2document`, `task`, `dialog`, `conversation`, `api_token`, `api_4_conversation`, `user_canvas`, `canvas_template`, `user_canvas_version`, `mcp_server`, `search`, `pipeline_operation_log`, `connector`, `connector_2_kb`, `chat_channel`, `sync_logs`, `evaluation_dataset/case/run/result`, `memory`, `system_settings`, `tenant_model_provider/instance/model/group/group_mapping`.

---

## 6. Major workflows

1. **Ingest:** upload → parse → chunk → embed → index → (GraphRAG/RAPTOR/Mindmap) — async via Redis streams (`rag/svr/task_executor.py`).
2. **Ask (chat):** query → hybrid retrieve (`Dealer`) → rerank → grounded prompt → LLM → citations → persist conversation.
3. **Agent run:** canvas DAG executes components/tools in topological order (`agent/canvas.py`).
4. **Retrieval API:** external agent calls `/retrieval` (or MCP/Dify/OpenAI) → ranked chunks with scores + positions.
5. **Evaluate:** define dataset/cases → run → results (`evaluation_service`).
6. **Connector sync:** external source → fetch → ingest → `SyncLogs`.
7. **Feedback tuning:** thumbs‑up/down → `pagerank_fea` adjust (opt‑in).

---

## 7. Integrations (external)

Object stores (MinIO/S3/OSS/Azure), doc engines (ES/Infinity/OpenSearch/OceanBase/SeekDB), 30+ LLM providers, TEI embeddings, Langfuse, MCP, Dify, OpenAI‑compatible clients, web/academic search APIs, email/GitHub/finance/weather tool APIs, OAuth/OIDC SSO, sandbox runtimes.

---

## 8. Admin / configuration features

Admin server (RBAC, user/tenant mgmt, CLI), system settings, per‑tenant model/provider governance, sandbox config, registration toggle, password‑login toggle, crypto‑at‑rest toggle, log‑level overrides, doc‑engine selection.

---

## 9. Current user journey

Register/login → create KB → upload docs → choose parser/chunking → wait for parsing → test retrieval → create chat assistant on KB(s) → chat with citations → (optionally) build agent workflow → (optionally) expose via API key/MCP/embed.

## 10. Current developer journey

`uv sync --python 3.13 --all-extras` → `download_deps.py` → `docker compose -f docker/docker-compose-base.yml up -d` → `launch_backend_service.sh` → `cd web && npm install && npm run dev`. Tests: `uv run pytest` / `npm run test`. (Local non‑Docker setup currently blocked on Windows — see Diagnostic.)

---

## 11. Missing or incomplete features (for the IndusIQ vision)

- **No knowledge approval lifecycle** (draft → expert review → approve → publish). Only `valid/wasted` status + opt‑in retrieval feedback.
- **No expert‑insight content type** or structured expert submission/curation UI.
- **No document/chunk version history** (only agent canvases are versioned).
- **No agent‑proposed knowledge‑update workflow** with human validation (agents can *retrieve*, not *propose* curated knowledge).
- **No per‑site/line/machine/product/department taxonomy** — only free‑form per‑document metadata + `me|team` KB sharing.
- **No granular RBAC** (project/role/resource‑level) beyond tenant roles.
- **No confidence/groundedness score** surfaced to users; no hallucination guardrail beyond `empty_response`.
- **No Arabic/Darija tokenization**; multilingual relies on the embedding model only.
- **No native video ingestion** (audio yes via ASR; video needs pre‑processing).
- **Observability/audit** limited to Langfuse + pipeline log; no full audit trail of who‑changed‑what across entities.
- **Two parallel API and UI generations** — some features exist only in one.
