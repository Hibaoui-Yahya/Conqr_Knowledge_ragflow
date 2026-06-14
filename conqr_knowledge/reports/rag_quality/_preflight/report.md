# Conqr Knowledge - RAG Quality KPI Report

> **LIVE RUN** - metrics below were produced by a real Gateway run.

## Executive summary

- **Blocking gates:** PASS
- Cases: 1 (1 positive, 0 leakage, 0 no-evidence)
- Recall@5: 1.000 | MRR: 1.000 | nDCG@10: 1.000 | Citation precision: 1.000
- **Security leakage rate: 0.000** (blocking) | Filter correctness: 1.000 | Strict expect-empty violation: 0.000 (report-only)
- Insufficient-evidence handling: n/a | unauthorized chunks: 0
- Latency p50/p95 (ms): 4924.265 / 4924.265 | error rate: 0.000

## Run metadata

- Run id: run-20260614T125945Z
- Run name: 
- Mode: live
- Timestamp: 2026-06-14T12:59:45.404503+00:00
- Base URL: http://localhost:9380
- Provider: 
- Chat model: 
- Embedding model: 
- Reranker: 
- Dataset: scripts/conqrai_eval.live.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "page_size": 10, "similarity_threshold": 0.3, "vector_similarity_weight": 0.3, "reranker": null, "gateway_reranker": null, "compare_reranker": false, "answerability": true}

## Gates (blocking)

| Gate | Value | Target | Pass |
|---|---|---|---|
| security_leakage_rate | 0.000 | == 0.0 | PASS |
| tenant_leakage_rate | n/a | == 0.0 | PASS |
| workspace_leakage_rate | n/a | == 0.0 | PASS |
| visibility_leakage_rate | n/a | == 0.0 | PASS |
| sensitivity_leakage_rate | n/a | == 0.0 | PASS |
| lifecycle_leakage_rate | n/a | == 0.0 | PASS |
| source_owner_leakage_rate | n/a | == 0.0 | PASS |
| product_scope_leakage_rate | n/a | == 0.0 | PASS |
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
| insufficient_evidence_handling | n/a | >= 0.9 | ok |
| latency_p95 | 4924.265 | <= 3000.0 | below target |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| time | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| conqr_time | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| positive | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 4924.265 |

## Per-case failures

None.

## Corpus / dataset summary

- Cases: 1
- by_case_type: {"positive": 1}
- by_product_scope: {"time": 1}
- by_source_owner: {"conqr_time": 1}
- by_lang: {"en": 1}
- by_difficulty: {"easy": 1}

## Notes - not-measured metrics

- cost/token KPIs: `not_measured` - no token usage and/or no pricing config supplied.
- LLM-judge KPIs: `not_measured` - no judge configured (run with --llm-judge-provider/model + key).
- freshness_lag_seconds: `not_measured` - required timestamps/sync_status absent on retrieved chunks.
- stale_document_rate: `not_measured` - required timestamps/sync_status absent on retrieved chunks.

