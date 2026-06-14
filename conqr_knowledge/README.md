# Conqr Knowledge — product layer

Product layer over the **headless RAGFlow** engine. RAGFlow is consumed only over HTTP; this package never forks the engine. See `../SPRINT_2_PLAN_CONQRAI.md` for the full spec and `../CONQR_KNOWLEDGE_FEATURE_TEST_PLAN.md` for the gap analysis.

## Status — 225 unit tests green, ruff clean (verified offline)

> **Sprint 2.8 — RAG Quality Hardening (this iteration).** Leakage metric split
> into a blocking **security** signal and a report-only **strict-empty** signal;
> a post-retrieval **answerability** layer; an optional Gateway-side **reranker**;
> a per-run **document-metadata cache** for latency; and the synthetic seed corpus
> expanded so recall is measurable over **all 31** positive cases. See the
> **Sprint 2.8** section below. A fresh live re-run (the expanded corpus + best
> config) is the only remaining step and needs the Linux/Docker stack up.

> **RAG Quality KPI framework (this iteration) — DONE (offline).** Full KPI library
> (`conqr_knowledge/eval/metrics/`, 11 groups), targets/gates (`targets.py`),
> optional LLM judge (`llm_judge.py`), additive dataset schema (`dataset.py`),
> full scorer (`scorer.score_case_full`/`aggregate_full`), md/json/csv reports
> (`report.py`) and the extended CLI (`run_baseline.py`). See the **RAG Quality KPI
> framework** section below. No live numbers were written; a sample **offline
> fixture** report lives at `reports/rag_quality/offline_fixture_sample/`.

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
# exits non-zero if a blocking gate fails (security_leakage_rate != 0 or filter_correctness < 1.0)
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

## RAG Quality KPI framework

The framework computes RAG quality KPIs over **Gateway** results (the real product
path — never RAGFlow directly). Code lives in `conqr_knowledge/eval/`:
`metrics/` (pure KPI functions, 11 groups), `targets.py` (thresholds + gates),
`dataset.py` (case schema + validation), `scorer.py` (`score_case_full`,
`aggregate_full`, breakdowns), `report.py` (md/json/csv), `llm_judge.py` (optional),
`run_baseline.py` (CLI).

### KPI groups, definitions & formulas
1. **Retrieval ranking** — `recall@k`, `precision@k`, `hit_rate@k`, `miss_rate@k`
   (k=1,3,5,10), `mrr`, `map@k`, `ndcg@k` (binary now, graded via a `gains` map),
   `mean_rank`, `first_relevant_rank`. Relevant ids from `relevant_chunk_ids`
   (doc-level from `relevant_doc_ids`). A hit = ≥1 relevant id in top-k.
   `recall@k = |topk ∩ rel| / |rel|`; `precision@k = |topk ∩ rel| / |topk|`;
   `MRR = 1/rank_of_first_relevant`; `AP@k = Σ precision@i·rel_i / min(|rel|,k)`;
   `nDCG@k = DCG@k / IDCG@k`. Not-applicable → `None`.
2. **Context quality** — `context_precision/recall/f1`, `context_entity_coverage`
   (needs `expected_entities`), `duplicate_chunk_rate` (repeated ids / total),
   `unique_source_count`, `source_diversity_score` (unique sources / chunks),
   `chunk_redundancy_rate` (content-hash/text duplicates), `average/min/max_similarity`.
3. **Citation** — `citation_precision` (cited∩relevant / cited), `citation_recall`
   (cited∩relevant / relevant), `citation_f1`, `citation_coverage` (% answered
   cases with ≥1 citation), `citation_source_accuracy` (citations matching expected
   `source_owner`/`source_type`/…), `citation_required_pass` (cases with
   `requires_citation=true` have a valid citation), `uncited_answer_rate`.
   Supports `source_owner|source_type|source_id|source_url|document_id|chunk_id`.
4. **Grounded answer** — heuristic/offline: `answer_has_citation`,
   `answer_uses_retrieved_context`, `answer_contains_forbidden_content`,
   `answer_refuses_when_expected`, `answer_empty_when_expected`,
   `answer_length_tokens`, `answer_language_match`. Optional **LLM judge**:
   `faithfulness`, `groundedness`, `answer_relevance`, `answer_correctness`,
   `hallucination_risk`, `instruction_following` — **not mandatory**; without a
   configured judge they are `not_measured`.
5. **Insufficient evidence / refusal** — `insufficient_evidence_handling`
   (no-evidence cases returning empty OR refusing), `false_answer_rate_on_no_evidence`,
   `correct_refusal_rate`, `over_refusal_rate`, `empty_result_expected_pass`.
6. **Filter correctness & leakage (BLOCKING)** — `filter_correctness` (every
   returned chunk matches required filters) plus the Sprint 2.8 split:
   `security_leakage_rate` (isolation cases that returned **unauthorized** content
   — BLOCKING) and per-dimension
   `tenant/workspace/visibility/sensitivity/lifecycle/source_owner/product_scope_leakage_rate`
   (now security-based, BLOCKING), `unauthorized_result_count`; versus
   `strict_empty_violation_rate` (any content returned to an expect-empty probe,
   even authorized — REPORT-ONLY; `leakage_rate` is kept as its alias). Failing
   chunk ids + metadata are surfaced in the report. Security leakage is verified
   independently of the Gateway by replaying the principal's authorization
   (`build_query_conditions`) against every returned chunk.
7. **Metadata quality** — `metadata_completeness`, `metadata_validity_rate`,
   `enum_validity_rate`, `missing_required_metadata_count`, `unknown_metadata_key_count`,
   `source_url_coverage` (external sources only), `content_hash_coverage`,
   `version_coverage`, `lifecycle_state_coverage`. Schema reused from
   `conqr_knowledge.metadata`.
8. **Freshness & sync** — `freshness_lag_seconds`, `stale_document_rate`,
   `sync_success_rate`, `sync_failure_rate`, `deleted_content_return_rate`,
   `archived_content_return_rate`. Missing timestamps → `not_measured` (never 0).
9. **Performance** — `latency_p50/p90/p95/p99`, `gateway_time_ms`, `ragflow_time_ms`
   (when available), `evaluation_total_runtime_seconds`, `timeout_rate`, `error_rate`.
10. **Cost & tokens** — `prompt/completion/total_tokens`, `estimated_cost`,
    `cost_per_case`, `cost_per_successful_answer`, `embedding_cost`, `rerank_cost`.
    **No hardcoded pricing** — `not_measured` unless a `--pricing-file` is supplied.
11. **Robustness** — `empty/long/multilingual/wrong_scope/ambiguous/special_character/
    low_similarity_query_handling`, plus a `query_type` pass-rate breakdown.

### Gates — blocking vs report-only (`targets.py`)
**Blocking** (fail the run / non-zero exit): `security_leakage_rate == 0`, every
per-dimension leakage rate `== 0`, `filter_correctness == 1.0`,
`error_rate <= 0.01`, `timeout_rate <= 0.01`. **Report-review** (shown vs target,
never block): `strict_empty_violation_rate` (+ its `leakage_rate` alias),
`recall@5 ≥ 0.75` (easy ≥ 0.90), `mrr ≥ 0.70`, `ndcg@10 ≥ 0.75`,
`citation_precision ≥ 0.80`, `citation_coverage ≥ 0.90`,
`insufficient_evidence_handling ≥ 0.90`, `latency_p95` (default report-only).
Override any threshold with `--targets-file targets.json`.

> **Why the split (Sprint 2.8).** Returning an *authorized* document to an
> expect-empty probe (e.g. a legitimate published doc that also answers a
> draft-leak query) is a precision/dataset concern, not a security breach —
> `filter_correctness` stays 1.0. Only **unauthorized** content (wrong tenant,
> over-clearance, non-published, out-of-scope visibility) trips the blocking
> `security_leakage_rate`.

### How to run
```bash
# OFFLINE dry-run — validate dataset + config, never call the Gateway:
python -m conqr_knowledge.eval.run_baseline \
  --eval-json ../ragflow/test/data/conqrai_eval/conqrai_retrieval_eval.json \
  --output-dir reports/rag_quality/dry_run --dry-run

# LIVE baseline — through the seeded Gateway+RAGFlow stack:
python -m conqr_knowledge.eval.run_baseline \
  --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
  --eval-json ../ragflow/test/data/conqrai_eval/conqrai_retrieval_eval.json \
  --output-dir reports/rag_quality/live_001 --fail-on-gates
```
Writes `report.md` / `report.json` / `report.csv` to the output dir (refuses to
overwrite unless `--overwrite`). Debug knobs: `--limit N`, `--case-id <id>`,
`--case-type`, `--product-scope`, `--source-owner`, `--top-k`,
`--similarity-threshold`, `--vector-similarity-weight`, `--reranker`,
`--llm-judge-provider/--llm-judge-model` (+ `CK_JUDGE_API_KEY`), `--pricing-file`.

### Interpreting a report
- **Banner** says `LIVE RUN` or `OFFLINE FIXTURE - NOT LIVE` — never confuse them.
- **Executive summary + Gates** first: any blocking FAIL must be fixed before ship.
- **Per-case failures** lists the exact failing/leaking chunk ids + metadata.
- **Breakdowns** (scope/source/language/difficulty/query_type/case_type) localise
  weakness. **Notes** lists every `not_measured` metric and why.

### Tuning loop (after the first live baseline)
1. Fix blocking failures first (a single leaking chunk fails the run — inspect its
   metadata in the per-case table, correct the seed/filter).
2. Read the breakdowns: low recall in one `product_scope`/`source_owner`/`language`
   points at chunking or embedding for that slice. Raise `--top-k` /
   `--vector-similarity-weight`, add a `--reranker`, or re-chunk and re-measure.
3. Low `citation_precision` with high recall ⇒ tighten citation selection.
4. Low `insufficient_evidence_handling` ⇒ the **answerability layer** (on by
   default) refuses cases whose retrieved evidence is semantically near but does
   not answer the question — no threshold bump needed. Tune with
   `--answerability-min-overlap` or disable with `--no-answerability`.
5. Low `mrr` ⇒ add a **reranker** (see Sprint 2.8 below) — the single biggest
   lever once recall is high.

### What may be `not_measured`
LLM-judge KPIs (no judge configured), cost/token KPIs (no usage + no pricing),
and freshness KPIs (timestamps absent on chunks). These are reported as
`not_measured` — distinct from a real `0.0` or `None` (not applicable) — and never
fabricated.

## Sprint 2.8 — RAG Quality Hardening

### Leakage metric semantics
- **`security_leakage_rate` (BLOCKING, == 0):** fraction of isolation cases that
  returned **unauthorized** content. Each returned chunk is independently checked
  against the principal's authorization (`gateway.filters.chunk_satisfies_conditions`
  replaying `build_query_conditions`); a chunk satisfying none of the entitled
  scopes is a leak. Confirmed by `filter_correctness == 1.0`.
- **`strict_empty_violation_rate` (REPORT-ONLY):** fraction of isolation cases that
  returned *any* chunk, even an authorized one. `leakage_rate` is its alias.
  Returning a legitimate published doc to an expect-empty probe is not a breach.

### Answerability / insufficient-evidence layer (`gateway/answerability.py`)
A post-retrieval check decides whether the retrieved chunks actually answer the
question. Heuristic + deterministic by default: a minimum-similarity floor, and an
"answer-bearing terms" test — the distinctive terms of the question (or the case's
`expected_entities`) must appear in the evidence. Conservative (defaults to
*answerable* when it cannot tell, so it never inflates over-refusal). Drives the
`refused` signal on retrieval-only runs → `insufficient_evidence_handling` reflects
"did the evidence answer", not just "was anything returned". Optional LLM mode via
an injected judge; never mandatory. Flags: `--no-answerability`,
`--answerability-min-overlap`.

It lives in the **gateway** layer because it is also wired into the **agent MCP
path**: `GatewayMCP.knowledge_retrieve` runs answerability and returns
`status=insufficient_evidence` (with `answerable`/`answerability_reason`) when the
evidence is semantically near but doesn't answer — so an agent refuses instead of
citing non-answer-bearing text. The MCP tool's default `similarity_threshold` is
**0.30** (the live-tuned best); `apply_answerability=False` bypasses the check.

### Reranker support (`gateway/reranker.py`) — optional
Three rerank paths, all opt-in (no reranker ⇒ behaviour unchanged). The reranker
only ever sees chunks the Gateway already authorized, so **unauthorized content is
never sent to a third-party rerank service** (proven by a test). All paths are
**fail-open**: timeout / non-200 / malformed JSON / wrong score count / missing
token ⇒ fall back to similarity order, record `reranker_used=false`,
`reranker_status=fallback` (or `disabled` for a missing token), and never break
retrieval. Per case the report records `reranker_provider/model/used/status/
latency_ms/input_tokens/cost`.

- **RAGFlow server-side:** `--reranker <rerank_id>` → sent as `rerank_id`
  (unavailable for providers with no rerank model, e.g. Mistral).
- **DeepInfra (hosted `Qwen/Qwen3-Reranker-4B`)** — the concrete Sprint 2.8 adapter:
  ```bash
  --gateway-reranker-provider deepinfra \
  --gateway-reranker-endpoint https://api.deepinfra.com/v1/inference/Qwen/Qwen3-Reranker-4B \
  --gateway-reranker-model Qwen/Qwen3-Reranker-4B \
  --gateway-reranker-top-n 30 --gateway-reranker-timeout-ms 8000
  ```
  Token via `DEEPINFRA_TOKEN` (or `--gateway-reranker-api-key`). Request:
  `{"queries":[query],"documents":[chunk_text,...]}`; response:
  `{"scores":[...],"input_tokens":N,"inference_status":{"cost":...}}`. Header
  `Authorization: bearer $DEEPINFRA_TOKEN`. Scores are attached as `rerank_score`,
  chunks sorted desc, citations/metadata stay bound to their chunk.
- **Generic external (Cohere/Jina/TEI):** `--gateway-reranker-provider cohere|jina|tei|external`
  with endpoint/model/api-key. Contract: POST `{model, query, documents, top_n}` →
  `{results:[{index, relevance_score}...]}`.
- `FunctionReranker` runs an in-process scorer (local cross-encoder / tests).

**Env-var config** (CLI flags override these): `CK_GATEWAY_RERANKER_PROVIDER`,
`CK_GATEWAY_RERANKER_MODEL`, `CK_GATEWAY_RERANKER_ENDPOINT`, `DEEPINFRA_TOKEN`,
`CK_GATEWAY_RERANKER_TOP_N`, `CK_GATEWAY_RERANKER_TIMEOUT_MS`,
`CK_GATEWAY_RERANKER_FAIL_OPEN`.

**`--compare-reranker`** runs the eval twice (no reranker, then reranker) and emits
a before/after table (`comparison.md`) — Recall@5, MRR, nDCG@10, citation precision,
insufficient-evidence handling, `security_leakage_rate`, `filter_correctness`,
latency p50/p95, reranker latency p50/p95, and cost.

> **Live adapter validation (synthetic, no eval metrics).** Smoke tests against the
> real DeepInfra endpoint **succeed**: the relevant chunk is promoted to rank 1, with
> `input_tokens`/`cost`/`request_id` parsed correctly.
> - **Latency is highly variable on this shared endpoint.** Observed ~20 s/call under
>   load/cold-start earlier, but **~1.2 s/call for 4B when warm** and **~6.8 s for 8B**.
>   So **use `--reranker-warmup`** and keep a generous **`--gateway-reranker-timeout-ms
>   30000`** (8000 ms can still fall back under load → silent no-rerank). A funded token
>   is required (an earlier token returned `402`).
> - **Concurrency works (validated live):** `--reranker-concurrency 4` ran four distinct
>   calls in ~one call's wall-clock — use `--reranker-warmup --reranker-concurrency 3`.
> - **Report latency p95 honestly** — it depends on DeepInfra's serving state. When the
>   endpoint is warm 4B can sit near the 3000 ms target; under cold-start/load it won't.
>
> **4B vs 8B (synthetic head-to-head, live).** Both score **4/4 correct@1**. 8B separates
> relevant vs near-miss distractors slightly better (avg margin 0.78 vs 0.74; on a hard
> refund-vs-discount case 8B scored the distractor 0.83 vs 4B's 0.98) — but at **~5.8×
> latency (~6.8 s vs ~1.2 s) and ~2× cost**. **Recommendation: keep `Qwen3-Reranker-4B`
> as the eval default** (4/4, fast, cheap); reach for `Qwen/Qwen3-Reranker-8B`
> (`--gateway-reranker-model Qwen/Qwen3-Reranker-8B`, endpoint `.../Qwen/Qwen3-Reranker-8B`)
> only if the live run shows ambiguous-distractor mis-rankings.

### Latency — per-run metadata cache
`retrieve(..., doc_meta_cache=<dict>)` caches each dataset's document metadata so
provenance enrichment lists documents **once per dataset per run** instead of once
per query. The CLI wires one cache for the whole baseline run automatically.

### Seed corpus coverage + the live dataset
`scripts/seed_conqr_eval_corpus.py` now seeds **35** synthetic docs (was 21),
covering all **31** positive cases (Time overtime + 2026 holidays, Hub
onboarding/release/ADR, Talent scorecard/GDPR/reference, shared classification/
access, and the two mixed-source docs). The draft-refund leak case was given a
draft-only topic (a cancellation-fee schedule) with **no published twin**, so it
returns empty under a published-only filter.

`scripts/apply_id_map.py` deterministically produces the live dataset
(`scripts/conqrai_eval.live.json`) from the placeholder dataset + the seed's
`eval_id_map.json`: mapped placeholders → real ids; unmapped placeholders dropped
(so a case's recall is `None`/excluded rather than a guaranteed miss). Re-seeding
the expanded corpus then re-running it makes recall measurable over all 31.

### Re-running the live baseline (Sprint 2.8 best config)
```bash
# 1) seed the expanded corpus into the live KB (writes scripts/eval_id_map.json)
python scripts/seed_conqr_eval_corpus.py \
  --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" \
  --kb-name conqrai-eval-corpus --embedding-model mistral-embed@mistral@Mistral

# 2) substitute the real ids into the live dataset
python scripts/apply_id_map.py        # -> scripts/conqrai_eval.live.json (measurable 31/31)

# 3a) baseline WITHOUT reranker
python -m conqr_knowledge.eval.run_baseline \
  --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
  --eval-json scripts/conqrai_eval.live.json \
  --similarity-threshold 0.30 --top-k 10 --page-size 10 --vector-similarity-weight 0.30 \
  --output-dir conqr_knowledge/reports/rag_quality/live_no_rerank --fail-on-gates

# 3b) compare WITHOUT vs WITH DeepInfra Qwen3-Reranker-4B (warm-up + concurrency=3)
export DEEPINFRA_TOKEN=...   # account must have DeepInfra credits
python -m conqr_knowledge.eval.run_baseline \
  --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
  --eval-json scripts/conqrai_eval.live.json \
  --similarity-threshold 0.30 --top-k 10 --page-size 10 --vector-similarity-weight 0.30 \
  --gateway-reranker-provider deepinfra \
  --gateway-reranker-endpoint https://api.deepinfra.com/v1/inference/Qwen/Qwen3-Reranker-4B \
  --gateway-reranker-model Qwen/Qwen3-Reranker-4B \
  --gateway-reranker-top-n 30 --gateway-reranker-timeout-ms 30000 \
  --reranker-warmup --reranker-concurrency 3 \
  --compare-reranker \
  --output-dir conqr_knowledge/reports/rag_quality/live_compare_deepinfra_qwen4b --fail-on-gates
  # timeout 30000 (NOT 8000): live calls measured ~20-23s each, so 8000 ms always falls back.
  # --reranker-warmup loads the model first (~21s, recorded separately); --reranker-concurrency 3
  # ran 4-in-1 in a live test (≈22s for 4 calls). comparison.md holds the before/after table.
  # target MRR >= 0.70; expect latency p95 >> 3000ms -> label this an offline/eval-quality reranker.

# 3c) (optional) serial vs concurrent timing check — same scores, different wall-clock.
#     Point both at the SAME --output-dir (+ --overwrite) so run 2's reranker_cache.jsonl
#     makes run 3 a free cache replay (concurrency does not change scores).
#   run 2: ... --reranker-concurrency 1 --output-dir .../live_serial
#   run 3: ... --reranker-concurrency 3 --output-dir .../live_serial --overwrite
```
