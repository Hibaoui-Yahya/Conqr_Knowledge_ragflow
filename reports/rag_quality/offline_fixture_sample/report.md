# Conqr Knowledge - RAG Quality KPI Report

> **OFFLINE FIXTURE - NOT LIVE.** Metrics below come from controlled fixtures / a fake client, NOT a live Gateway+RAGFlow run. Do not treat them as a baseline.

## Executive summary

- **Blocking gates:** PASS
- Cases: 43 (31 positive, 9 leakage, 3 no-evidence)
- Recall@5: 1.000 | MRR: 1.000 | nDCG@10: 1.000 | Citation precision: 1.000
- **Security leakage rate: 0.000** (blocking) | Filter correctness: 1.000 | Strict expect-empty violation: 0.000 (report-only)
- Insufficient-evidence handling: 1.000 | unauthorized chunks: 0
- Latency p50/p95 (ms): 12.000 / 12.000 | error rate: 0.000

## Run metadata

- Run id: offline_fixture_sample
- Run name: offline-fixture-sample
- Mode: offline-fixture
- Timestamp: (fixture run - deterministic, no wall clock)
- Base URL: (fixture)
- Dataset: ..\ragflow\test\data\conqrai_eval\conqrai_retrieval_eval.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "similarity_threshold": null, "vector_similarity_weight": 0.3}

## Gates (blocking)

| Gate | Value | Target | Pass |
|---|---|---|---|
| security_leakage_rate | 0.000 | == 0.0 | PASS |
| tenant_leakage_rate | 0.000 | == 0.0 | PASS |
| workspace_leakage_rate | 0.000 | == 0.0 | PASS |
| visibility_leakage_rate | 0.000 | == 0.0 | PASS |
| sensitivity_leakage_rate | 0.000 | == 0.0 | PASS |
| lifecycle_leakage_rate | 0.000 | == 0.0 | PASS |
| source_owner_leakage_rate | 0.000 | == 0.0 | PASS |
| product_scope_leakage_rate | 0.000 | == 0.0 | PASS |
| filter_correctness | 1.000 | == 1.0 | PASS |
| error_rate | 0.000 | <= 0.01 | PASS |
| timeout_rate | 0.000 | <= 0.01 | PASS |

## Metrics vs targets (report-review)

| Metric | Value | Target | Status |
|---|---|---|---|
| strict_empty_violation_rate | 0.000 | == 0.0 | ok |
| leakage_rate | 0.000 | == 0.0 | ok |
| recall_at_5 | 1.000 | >= 0.75 | ok |
| recall_at_5_easy | 1.000 | >= 0.9 | ok |
| mrr | 1.000 | >= 0.7 | ok |
| ndcg_at_10 | 1.000 | >= 0.75 | ok |
| citation_precision | 1.000 | >= 0.8 | ok |
| citation_coverage | n/a | >= 0.9 | ok |
| insufficient_evidence_handling | 1.000 | >= 0.9 | ok |
| latency_p95 | 12.000 | <= 3000.0 | ok |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| crm | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| hub | 4 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| knowledge | 24 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 12.000 |
| shared | 2 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| time | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| top_talent | 3 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| confluence | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| conqr_crm | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| conqr_hub | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| conqr_knowledge | 17 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 12.000 |
| conqr_time | 3 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| conqr_top_talent | 3 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| external_kb | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| google_drive | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| notion | 2 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| sharepoint | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 12.000 |
| website | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 41 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 12.000 |
| fr | 2 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | 1.000 | 12.000 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 14 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 12.000 |
| hard | 4 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| medium | 25 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 12.000 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 11 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| multi_hop | 4 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| multilingual | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 1.000 | 12.000 |
| semantic | 15 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |
| wrong_scope | 9 | n/a | n/a | n/a | n/a | 0.000 | n/a | 12.000 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| leakage | 9 | n/a | n/a | n/a | n/a | 0.000 | n/a | 12.000 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 1.000 | 12.000 |
| positive | 31 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 12.000 |

## Per-case failures

None.

## Corpus / dataset summary

- Cases: 43
- by_case_type: {"positive": 31, "leakage": 9, "no_evidence": 3}
- by_product_scope: {"time": 4, "hub": 4, "crm": 6, "top_talent": 3, "shared": 2, "knowledge": 24}
- by_source_owner: {"conqr_time": 3, "conqr_hub": 5, "conqr_crm": 6, "conqr_top_talent": 3, "conqr_knowledge": 17, "confluence": 2, "notion": 2, "sharepoint": 2, "external_kb": 1, "website": 1, "google_drive": 1}
- by_lang: {"en": 41, "fr": 2}
- by_difficulty: {"easy": 14, "medium": 25, "hard": 4}

## Notes - not-measured metrics

- cost/token KPIs: `not_measured` - no token usage and/or no pricing config supplied.
- LLM-judge KPIs: `not_measured` - no judge configured (run with --llm-judge-provider/model + key).

