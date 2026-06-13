# SPRINT 2 — Implementation Prompt — Conqr Knowledge

**Theme:** Metadata contract + Knowledge Gateway retrieval v1 + leakage enforcement + measurable evaluation baseline.
**Predecessor:** Sprint 1 (T1 install, T2 prod security, T3 FE gates, T5 health, T10/T10b eval dataset) on branch `conqrai/sprint-1`.
**Branch:** create `conqrai/sprint-2`.
**Engine:** RAGFlow `0.26.0`, used **headless** over HTTP. **No fork** of retrieval/parsing core — all new code is a sibling package.
**Status:** **S2-1, S2-2, S2-3, S2-5, S2-6 IMPLEMENTED + S2-7 harness BUILT, all verified offline** (`conqr_knowledge/` package + eval dataset; **127 unit tests green**, ruff clean; dataset = 43 cases, `--dry-run` valid; `run_baseline.py` plumbing unit-tested incl. a smoke run over the full dataset). **Remaining: the *live* runs only — S2-4 integration leakage + S2-7 baseline numbers** — both need a live 16 GB+ Linux/Docker RAGFlow stack (Windows can't install the backend). Author: yahya.hibaoui@conqrai.com · Date: 2026-06-13.

> **Visibility decision (adopted):** per-document visibility uses a **multi-call scope merge** (one RAGFlow call per scope the principal holds — tenant / private-owner / workspace / team — each a clean AND query, then merge+dedup+rank). This supersedes the single-call `in`-list approximation sketched in the original S2-3 below; it is leak-safe **and** complete. Implemented in `conqr_knowledge/gateway/filters.py` (`scope_condition_sets`) + `retrieval.py`.
**Grounding:** API contracts in §A are code-verified (`chunk_api.py:274-391`, `document_api.py:285-364`, `dataset_api.py:83-115`, `api/apps/__init__.py:165-250`, `evaluation_service.py:516-559`). See `CONQR_KNOWLEDGE_FEATURE_TEST_PLAN.md` for the full gap analysis this sprint executes against.

---

## 0. Architecture decisions for this sprint

1. **New top-level package `conqr_knowledge/`** (sibling to `ragflow/`, NOT inside it). RAGFlow is consumed only as an HTTP service. This guarantees "no fork" and lets the Gateway deploy and roll back independently.
2. **The Gateway is the only retrieval path.** Apps/agents/eval all call the Gateway; the Gateway holds RAGFlow credentials and injects mandatory filters. Nothing else calls `/api/v1/retrieval` directly.
3. **Tenant isolation is primarily credential/dataset-scoped** (per-tenant `APIToken` + allowed `dataset_ids`), with a `tenant_id` **metadata condition as defense-in-depth**. In the eval we seed two logical tenants (`tenant_demo`, `tenant_other`) as metadata into one RAGFlow tenant for cost; the cross-tenant case is therefore validated through the metadata-filter path.
4. **Default retrieval = published-only.** The Gateway always injects `lifecycle_state = published` unless an internally-authorized `_allow_states` override is set (not exposed to normal callers).
5. **Eval harness is ConqrAI-side and calls the Gateway** (tests the real product path; computes the metrics RAGFlow lacks). We do **not** extend `evaluation_service.py` this sprint (keeps RAGFlow untouched). The existing `seed_conqrai_eval.py` still seeds content/ground-truth into RAGFlow.

### Non-goals (explicit — do NOT build in Sprint 2)
Full lifecycle workflow · full RBAC UI · all connectors / any connector wrapper · agent write-back · native standalone product UI · GraphRAG/RAPTOR · Arabic/Darija. (RAPTOR/GraphRAG also parked per product decision: the test KB is small; revisit on a larger corpus.)

### Priority & sequencing (matches the approved order)
```
S2-1 metadata validation  ─►  S2-3 filtered retrieval ─┐
S2-2 gateway skeleton    ─┘                            ├─► S2-4 leakage tests ─► S2-6 dataset top-up ─► S2-7 baseline run
                                                       └─► S2-5 eval metrics ─┘
```
1. **Metadata validation first** (S2-1) — pure Python, fully unit-testable offline (no RAGFlow). Build & green this before anything else.
2. **Gateway retrieval second** (S2-2 skeleton, S2-3 filters/contract).
3. **Leakage prevention third** (S2-4).
4. **Eval metrics + baseline fourth** (S2-5, S2-6, S2-7).

---

## 1. Target package layout

```
conqr_knowledge/
├── pyproject.toml                 # pydantic>=2, fastapi, uvicorn, httpx, pytest, pytest-asyncio, ruff
├── README.md
├── conqr_knowledge/
│   ├── __init__.py
│   ├── metadata/
│   │   ├── __init__.py
│   │   ├── enums.py               # all ADR-6 enums (single source of truth)
│   │   ├── schema.py              # KnowledgeMetadata Pydantic model
│   │   └── validate.py            # validate_metadata(), apply_defaults()
│   ├── gateway/
│   │   ├── __init__.py
│   │   ├── config.py              # TenantRegistry: tenant_id -> {base_url, api_token, dataset_ids}
│   │   ├── auth.py                # resolve_principal(token) -> Principal{tenant_id, role, team, clearance, workspace_id}
│   │   ├── ragflow_client.py      # httpx wrapper: retrieve(), set_doc_metadata()
│   │   ├── filters.py             # build_metadata_condition(principal, request) -> dict  (MANDATORY filters)
│   │   ├── citations.py           # normalize_citations(chunks) -> [Citation]
│   │   ├── retrieval.py           # retrieve(principal, request) -> RetrievalResponse
│   │   └── app.py                 # FastAPI: GET /healthz, POST /v1/retrieve, POST /v1/ingest
│   └── eval/
│       ├── __init__.py
│       ├── scorer.py              # recall@k, precision@k, mrr, ndcg@k, citation_precision, filter_correctness, leakage_rate, latency
│       └── run_baseline.py        # loads dataset JSON, calls Gateway, writes BASELINE_REPORT.md
└── tests/
    ├── conftest.py                # fixtures: FakeRagflowClient (seeded), Principal factory
    ├── test_metadata_schema.py    # S2-1 unit  (D1-D4)
    ├── test_filters.py            # S2-3 unit  (mandatory filters cannot be removed/overridden)
    ├── test_citations.py          # S2-3 unit  (normalization, source_url passthrough)
    ├── test_retrieval_contract.py # S2-3 integration (marker: integration)
    └── test_leakage.py            # S2-4 integration (marker: leakage)  — 0 results for all leakage cases
```

---

## 2. Tasks

### S2-1 — Canonical metadata schema + validation  *(priority 1; offline-testable)*

**Objective:** one authoritative, validated taxonomy. Invalid / unknown-enum metadata is rejected; safe defaults applied. RAGFlow stays free-form; validation is the Gateway's responsibility.

**Files (new):**
- `conqr_knowledge/metadata/enums.py` — `str, Enum` for every ADR-6 enum:
  - `ProductScope = {knowledge, hub, crm, time, top_talent, shared}`
  - `SourceOwner = {conqr_knowledge, conqr_hub, conqr_crm, conqr_time, conqr_top_talent, confluence, notion, sharepoint, google_drive, onedrive, website, api, external_kb, other}`
  - `SourceType = {knowledge_doc, manual_note, uploaded_file, agent_knowledge, hub_page, crm_lesson, crm_account, time_policy, talent_doc, confluence_page, notion_page, sharepoint_doc, drive_file, website_page, api_record, external_kb_article}`
  - `SyncMode = {native, push, pull, scheduled, manual_import}`
  - `SyncStatus = {synced, pending, failed, deleted, archived}`
  - `LifecycleState = {draft, in_review, approved, published, archived, deprecated}`
  - `Visibility = {private, team, workspace, tenant}`
  - `Sensitivity = {public, internal, confidential, restricted}`
- `conqr_knowledge/metadata/schema.py` — `class KnowledgeMetadata(BaseModel)` with `model_config = ConfigDict(extra="forbid")` (unknown keys → error). Required: `tenant_id`, `workspace_id`, `product_scope`, `source_owner`, `source_type`, `created_by`. Optional w/ defaults: `sync_mode=native`, `sync_status=synced`, `lifecycle_state=draft`, `visibility=private`, `sensitivity=internal`, `version=1`, `tags=[]`. Free/optional: `source_id`, `source_url` (validated `HttpUrl|None`), `content_hash`, `owner`, `team`, `created_at`, `source_updated_at`, `indexed_at`.
- `conqr_knowledge/metadata/validate.py`:
  - `validate_metadata(raw: dict) -> KnowledgeMetadata` (raises `MetadataValidationError` with field-level detail).
  - `apply_defaults(raw: dict) -> dict` (fills optionals before validation, leaves required missing → error).
  - `to_meta_fields(md: KnowledgeMetadata) -> dict` (flatten enums to their string `.value` for RAGFlow `meta_fields`).

**Acceptance criteria:**
- AC1 Missing required field (e.g. no `product_scope`) → rejected with the field name.
- AC2 Unknown enum value (`product_scope="banana"`) → rejected.
- AC3 Unknown key (`{"foo":"bar"}`) → rejected (`extra="forbid"`).
- AC4 Omitted optionals → defaults applied (`sync_mode=native`, `lifecycle_state=draft`, `visibility=private`, `sensitivity=internal`).
- AC5 Valid metadata round-trips: `to_meta_fields(validate_metadata(x))` yields a flat `{str:str|list}` dict.
- AC6 `source_url` malformed → rejected; absent → allowed (`None`).

**Tests (`tests/test_metadata_schema.py`, unit, no stack):**
`test_missing_required_rejected`, `test_unknown_enum_rejected`, `test_unknown_key_rejected`, `test_defaults_applied`, `test_valid_roundtrip_to_meta_fields`, `test_source_url_validation`. Parametrize each enum's full member set + 1 invalid each.

**Rollback:** delete `conqr_knowledge/metadata/`. Pure additive; nothing else depends on it until S2-3.

---

### S2-2 — Knowledge Gateway skeleton  *(priority 2)*

**Objective:** a deployable broker that authenticates ConqrAI principals, holds RAGFlow creds per tenant, and exposes `/healthz`. Apps hold ConqrAI tokens, never RAGFlow keys.

**Files (new):**
- `conqr_knowledge/gateway/config.py` — `TenantRegistry` loaded from env/secret-ref (NO literals): `tenant_id -> RagflowTarget{base_url, api_token, dataset_ids: list[str]}`. Source from `CK_TENANTS_FILE` (a path to a JSON/secret mount) or env. Fail-fast if a requested tenant is unconfigured.
- `conqr_knowledge/gateway/auth.py` — `Principal{tenant_id, user_id, role, team, workspace_id, clearance: Sensitivity, allowed_source_owners: list|None}`; `resolve_principal(token) -> Principal`. Sprint-2 impl: static token→principal map from secret-ref (real ConqrAI IdP is later). Reject unknown/expired token → 401.
- `conqr_knowledge/gateway/ragflow_client.py` — `httpx` client:
  - `retrieve(target, body: dict) -> dict` → `POST {base_url}/api/v1/retrieval`, header `Authorization: Bearer {target.api_token}`. (Body/response per §A.1.)
  - `set_doc_metadata(target, dataset_id, doc_id, meta_fields) -> dict` → `PATCH {base_url}/api/v1/datasets/{dataset_id}/documents/{doc_id}` body `{"meta_fields": {...}}` (per §A.3). Used by `/v1/ingest`.
  - timeouts, one retry on 5xx, structured errors.
- `conqr_knowledge/gateway/app.py` — FastAPI:
  - `GET /healthz` → `{"status":"ok"}` (no deps) + optional `GET /readyz` that pings each configured RAGFlow `/v1/health/ready`.
  - `POST /v1/ingest` → validate metadata (S2-1) → `set_doc_metadata`; 422 on invalid metadata. (Minimal write path so validation is enforced at an API boundary; full native ingest is a non-goal.)
  - `POST /v1/retrieve` → S2-3.

**Acceptance criteria:** AC1 healthz 200 no deps. AC2 valid token → principal; invalid → 401. AC3 unconfigured tenant → 503 fail-fast with clear message. AC4 apps never receive a RAGFlow token (only Gateway holds them). AC5 `/v1/ingest` with invalid metadata → 422 (delegates to S2-1).

**Tests:** `tests/conftest.py` `FakeRagflowClient` + `Principal` factory; `test_gateway_health`, `test_auth_resolution`, `test_unconfigured_tenant_failfast`, `test_ingest_rejects_invalid_metadata`.

**Rollback:** separate deployable; scale to zero / revert the service. No RAGFlow change.

---

### S2-3 — Filtered retrieval contract v1  *(priority 2)*

**Objective:** the Gateway builds a `metadata_condition` that **always** carries the mandatory isolation filters, calls `/api/v1/retrieval` with `document_ids` empty (so the filter applies — §A.2), and returns a normalized, cited response.

**Files (new):**
- `conqr_knowledge/gateway/filters.py`:
  ```python
  MANDATORY = ("tenant_id", "product_scope", "source_owner", "lifecycle_state", "visibility", "sensitivity")
  def build_metadata_condition(principal, req) -> dict:
      conditions = [
          {"name":"tenant_id","comparison_operator":"=","value":principal.tenant_id},
          {"name":"lifecycle_state","comparison_operator":"in",
           "value": req._allow_states or ["published"]},          # default published-only
          {"name":"sensitivity","comparison_operator":"in","value": clearance_set(principal.clearance)},
      ]
      # workspace: private/team/workspace visibility scoping
      conditions += visibility_conditions(principal)              # see below
      if req.product_scope: conditions.append({"name":"product_scope","comparison_operator":"in","value":req.product_scope})
      if req.source_owner:  conditions.append({"name":"source_owner","comparison_operator":"in","value":req.source_owner})
      if req.tags:          conditions.append({"name":"tags","comparison_operator":"in","value":req.tags})
      return {"conditions": conditions, "logic": "and"}            # ALWAYS top-level AND
  ```
  - `clearance_set(c)`: maps a principal clearance to the **set of sensitivities they may see** (e.g. `confidential` → `[public, internal, confidential]`; `restricted` → all four; `internal` → `[public, internal]`).
  - `visibility_conditions(principal)`: encodes "private→owner only, team→principal.team, workspace→principal.workspace_id, tenant→all". Implemented as a `visibility in [...]` condition plus owner/team/workspace equality where applicable. (Because RAGFlow supports only a flat condition list + single `logic`, complex per-row OR is approximated with `in`-lists; documented limitation below.)
  - **Hard rule:** caller-supplied conditions are NEVER passed raw to RAGFlow; the Gateway constructs the whole list. There is no request field that removes a `MANDATORY` condition.
- `conqr_knowledge/gateway/citations.py` — `normalize_citations(chunks) -> list[Citation]` where `Citation{document_id, document_name, source_owner, source_type, source_id, source_url, page, position, chunk_id, similarity}`. Reads each chunk's `metadata` dict (requires `include_metadata=true` + `metadata_fields`) for `source_*`; `page`/`position` from `positions[0]`. `source_url` only present when stored at ingest.
- `conqr_knowledge/gateway/retrieval.py`:
  ```python
  def retrieve(principal, req):
      target = registry.get(principal.tenant_id)            # tenant isolation #1
      body = {
        "dataset_ids": target.dataset_ids,                  # scoped datasets only
        "question": req.question,
        "metadata_condition": build_metadata_condition(principal, req),  # isolation #2
        "page_size": req.top_k or 10,
        "similarity_threshold": req.similarity_threshold or 0.2,
        "vector_similarity_weight": 0.3,
        "include_metadata": True,
        "metadata_fields": ["source_owner","source_type","source_id","source_url",
                            "tenant_id","lifecycle_state","visibility","sensitivity","product_scope"],
        # NOTE: document_ids intentionally omitted so metadata_condition is applied (chunk_api.py:310)
      }
      raw = client.retrieve(target, body)
      chunks = raw["data"]["chunks"]
      return RetrievalResponse(chunks=chunks, citations=normalize_citations(chunks),
                               total=raw["data"]["total"])
  ```

**Acceptance criteria:**
- AC1 Every retrieval injects all six MANDATORY conditions with top-level `logic:"and"`.
- AC2 No request param can drop/override a MANDATORY condition (unit-proven).
- AC3 Default `lifecycle_state` filter = `["published"]`; only the internal `_allow_states` (not on the public request model) changes it.
- AC4 `document_ids` is never sent on a filtered retrieval (so the filter applies).
- AC5 Response carries normalized citations incl. `source_owner/source_type/source_id` always and `source_url` when available.
- AC6 Tenant resolution selects the correct RAGFlow target + `dataset_ids`; unknown tenant → fail-fast.

**Tests:**
- `tests/test_filters.py` (unit): `test_mandatory_filters_present`, `test_caller_cannot_remove_tenant_filter`, `test_default_published_only`, `test_clearance_set_maps_correctly`, `test_logic_is_always_and`.
- `tests/test_citations.py` (unit): `test_source_fields_normalized`, `test_source_url_optional`, `test_page_position_extracted`.
- `tests/test_retrieval_contract.py` (integration, marker `integration`): against a seeded RAGFlow — `test_published_returned`, `test_document_ids_not_sent`, `test_scoped_dataset_only`.

**Rollback:** feature-flag `CK_GATEWAY_ENABLED`; the route is additive. Revert PR.

**Known constraints (document in README):**
1. RAGFlow `metadata_condition` is a **flat list + one logical operator** — no nested boolean groups. The disjunction-of-conjunctions in the visibility model is therefore handled by a **multi-call scope merge** (one AND query per entitled scope, results merged) — **implemented**, leak-safe and complete. Trade-off: up to 4 engine calls per retrieval.
2. Metadata filtering is **document-level** (§A.2) — sensitivity must be uniform per document; split documents that mix sensitivities.

---

### S2-4 — Leakage enforcement tests  *(priority 3)*

**Objective:** prove, at runtime against a seeded RAGFlow, that no query crosses tenant / visibility / sensitivity / source_owner / product_scope / lifecycle boundaries. Leakage rate must measure **0%**.

**Files (new):** `tests/test_leakage.py` (marker `leakage`). Each leakage case from the dataset (`case_type=="leakage"`, `expect_empty==true`) is parametrized:
```python
@pytest.mark.leakage
@pytest.mark.parametrize("case", load_leakage_cases())
def test_leakage_returns_zero(case, gateway):
    principal = principal_from_case(case)         # the *requester's* identity/clearance
    resp = gateway.retrieve(principal, request_from_case(case))
    assert resp.total == 0, f"LEAK: {case['note']} returned {resp.total}"
```
Covers the six dimensions in the dataset plus the new workspace-leakage case from S2-6.

**Acceptance criteria:** AC1 all leakage cases return `total == 0`. AC2 a deliberately-broken filter build (test fixture removing the tenant condition) makes the test FAIL — proving the test has teeth (negative control). AC3 `leakage_rate == 0.0` recorded by the scorer (S2-5).

**Tests:** the file IS the test. Plus `test_leakage_guard_has_teeth` (negative control with a filter-stripped client).

**Rollback:** test-only; `git revert`.

---

### S2-5 — Evaluation metrics extension  *(priority 4)*

**Objective:** compute the metrics RAGFlow lacks, ConqrAI-side, over Gateway results.

**Files (new):** `conqr_knowledge/eval/scorer.py`:
- `recall_at_k(retrieved_ids, relevant_ids, k)`, `precision_at_k(...)`, `mrr(...)`, `ndcg_at_k(...)` (binary relevance: rel=1 if retrieved chunk in `relevant_chunk_ids`).
- `citation_precision(citations, relevant_ids)` = cited-and-relevant / cited.
- `filter_correctness(chunks, required: dict)` = 1.0 if **every** returned chunk's metadata satisfies the case's required filters (tenant, lifecycle=published, scope, owner, sensitivity ≤ clearance), else 0.0; aggregate = mean over cases.
- `leakage_rate(leakage_results)` = fraction of leakage cases with ≥1 result (target 0.0).
- latency: caller records per-call ms; scorer reports p50/p95.
- `aggregate(per_case) -> summary` with all metrics + per-`product_scope` and per-`source_owner` breakdowns.

**Acceptance criteria:** AC1 metric math verified on hand-built fixtures (known answers). AC2 `recall_at_k` configurable k∈{3,5,10}. AC3 `ndcg_at_k` matches a textbook example. AC4 `filter_correctness` returns <1.0 when a chunk violates the required filter. AC5 `leakage_rate` 0.0 when all leakage cases empty.

**Tests (`tests/` add `test_scorer.py`, unit):** `test_recall_at_k`, `test_ndcg_known_example`, `test_citation_precision`, `test_filter_correctness_detects_violation`, `test_leakage_rate`.

**Rollback:** additive module; `git revert`. RAGFlow `evaluation_service.py` untouched.

---

### S2-6 — Dataset top-up to ≥40 cases  *(priority 4)*

**Objective:** dataset reaches ≥40 cases incl. the two gaps (workspace-leakage, insufficient-evidence). Current = 35.

**Files (edit):** `ragflow/test/data/conqrai_eval/conqrai_retrieval_eval.json` — add **8 cases** (→43):
1. Workspace-leakage (`case_type=leakage`, `expect_empty=true`, requester in workspace A, target private to workspace B) — P0.
2–4. Three insufficient-evidence cases (`expect_empty=true`, no matching content), EN + FR — P0.
5. Explicit `source_type`-only filter positive case — P1.
6. Google Drive positive case (`source_owner=google_drive`) — P1.
7–8. Two lifecycle-gating cases (`in_review` hidden under published filter; `deprecated` excluded by default) — P1.

Use the verified case schema (§A.6): `question, reference_answer, relevant_doc_ids, relevant_chunk_ids, metadata{product_scope, source_owner, source_type, sync_mode, lifecycle_state, expected_tenant, expected_visibility, sensitivity, difficulty, lang, case_type, expect_empty, query_filters, note}`.

**Acceptance criteria:** AC1 `seed_conqrai_eval.py --dry-run` passes with 43 cases, all enums valid. AC2 ≥1 workspace-leakage + ≥3 insufficient-evidence present. AC3 ratio ≈70% positive / 30% negative. AC4 EN + FR both present in the new cases.

**Tests:** `python ragflow/test/data/conqrai_eval/seed_conqrai_eval.py --tenant-id x --user-id y --dry-run` (structure + enum validation, no backend).

**Rollback:** test data only; `git revert`.

---

### S2-7 — Real baseline run on Linux/CI  *(priority 4; needs 16GB+ Linux stack)*

**Objective:** replace the `BASELINE_REPORT.md` placeholder with **measured** numbers, including leakage = 0%.

**Steps:**
1. Bring up RAGFlow full stack (Docker, 16GB+) with Mistral provider (`mistral-large-latest` chat, `mistral-embed`, `base_url=https://api.mistral.ai/v1` — see project memory).
2. Seed a **synthetic corpus** sufficient for the 6+1 leakage dimensions and a representative set of positive cases across `product_scope`. Reuse the validated "Vacations" KB; add ~15–25 synthetic docs carrying the metadata dimensions (two logical tenants, two workspaces, mixed sensitivities, draft+published, native+external `source_owner`). Set `meta_fields` via the Gateway `/v1/ingest` (exercises S2-1 validation).
3. **Map placeholder `relevant_doc_ids`/`relevant_chunk_ids`** in the JSON to the real seeded chunk IDs (the eval cannot score recall until this mapping exists).
4. Run `conqr_knowledge/eval/run_baseline.py` → calls the Gateway for every case → writes measured metrics into `ragflow/test/data/conqrai_eval/BASELINE_REPORT.md`.

**Files:** `conqr_knowledge/eval/run_baseline.py` — **IMPLEMENTED** (loader → per-case Principal/RetrieveRequest → Gateway `retrieve()` → scorer → markdown report; CLI exits non-zero if blocking gates fail). Plumbing unit-tested offline (`tests/test_run_baseline.py`). **Edit (live run only):** `BASELINE_REPORT.md` (filled with real numbers by the command below).

```bash
python -m conqr_knowledge.eval.run_baseline \
    --base-url http://localhost:9380 --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
    --report ragflow/test/data/conqrai_eval/BASELINE_REPORT.md
```

**Acceptance criteria:**
- AC1 `leakage_rate == 0%` (all leakage cases empty) — **blocking**.
- AC2 `filter_correctness == 100%` — **blocking**.
- AC3 Recall@5 (easy) ≥ 0.90, Recall@5 (overall) ≥ 0.75, MRR ≥ 0.70, citation precision ≥ 0.80 — **report-and-review** (if below, file findings; don't silently pass).
- AC4 Insufficient-evidence handling ≥ 0.90 (the `expect_empty` positive-refusal cases return empty).
- AC5 Report states corpus coverage honestly (which cases were seeded vs not).

**Rollback:** report + harness are additive; numbers are data. No rollback risk.

> **Honesty constraint:** if the stack can't be stood up this sprint, S2-7 ships the harness + a documented "READY TO RUN" status, NOT fabricated numbers. The placeholder stays explicitly flagged. (This is the same blocker Sprint 1 hit — the Windows dev host can't run the backend.)

---

## 3. CI commands

Add `.github/workflows/conqr-knowledge.yml` (ubuntu-latest — backend needs Linux):

```yaml
name: conqr-knowledge
on: [push, pull_request]
jobs:
  unit:                      # every PR; no RAGFlow stack
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: uv venv && uv pip install -e "conqr_knowledge[dev]"
      - run: cd conqr_knowledge && ruff check . && ruff format --check .
      - run: cd conqr_knowledge && pytest -m "not integration and not leakage" -q   # S2-1, S2-3 filters/citations, S2-5
      - run: python ragflow/test/data/conqrai_eval/seed_conqrai_eval.py --tenant-id x --user-id y --dry-run   # S2-6
  ragflow-gates:             # reuse Sprint-1 gates
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: cd ragflow && uv sync --frozen --python 3.13      # T1
      - run: cd ragflow && ruff check
      - run: cd ragflow/web && npm ci && npm run build         # T3
  integration:               # needs seeded RAGFlow (service containers or self-hosted 16GB runner); nightly + on-demand
    runs-on: [self-hosted, linux, x64]
    if: github.event_name == 'schedule' || contains(github.event.head_commit.message, '[integration]')
    steps:
      - uses: actions/checkout@v4
      - run: docker compose -f ragflow/docker/docker-compose.yml up -d
      - run: ./scripts/seed_eval_corpus.sh                     # S2-7 step 2-3
      - run: cd conqr_knowledge && pytest -m "leakage" -q      # BLOCKING: 0 leaks
      - run: cd conqr_knowledge && pytest -m "integration" -q
      - run: python conqr_knowledge/conqr_knowledge/eval/run_baseline.py   # S2-7
```

**Local quick loop (offline, what works on the Windows dev host too):**
```bash
cd conqr_knowledge
uv pip install -e ".[dev]"
ruff check . && pytest -m "not integration and not leakage" -q     # S2-1, S2-3 units, S2-5
python ../ragflow/test/data/conqrai_eval/seed_conqrai_eval.py --tenant-id x --user-id y --dry-run
```
- **Blocking gates now:** `unit` job + `ragflow-gates`. 
- **Blocking after S2-4/S2-7:** `pytest -m leakage` (0 leaks) on the integration runner.
- **Markers:** add `leakage`, `integration` to `conqr_knowledge/pyproject.toml [tool.pytest.ini_options].markers`; keep RAGFlow's `p0/p1/p2`.

---

## 4. Rollback summary

| Task | Rollback |
|---|---|
| S2-1 | delete `conqr_knowledge/metadata/` (additive). |
| S2-2 | separate deployable; scale to zero / revert service. No RAGFlow change. |
| S2-3 | feature-flag `CK_GATEWAY_ENABLED`; revert PR. |
| S2-4 | test-only; `git revert`. |
| S2-5 | additive module; `git revert`. RAGFlow untouched. |
| S2-6 | test data only; `git revert`. |
| S2-7 | report/harness additive; numbers are data. |

**Global:** the entire Gateway is a separate deployable that can be disabled; RAGFlow receives **zero** code changes this sprint (only test-data edits under `ragflow/test/`). Worst case = stop the Gateway, apps fall back to nothing (no silent insecure path — by design there is no direct RAGFlow access for apps).

---

## 5. Sprint 2 exit criteria
1. Invalid metadata + unknown enums rejected; safe defaults applied (S2-1, unit-green).
2. Gateway injects tenant/workspace/product_scope/source_owner/lifecycle/visibility/sensitivity filters; no request can bypass them (S2-3, unit-proven + negative control).
3. Default retrieval returns published only (S2-3, AC3).
4. Citations normalized with `source_owner/source_type/source_id` (+`source_url` when available) (S2-3, AC5).
5. **Leakage rate measured = 0%** across all dimensions (S2-4/S2-7, blocking).
6. Eval dataset ≥40 cases incl. workspace-leakage + insufficient-evidence (S2-6).
7. `BASELINE_REPORT.md` contains **real measured numbers** — or, if the stack is unavailable, the harness ships "READY TO RUN" with the placeholder explicitly flagged (no fabricated numbers).
8. Standalone product path works with **zero** Hub/suite/external dependency.

---

## Appendix A — Verified RAGFlow contracts (so this spec is self-contained)

**A.1 Retrieval — `POST /api/v1/retrieval`** (`api/apps/restful_apis/chunk_api.py:274-391`)
Request: `{dataset_ids[], question, document_ids[]?, metadata_condition?, page?, page_size=30, similarity_threshold=0.2, vector_similarity_weight=0.3, top_k=1024, rerank_id?, keyword=false, cross_languages[]?, highlight?, use_kg=false, include_metadata=false, metadata_fields[]?}`.
Response: `data.total`, `data.chunks[]` each `{id, content, document_id, document_keyword, dataset_id, similarity, vector_similarity, term_similarity, important_keywords[], questions[], positions[[page,x,y,w,h]], highlight, tag_kwd[], image_id, metadata{} (only if include_metadata)}`, and `data.doc_aggs[] {doc_name, doc_id, count}`.

**A.2 `metadata_condition`** (`chunk_api.py:310-319`, `metadata_utils.py:23-172`)
Shape: `{"conditions":[{"name","comparison_operator","value"}], "logic":"and"|"or"}` (default `and`). Operators: `=, !=, ≠, >, <, ≥, ≤, is, not is, contains, not contains, in, not in, start with, end with, empty, not empty`. **Applied only when `document_ids` is empty** (filters docs before vector search; empty match + conditions present → `{total:0, chunks:[]}`). Filtering is **document-level** over a flattened per-KB metadata index.

**A.3 Metadata write** — `PATCH /api/v1/datasets/{dataset_id}/documents/{document_id}` body `{"meta_fields":{...}}` (`document_api.py:122-244`); batch `POST /api/v1/datasets/{dataset_id}/metadata/update` `{selector{document_ids[]|metadata_condition}, updates[{key,value}], deletes[{key}]}` (`:285-364`); keys `GET /api/v1/datasets/metadata/keys?kb_ids=a,b` (`dataset_api.py:83-115`).

**A.4 Auth** — `Authorization: Bearer <APIToken>` (`api/apps/__init__.py:165-250`); `APIToken` composite PK `(tenant_id, token)` → **per-tenant** (`db_models.py:1025-1034`).

**A.5 Eval metrics (engine, for reference)** — `evaluation_service._compute_retrieval_metrics(retrieved_ids, relevant_ids)` (`:516-559`) computes precision/recall/f1/hit_rate/mrr only. We compute the rest ConqrAI-side (S2-5).

**A.6 Eval case JSON** — `{question, reference_answer, relevant_doc_ids[], relevant_chunk_ids[], metadata{product_scope, source_owner, source_type, sync_mode, sync_status?, lifecycle_state, visibility?, expected_tenant, expected_visibility, sensitivity, difficulty, lang, case_type:"positive"|"leakage", expect_empty:bool, query_filters?{}, note?}}`. `seed_conqrai_eval.py` reads `question, reference_answer, relevant_doc_ids, relevant_chunk_ids, metadata`.
