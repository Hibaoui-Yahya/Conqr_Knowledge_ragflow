# ConqrAI Knowledge OS — Railway Production Deployment

**Scope:** production-readiness deployment of the ConqrAI Knowledge OS (RAGFlow
v0.26.0 ConqrAI fork, headless) behind the Conqr Knowledge Gateway on Railway
Pro, serving Conqr Time, Hub, CRM, Top Talent.

**This is a production-readiness deployment scaffold + validation suite — NOT a
go-live certification.** Live API/MCP/agent/leakage/persistence/backup tests have
not been executed (no live stack exists yet). The go-live rule in
`PRODUCTION_READINESS_CHECKLIST.md` is binding.

Artifacts produced by this work:
- `conqr_knowledge/gateway/main.py` — production ASGI app (fail-fast secret loading)
- `conqr_knowledge/Dockerfile`, `conqr_knowledge/railway.json` — Gateway build/deploy
- `conqr_knowledge/gateway/audit.py` + audit wiring in `app.py` — governance audit trail
- `conqr_knowledge/mcp/` — Gateway MCP tool/server (the agent path; RAGFlow MCP stays private)
- `deploy/railway/` — split-topology production scaffold (one dir per service)
- `deploy/railway/validation/` — runnable live validation suite (D/E/F/G/H)
- `PRODUCTION_READINESS_CHECKLIST.md`, `API_MCP_AGENT_VALIDATION.md`, `BACKUP_RESTORE_RUNBOOK.md`

---

## PHASE A — Final production architecture

### Public / private split

| Service | Visibility | Why |
|---|---|---|
| **knowledge-gateway** | 🌐 **PUBLIC** (only one) | The governed entry point. Injects tenant/workspace/product_scope/source_owner/visibility/sensitivity/lifecycle/role filters; holds RAGFlow creds; audits everything. |
| ragflow-api | 🔒 private | Engine API + admin. Reached only by the Gateway over private DNS. |
| ragflow-worker | 🔒 private | Task executors (parse/index). No inbound network. |
| elasticsearch | 🔒 private | Vector + keyword index. |
| mysql | 🔒 private | Tenant/KB/user/document metadata (authoritative). |
| redis | 🔒 private | Task queue + cache. |
| **Backblaze B2** | ☁️ **external** (S3-compatible) | Raw document objects — production source of truth for native uploads. **No Railway `minio` service.** Reached by ragflow-api/worker over the public B2 S3 endpoint with a bucket-restricted app key. |
| ~~ragflow-mcp~~, ~~ragflow UI~~ | ❌ **not exposed** | Agents use the **Gateway MCP**, never RAGFlow's. RAGFlow UI/API/MCP never get a public domain. |

### Per-stateful-component decision

| Component | Decision | Rationale |
|---|---|---|
| **MySQL** (metadata) | **Railway volume service** (or Railway-managed MySQL) | Authoritative for tenants/KBs/API keys → must be backed up. Managed MySQL gives better lifecycle; volume service matches the proven topology. **Back up (mysqldump cron + volume snapshot).** |
| **Redis** (queue/cache) | **Railway volume service** (`noeviction`, AOF) | Transient — losing it loses only in-flight parse jobs. Volume + AOF avoids dropping a queue on restart. |
| **Elasticsearch** (index) | **Railway volume service** for 1 tenant / small multi-tenant; **external managed ES/OpenSearch** when load exceeds a single 32 GB node or needs HA | Fully *derived* (re-indexable) so lowest data-loss risk, but rebuilds are slow → snapshot the volume. Single-node, no replicas (Railway volume constraint) → no HA on Railway. |
| **Object storage** (raw files) | **DECIDED: Backblaze B2** (external, S3-compatible, `STORAGE_IMPL=AWS_S3`). MinIO is local/demo only. | Railway volumes are single-instance with no object-durability guarantee, so in standalone/native mode (MinIO = only copy) they're unsafe for customer files. B2 is durable, cheap ($6/TB/mo), and S3-API compatible with RAGFlow's boto3 client. **No customer/native file is stored on a Railway MinIO volume.** |
| **Embeddings + LLM** | **External API** (Mistral/OpenAI/Voyage/Cohere) | No GPU on Railway; v0.26.0 ships no embedded models. Cost lives outside Railway. |

### Strong recommendations for production (beyond staging)
1. **Object storage = Backblaze B2 (done).** External S3-compatible store; `minio` service dropped. Set `STORAGE_IMPL=AWS_S3` + the `S3_*` vars (rendered into `service_conf.yaml`'s `s3:` block). Use a bucket-restricted B2 Application Key. See "Backblaze B2 object storage" below.
2. **Elasticsearch → managed** (Elastic Cloud / Bonsai / managed OpenSearch) once multi-tenant load exceeds one node or HA is required. Railway ES is single-node by constraint.
3. **MySQL → Railway-managed** for snapshot+PITR; keep a `mysqldump` cron regardless.

### Architecture diagram (text)

```
                              INTERNET (HTTPS)
                                    │  public domain (ONLY here)
                                    ▼
              ┌───────────────────────────────────────────────┐
   Conqr Time │  knowledge-gateway  (PUBLIC, stateless, ×2)    │
   Conqr Hub  │  REST: /healthz /v1/retrieve /v1/ingest        │
   Conqr CRM  │  MCP : knowledge_retrieve (agents)             │
   Top Talent │  enforces tenant/workspace/product_scope/      │
   + agents ─▶│  source_owner/visibility/sensitivity/lifecycle │
              │  + audit log (principal, filters, sources)     │
              └───────────────┬───────────────────────────────┘
                              │  *.railway.internal (private, Wireguard, IPv6)
        ┌─────────────────────┴──────────────────────────────────────────┐
        │                       PRIVATE NETWORK                            │
        │  ┌──────────────┐ 9380   ┌──────────────────┐                   │
        │  │ ragflow-api  │◀──────▶│ ragflow-worker ×N│   (no volumes)    │
        │  │ web+admin    │        │ task executors   │                   │
        │  └──┬───┬───┬───┘        └──┬───┬───┬────────┘                  │
        │     │   │   │               │      │                              │
        │  ┌──▼┐┌─▼─┐┌▼────┐          │      │                              │
        │  │my ││red││ ES   │         │      │                              │
        │  │sql││is ││ vol  │         │      │                              │
        │  │vol││vol││      │         │      │                              │
        │  └───┘└───┘└──────┘         │      │                              │
        │  meta  queue  index         │      │                              │
        └─────────────────────────────┼──────┼──────────────────────────────┘
                                       │      │  (egress to external)
                          ┌────────────▼┐   ┌─▼────────────────┐
                          │ Backblaze B2 │   │ EXTERNAL          │
                          │ (S3-compat)  │   │ embedding/LLM API │
                          │ raw objects  │   │ (Mistral)         │
                          │ SOURCE OF    │   └───────────────────┘
                          │ TRUTH (native)│
                          └──────────────┘
```

---

## Railway service map

| Railway service | rootDirectory | Public | Port | Volume | Healthcheck |
|---|---|---|---|---|---|
| knowledge-gateway | `conqr_knowledge` | ✅ | 8000 | — | `/healthz` |
| ragflow-api | `deploy/railway/ragflow-api` | ❌ | 9380 | — | `/v1/health/ready` |
| ragflow-worker | `deploy/railway/ragflow-worker` | ❌ | — | — | (restart policy) |
| elasticsearch | `deploy/railway/elasticsearch` | ❌ | 9200 | `esdata:/usr/share/elasticsearch/data` | (via ragflow readiness) |
| mysql | `deploy/railway/mysql` | ❌ | 3306 | `mysql_data:/var/lib/mysql` | (restart policy) |
| redis | `deploy/railway/redis` | ❌ | 6379 | `redis_data:/data` | (restart policy) |
| **Backblaze B2** | external (not a Railway service) | ☁️ | S3 API | n/a (B2-managed durability) | B2 console / `validate_backblaze_storage.py` |

Object storage is **external Backblaze B2** — there is **no `minio` Railway service
and no `minio_data` volume** in production. Combined RAGFlow (API+worker in one
service) is **local/demo only** — never the production default.

---

## Env var checklist (production)

Full reference: `deploy/railway/.env.production.example`. Summary:

**knowledge-gateway:** `CK_ENV=production`, `CK_TENANTS_FILE`, `CK_PRINCIPALS_FILE`,
`CK_CORS_ALLOW_ORIGINS`, `PORT=8000`. *(Gateway crashes on startup if any of the
first four are missing/empty — by design.)*

**ragflow-api / ragflow-worker:** `MYSQL_HOST/PORT/DBNAME/USER/PASSWORD`,
`ES_HOST/ES_USER/ELASTIC_PASSWORD`, `REDIS_HOST/PORT/PASSWORD` (Railway hosts
`*.railway.internal`; passwords via `$ref`), `DOC_ENGINE=elasticsearch`,
`DEVICE=cpu`, `REGISTER_ENABLED=0`, `RAGFLOW_DEPLOYMENT_MODE=production`,
`RAGFLOW_DEV=0`, `RAGFLOW_SECRET_KEY` (generated), `CORS_ALLOW_ORIGINS`,
worker `WS=2`. **Object storage (Backblaze B2):** `STORAGE_IMPL=AWS_S3`,
`S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET`, `S3_PREFIX_PATH=ragflow`,
`S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` (B2 app-key secrets — set as Railway
**project-shared** variables so both services see them), `S3_ADDRESSING_STYLE=path`,
`S3_SIGNATURE_VERSION=s3v4`. *(Verified against `rag/utils/s3_conn.py` +
`common/settings.py`: selector is `AWS_S3`, not `s3`; settings come from the
`s3:` block of `service_conf.yaml`, fed by these env vars via the entrypoint's
`${VAR}` substitution.)*

**Datastores:** `ELASTIC_PASSWORD`, `MYSQL_ROOT_PASSWORD`, `REDIS_PASSWORD` —
**all `generate:true`, no defaults.** ES sets `RAILWAY_RUN_UID=0` (non-root volume
permissions). **B2 credentials are external secrets — never generated, never
committed.**

Secret **files** (`tenants.json`, `principals.json`) are provided via Railway file
mounts to the paths in `CK_TENANTS_FILE`/`CK_PRINCIPALS_FILE` — never committed
(`.gitignore` blocks `**/tenants.json`, `**/principals.json`, `**/secrets/`).

---

## Public/private rules (enforced)

- Attach a public domain to **knowledge-gateway only**. Never run `railway domain`
  on ragflow-*, mysql, redis, or elasticsearch. (Backblaze B2 is external and
  reached only by ragflow-* over the B2 S3 endpoint with a bucket-restricted key.)
- All inter-service traffic uses `<service>.railway.internal` (private, per-environment).
- Apps/agents receive a **ConqrAI bearer token**, never a RAGFlow API key.
- RAGFlow UI / API / MCP are never exposed; the agent path is the **Gateway MCP**.

---

## Deployment commands (Railway CLI)

```bash
# 0) No fork image to build. ragflow-api/worker are a THIN OVERLAY on stock
#    infiniflow/ragflow:v0.26.0 (Dockerfile = FROM stock + COPY the B2-enabled
#    service_conf.yaml.template). Railway builds them from the repo in seconds.

railway login                      # already authenticated in this setup
railway init                       # one project, one environment per stage
# Services come from deploy/railway/railway.json (rootDirectory per service).
# Datastore passwords are generate:true; cross-wired by $ref automatically.

# Provide Gateway secret files (NOT in git): Railway dashboard "Config files" /
# mount tenants.json -> /secrets/tenants.json, principals.json -> /secrets/principals.json
# Set CK_CORS_ALLOW_ORIGINS and (on ragflow-*) CORS_ALLOW_ORIGINS.

# Backblaze B2 (external object storage) — set as PROJECT-SHARED secrets so both
# ragflow-api and ragflow-worker inherit them:
railway variables set --shared \
  STORAGE_IMPL=AWS_S3 \
  S3_ENDPOINT=https://s3.us-east-005.backblazeb2.com S3_REGION=us-east-005 \
  S3_BUCKET=ConqrKnowledge S3_PREFIX_PATH=ragflow \
  S3_ACCESS_KEY_ID=<B2-bucket-restricted-keyID> S3_SECRET_ACCESS_KEY=<B2-appKey> \
  S3_ADDRESSING_STYLE=path S3_SIGNATURE_VERSION=s3v4

railway up                         # build + deploy all services
railway domain --service knowledge-gateway     # PUBLIC domain — this service ONLY

# Add volumes (if not declared via railway.json) — NO minio volume:
railway volume add --service elasticsearch --mount /usr/share/elasticsearch/data
railway volume add --service mysql         --mount /var/lib/mysql
railway volume add --service redis         --mount /data
```

Then run the validation suite (`deploy/railway/validation/README.md`), including
`validate_backblaze_storage.py`, before any customer data.

---

## Rollback strategy

| Failure | Action |
|---|---|
| Bad Gateway/RAGFlow deploy | Railway keeps prior deployments — **redeploy the previous build** from the service's Deployments tab/CLI. Gateway/worker are stateless → instant, safe rollback. |
| RAGFlow image regression | Pin `deploy/railway/ragflow-*/Dockerfile` `FROM` back to the previous stock tag (e.g. `infiniflow/ragflow:v0.26.0`); `railway up`. |
| Healthcheck never green | New deploy never receives traffic (healthcheck gate) → previous deploy stays live. Investigate `/v1/health/ready` `failed[]` (names the broken dependency). |
| Stateful corruption (MySQL/ES volume) | Restore the volume from backup into a **new** environment (Railway restores create a new service), validate, then cut over. See `BACKUP_RESTORE_RUNBOOK.md`. |
| Object data issue | Raw files live in **Backblaze B2** (off Railway, versioned) — restore the object version in B2; no Railway rollback needed. |
| Config/secret error in production | Fail-fast crash → previous deploy unaffected; fix the env/file and redeploy. |
| Index loss/corruption | ES is derived: **reindex from source of truth** (Hub/native = B2 raw files/connectors) per the runbook. |

**Migrations:** RAGFlow schema migrations run in the image entrypoint; before a
RAGFlow version bump, snapshot MySQL and the ES volume so you can roll back data
as well as image.

---

## Cost estimate (Railway Pro; CPU $20/vCPU·mo, RAM $10/GB·mo, vol $0.15/GB·mo, Railway egress $0.05/GB; LLM/embedding + B2 separate)

Railway infra no longer includes a MinIO volume (object storage moved to B2).

| Scenario | Topology | Railway infra / mo | Backblaze B2 / mo | + External embed/LLM |
|---|---|---|---|---|
| **One tenant (production)** | split api+worker, ES 6–8 GB | **~$290–455** | **~$1–10** (50–200 GB @ $6/TB; egress mostly free) | $50–150 |
| **Several tenants (shared stack)** | ES 16 GB, worker ×2 | **~$510–790** | **~$6–30** (1–5 TB) | $200–800 |
| **Environment-per-tenant** | Scenario-1 infra × N (Gateway shared) | **~$290–455 × N** | **~$6/TB total** (one B2 account, prefix per tenant) | scales with usage |

**Backblaze B2:** storage **$6/TB/mo** ($0.006/GB); egress **free up to 3× stored
data/mo**, then **$0.01/GB** (and free egress via Cloudflare/Fastly/bunny.net CDNs).
Class B/C API transactions have generous free daily tiers. Net: object storage
drops from ~$7.5–30/mo of Railway volume to a few dollars on B2, with far better
durability. ES single-node 32 GB / no-HA remains the scaling wall → external
managed ES (+$100–500/mo) for serious multi-tenant. Gates: `PRODUCTION_READINESS_CHECKLIST.md`.

---

## Backblaze B2 object storage (setup)

ConqrAI production object storage is Backblaze B2 (S3-compatible).

### Bucket separation (staging vs production)

**Never share one bucket across environments.** Use a separate, dedicated B2
bucket per environment, each with its own bucket-restricted Application Key:

| Environment | Bucket (region) | App key | `B2_EXPECT_DELETE` for validation |
|---|---|---|---|
| **production** | **`ConqrKnowledge`** (`us-east-005`, private, versioned) | bucket-restricted; **omit `deleteFiles`** by default (`deleteFiles` only if hard-delete is the chosen policy) | **unset** (retain) by default |
| production-staging | a SEPARATE bucket (create before staging tests, e.g. `ConqrKnowledgeStaging`) | bucket-restricted; **include `deleteFiles`** to validate hard-delete | `true` |

Inside each bucket use `S3_PREFIX_PATH=ragflow` (single-bucket mode — required so a
bucket-restricted key never needs to create buckets). Keeping staging and prod in
separate buckets means a staging test (including a `B2_EXPECT_DELETE=true` hard-delete
check) can never touch production objects.

> **Later improvement (not a blocker):** RAGFlow's S3 layer supports `prefix_path`,
> so a **tenant-specific prefix** (e.g. `ragflow/<tenant_id>/…`) could give
> per-tenant object isolation within a bucket. The current Gateway already isolates
> tenants at the metadata/retrieval layer, so this is a defense-in-depth enhancement
> to schedule later — do not block go-live on it.

### Steps (per environment)

Production bucket is **`ConqrKnowledge`** in **`us-east-005`** (private, "keep all
versions"). Repeat these for the separate staging bucket when you create it.

1. **Create the B2 bucket** (Backblaze console → B2 Cloud Storage → Buckets),
   **Private**. Production = `ConqrKnowledge` (done). Staging = a separate bucket
   (e.g. `ConqrKnowledgeStaging`). Note the **region** from its endpoint
   (production is `us-east-005`).
2. **Endpoint URL**: `https://s3.<region>.backblazeb2.com` — production is
   `https://s3.us-east-005.backblazeb2.com`. A B2 account is single-region.
3. **Enable encryption (recommended):** bucket encryption is currently *Disabled* —
   turn on **SSE-B2** (bucket default server-side encryption) for at-rest encryption.
4. **Create an S3-compatible Application Key** (App Keys → Add a New Application
   Key, or `b2 key create`) — **bucket-restricted**, NOT the Master Application Key.
   Capabilities:
   - `listBuckets`, `listFiles` (RAGFlow `head_bucket`/list),
   - `readFiles` (retrieval/download),
   - `writeFiles` (ingest/upload),
   - `deleteFiles` — include for **staging** (to validate hard-delete); **omit for
     production** unless hard physical deletion is the chosen policy.
   ```bash
   b2 account authorize <MASTER_KEY_ID> <MASTER_APP_KEY>   # local only; never deploy the master key
   b2 key create --bucket ConqrKnowledge ck-prod-rw listBuckets,listFiles,readFiles,writeFiles
   #   -> <applicationKeyId> <applicationKey>  ==  S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY
   ```
5. **Store creds in Railway** as **project-shared** secrets so ragflow-api and
   ragflow-worker share them: `S3_ACCESS_KEY_ID`=keyID,
   `S3_SECRET_ACCESS_KEY`=applicationKey. Never commit them (`.gitignore` blocks
   `.env*`, `*.key`, `secrets/`).
6. **Configure** `STORAGE_IMPL=AWS_S3`, `S3_ENDPOINT=https://s3.us-east-005.backblazeb2.com`,
   `S3_REGION=us-east-005`, `S3_BUCKET=ConqrKnowledge`, `S3_PREFIX_PATH=ragflow`,
   `S3_ADDRESSING_STYLE=path`, `S3_SIGNATURE_VERSION=s3v4`. These render into the
   `s3:` block of `service_conf.yaml` at container start.
7. **Test** the key against the endpoint (the `aws s3 ls` equivalent) BEFORE
   wiring RAGFlow:
   ```bash
   aws s3 ls s3://ConqrKnowledge/ \
     --endpoint-url https://s3.us-east-005.backblazeb2.com
   ```
   or run `deploy/railway/validation/validate_backblaze_storage.py` (same boto3
   config RAGFlow uses: list → write → read → list → [delete if `B2_EXPECT_DELETE=true`]).
   For production (no `deleteFiles`) run read/write only — `B2_EXPECT_DELETE` unset;
   run the full delete check against the staging bucket.

### Unpublish vs hard delete (policy)

- **Unpublish / archive** = a `lifecycle_state` change. The B2 object is **RETAINED**;
  it simply stops being retrievable because the Gateway's mandatory lifecycle filter
  excludes non-published states. No B2 deletion occurs. This is the default.
- **Hard delete** = an explicit document delete, which calls B2 `delete_object`
  (`rag/utils/s3_conn.py:rm`) and physically removes the object. This happens **only
  if** the bucket key has `deleteFiles` **and** hard deletion is the chosen policy.
- Therefore: unpublish/archive must **never** physically delete a B2 object unless
  the deployment is explicitly configured for hard delete. Validate the chosen
  behavior with `B2_EXPECT_DELETE` (true → expect physical deletion; unset → expect
  retention).
