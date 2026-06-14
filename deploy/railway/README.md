# deploy/railway — ConqrAI Knowledge OS production scaffold

Production-oriented split topology for Railway Pro. **Not** a pilot. Combined
RAGFlow (API+worker in one container) is local/demo only and is not provided here.

```
deploy/railway/
├── railway.json              # root service map (public/private, volumes, $ref/generate secrets)
├── .env.production.example   # env reference (no real values)
├── ragflow-api/              # PRIVATE: web+admin, task executor disabled  (FROM fork image)
├── ragflow-worker/           # PRIVATE: task executors, webserver disabled (FROM fork image)
├── elasticsearch/            # PRIVATE: single node, no default password, volume
├── mysql/                    # PRIVATE: metadata DB, no default password, volume
├── redis/                    # PRIVATE: valkey queue/cache, noeviction, volume
└── validation/              # live validation suite (PHASE D/E/F/G/H) — NOT YET EXECUTED
```

Object storage is **external Backblaze B2** (`STORAGE_IMPL=AWS_S3`) — there is **no
`minio` service and no `minio_data` volume** in production. MinIO is documented only
for local/demo mode (the upstream `docker/docker-compose.yml` `minio` service).

The Gateway (the only PUBLIC service) builds from `../../conqr_knowledge`
(`Dockerfile` + `railway.json` there).

**Before deploying:**
1. Build & push the ConqrAI RAGFlow v0.26.0 **fork** image; set its tag in
   `ragflow-api/Dockerfile` and `ragflow-worker/Dockerfile` (the stock infiniflow
   image lacks `/v1/health/ready` and the production secret-refusal).
2. `railway.json` `source.repo` is set to `conqrai/ConqrKnowledge_RagFlow` — change it if you push the monorepo elsewhere.
3. Provide `tenants.json` / `principals.json` via Railway file mounts (never git).

Full guide: `../../RAILWAY_PRODUCTION_DEPLOYMENT.md`. Go-live gates:
`../../PRODUCTION_READINESS_CHECKLIST.md`.
