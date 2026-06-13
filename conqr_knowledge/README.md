# Conqr Knowledge — product layer

Product layer over the **headless RAGFlow** engine. RAGFlow is consumed only over HTTP; this package never forks the engine. See `../SPRINT_2_PLAN_CONQRAI.md` for the full spec and `../CONQR_KNOWLEDGE_FEATURE_TEST_PLAN.md` for the gap analysis.

## Status (Sprint 2) — 127 unit tests green, ruff clean (verified offline)
- **S2-1 metadata contract — DONE.** `conqr_knowledge/metadata/` (enums, schema, validate).
- **S2-2 gateway skeleton — DONE.** `conqr_knowledge/gateway/` (config, auth, ragflow_client, FastAPI app).
- **S2-3 filtered retrieval + citations — DONE.** Mandatory tenant/lifecycle/sensitivity guards + multi-call visibility scope merge + citation normalization. Leakage proven via fake-client unit tests (incl. negative control).
- **S2-5 eval scorer — DONE.** `conqr_knowledge/eval/scorer.py` (recall@k, nDCG@k, citation precision, filter correctness, leakage rate, insufficient-evidence handling, latency p50/p95, per-case scorer + aggregator).
- **S2-6 dataset top-up — DONE.** `ragflow/test/data/conqrai_eval/` now 43 cases (31 positive / 12 negative); `--dry-run` valid.
- **S2-7 baseline harness — BUILT.** `conqr_knowledge/eval/run_baseline.py` (CLI + `run_baseline`/`render_markdown`/`gates_pass`), plumbing unit-tested offline incl. a smoke run over the full 43-case dataset. On the Linux host it is one command (see below).
- **S2-4 integration leakage run · S2-7 *live* baseline — PENDING:** need a live 16 GB+ Linux RAGFlow stack (Windows can't install the backend). All logic is ready; only the live run remains.

## Run the baseline (on the seeded Linux/Docker stack)
```bash
# single-KB mode (all logical tenants in one KB; metadata isolation):
python -m conqr_knowledge.eval.run_baseline \
    --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
    --report ../ragflow/test/data/conqrai_eval/BASELINE_REPORT.md
# or multi-tenant: --tenants-file tenants.json  (tenant_id -> {base_url, api_token, dataset_ids})
# exits non-zero if the blocking gates fail (leakage_rate != 0 or filter_correctness < 1.0)
```
First map the placeholder `relevant_chunk_ids` in the dataset to the real seeded chunk ids, and seed team-/workspace-visible positive content with the canonical eval `team`/`workspace` (defaults `eval_team`/`eval_ws`) so it is reachable.

### Live-baseline preflight (verify these two on the stack before trusting numbers)
Both are untestable offline and assumed by the code; confirm on the live stack:
1. **Metadata write verb — PATCH vs PUT.** `gateway/ragflow_client.py:set_doc_metadata` issues `PATCH /api/v1/datasets/{id}/documents/{doc_id}` with `{"meta_fields": ...}` (matches the verified `document_api.py` route), but `http_api_reference.md` documents `PUT` for "Update document". If the live stack rejects PATCH, switch the verb in `set_doc_metadata` (the seed script applies metadata through this same path).
2. **Chunk-ID pagination.** `scripts/seed_conqr_eval_corpus.py:RagflowAdmin.list_chunks` requests `page_size=1000` once. If a seeded doc produces more chunks than one page, paginate (loop `page`) so every placeholder `relevant_chunk_id` maps to a real chunk id — otherwise recall is understated for multi-chunk docs.

## Run the offline subset (works on the Windows dev host)
```bash
cd conqr_knowledge
uv venv --python 3.11 .venv
uv pip install --python .venv -e ".[dev]"
.venv/Scripts/ruff.exe check . && .venv/Scripts/ruff.exe format --check .
.venv/Scripts/python.exe -m pytest -m "not integration and not leakage" -q
```
`integration` / `leakage` markers require a seeded RAGFlow and run on the Linux/CI runner.

## Metadata contract (S2-1)
`validate_metadata(raw)` is the gate every write passes: rejects missing required fields, unknown enum values, unknown keys (`extra="forbid"`), and malformed `source_url`; applies safe defaults (`lifecycle_state=draft`, `visibility=private`, `sensitivity=internal`, `sync_mode=native`). `to_meta_fields(md)` flattens to the `{str: str|list}` shape RAGFlow stores in `meta_fields` and filters on via `metadata_condition`.

## Known engine constraints (carried into the Gateway design)
1. RAGFlow `metadata_condition` is a **flat condition list + one logical operator** — no nested boolean groups. Per-row OR is approximated with `in`-lists; richer logic needs multi-call merge (deferred).
2. Metadata filtering is **document-level** — sensitivity must be uniform per document; split documents that mix sensitivities.
3. Retrieval applies `metadata_condition` only when `document_ids` is empty — the Gateway never sends `document_ids` on a filtered retrieval.
