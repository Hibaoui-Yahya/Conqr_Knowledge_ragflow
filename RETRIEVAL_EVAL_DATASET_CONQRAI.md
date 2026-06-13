# Retrieval Evaluation Dataset Proposal — ConqrAI (T10 + T10b)

**Purpose:** A defensible, repeatable measure of retrieval quality for the knowledge layer. **T10b** makes it **source‑agnostic**: it covers **standalone Conqr Knowledge** (native upload/manual/agent‑KB, no Hub), **suite‑integrated** sources (Hub/CRM/Time/Top‑Talent), and **external** sources (Confluence/Notion/SharePoint/Drive/website/API/external‑KB) — and validates filtering and **leakage** across `tenant`, `visibility`, `sensitivity`, `lifecycle_state`, and `source_owner`.
**Built on:** RAGFlow's evaluation framework — `EvaluationDataset/Case/Run/Result` (`api/db/db_models.py:1276‑1338`; `api/db/services/evaluation_service.py`). No new models required.

---

## 1. Goals
- Establish a **baseline** retrieval quality number before/after every Sprint‑1+ change.
- Measure quality **per `product_scope`** (`knowledge`, Hub, CRM, Time, Top Talent, shared) and per **`source_owner`** / `source_type`.
- Validate that **taxonomy filters** (tenant/workspace/visibility/sensitivity/**lifecycle_state**/**source_owner**) return the right scope and **never leak** across tenant, visibility, sensitivity, lifecycle_state, or source_owner.
- Confirm **standalone mode** works with zero external/suite sources, and **mixed retrieval** across native + external sources returns correct provenance.
- Provide the regression gate for Phases 1–3 of `ROADMAP_CONQRAI_KNOWLEDGE_OS.md`.

## 2. What we measure
**Retrieval metrics** (ground‑truth = expected chunk/doc IDs):
- **Recall@k** (k=3,5,10) — fraction of relevant chunks retrieved.
- **MRR** — rank of the first relevant chunk.
- **nDCG@k** — graded ranking quality.
- **Citation precision** — fraction of cited chunks that are truly relevant.
- **Filter correctness** — % of results matching the requested taxonomy filter (must be 100%); **leakage rate** across tenant/visibility (must be 0%).
- **Latency** (`EvaluationResult.execution_time`) and **token usage** (`token_usage`).

**Answer metrics** (optional, when `reference_answer` set):
- **Groundedness** (answer supported by cited chunks), **faithfulness**, **answer relevance**.

## 3. Mapping to RAGFlow evaluation models

| Concept | Model / field | ConqrAI usage |
|---------|---------------|---------------|
| Eval set | `EvaluationDataset` (`:1276`) | one per tenant‑sample; `kb_ids` = seeded ConqrAI KBs |
| Test case | `EvaluationCase` (`:1292`) | `question`, optional `reference_answer`, `relevant_doc_ids`, `relevant_chunk_ids`, **`metadata`** (`:1300`) |
| Case metadata | `EvaluationCase.metadata` | `{product_scope, source_owner, source_type, source_url, sync_mode, sync_status, lifecycle_state, expected_visibility, expected_tenant, sensitivity, difficulty, lang, case_type, expect_empty, query_filters}` (T10b) |
| Run | `EvaluationRun` (`:1307`) | `dialog_id` = the retrieval profile under test; `config_snapshot` |
| Result | `EvaluationResult` (`:1324`) | `retrieved_chunks`, `metrics`, `execution_time`, `token_usage` |

## 4. Coverage matrix (current v2 / T10b = 35 cases; grow to 40+→150)

| product_scope / group | source_owner | example queries | covered |
|---------------|--------------|-----------------|---------|
| **Conqr Knowledge (standalone, native)** | `conqr_knowledge` | standalone admin guide; uploaded vendor SLA PDF; manual note; **agent‑specific KB**; internal refund procedure | ✅ ≥5 native |
| **Conqr Time / Hub / CRM / Top Talent (suite)** | `conqr_time`/`conqr_hub`/`conqr_crm`/`conqr_top_talent` | carry‑over holidays (FR/EN); incident runbook; ACME churn; BetaCorp account; interview scorecard; GDPR retention | ✅ (the original 19) |
| **External sources** | `confluence`/`notion`/`sharepoint`/`website`/`external_kb` | Confluence architecture page; Notion roadmap; SharePoint MSA; legacy helpdesk KB article; public docs site rate limits | ✅ ≥5 external |
| **Mixed retrieval** | native + external | refund handling across internal procedure + Confluence; rate limits from internal notes + public site | ✅ ≥2 mixed |
| **shared / governance** | `conqr_knowledge` | data classification; who can access confidential notes | ✅ |

**Leakage / negative cases** assert empty results across: **tenant** (query as other tenant), **visibility** (wrong team), **sensitivity** (restricted without clearance), **lifecycle_state** (draft not returned under a published filter), and **source_owner** (a `conqr_knowledge`‑scoped query must not return Confluence chunks).

## 5. Case schema (JSON seed, `test/data/conqrai_eval/*.json`)
```json
{
  "question": "How many carry-over holiday days are allowed?",
  "reference_answer": "Up to 5 days may be carried into the next year, expiring March 31.",
  "relevant_doc_ids": ["doc_time_holiday_policy_v3"],
  "relevant_chunk_ids": ["chk_time_holiday_carryover_01"],
  "metadata": {
    "product_scope": "time",
    "source_type": "time_policy",
    "expected_tenant": "tenant_demo",
    "expected_visibility": "tenant",
    "sensitivity": "internal",
    "difficulty": "easy",
    "lang": "en"
  }
}
```

## 6. Build methodology
1. **Seed a demo tenant** with representative, *published* content per app (anonymized/synthetic — no real customer PII). Tag every doc with the ADR‑6 taxonomy.
2. **Author cases** with SMEs from each app team: question + the chunk(s) that should answer it (`relevant_chunk_ids`). Mix difficulty (lookup vs multi‑hop vs negative/should‑refuse).
3. **Add filter/leakage twins** (wrong tenant/visibility → expect empty).
4. **Load** via an evaluation seed script/API; create one `EvaluationRun` per retrieval profile (`dialog_id`).
5. **Run & record** `metrics_summary`; commit a baseline report (`docs/conqrai/eval-baseline.md`).
6. **Gate:** re‑run on every change to retrieval, taxonomy, or sync; fail CI on regression beyond a tolerance.

## 7. Targets (initial, to calibrate after baseline)
| Metric | v1 target |
|--------|-----------|
| Recall@5 (easy lookups) | ≥ 0.90 |
| Recall@5 (overall) | ≥ 0.75 |
| MRR | ≥ 0.70 |
| Citation precision | ≥ 0.80 |
| Filter correctness | **100%** |
| Cross‑tenant/visibility leakage | **0%** |
| "Should‑refuse" handled (insufficient evidence) | ≥ 0.90 |

## 8. Reporting
Per run: overall + per‑`product_scope` + per‑`source_type` breakdown, plus a **leakage section** (must be all‑zero). Track trend across runs in a small dashboard later (Roadmap Phase 5 / K18).

## 9. Notes & risks
- **PII/privacy:** use synthetic/anonymized seed content; never load real customer data into the eval tenant.
- **Ground‑truth drift:** when seeded content changes, update `relevant_chunk_ids` (tie cases to `version`).
- **Multilingual:** include EN + FR cases (suite is FR/EN relevant); Arabic/Darija explicitly **deferred** per scope.
- **Dependency:** needs T1 (installable backend) + a running KB; case authoring can start now in parallel.
