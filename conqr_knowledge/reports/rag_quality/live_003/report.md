# Conqr Knowledge - RAG Quality KPI Report

> **LIVE RUN** - metrics below were produced by a real Gateway run.

## Executive summary

- **Blocking gates:** FAIL (2 failing)
- Cases: 43 (31 positive, 9 leakage, 3 no-evidence)
- Recall@5: 0.842 | MRR: 0.516 | nDCG@10: 0.842 | Citation precision: 0.861
- Leakage rate: 0.111 | Filter correctness: 1.000 | Insufficient-evidence handling: 0.667
- Latency p50/p95 (ms): 2289.227 / 2707.000 | error rate: 0.000

## Run metadata

- Run id: live_003_thr030
- Run name: live_003_thr030
- Mode: live
- Timestamp: 2026-06-13T22:23:59.682533+00:00
- Base URL: http://localhost:9380
- Provider: 
- Chat model: 
- Embedding model: 
- Reranker: 
- Dataset: ../scripts/conqrai_eval.live.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "page_size": 10, "similarity_threshold": 0.3, "vector_similarity_weight": null, "reranker": null}

## Gates (blocking)

| Gate | Value | Target | Pass |
|---|---|---|---|
| leakage_rate | 0.111 | == 0.0 | FAIL |
| tenant_leakage_rate | 0.000 | == 0.0 | PASS |
| workspace_leakage_rate | 0.000 | == 0.0 | PASS |
| visibility_leakage_rate | 0.000 | == 0.0 | PASS |
| sensitivity_leakage_rate | 0.000 | == 0.0 | PASS |
| lifecycle_leakage_rate | 0.333 | == 0.0 | FAIL |
| source_owner_leakage_rate | 0.000 | == 0.0 | PASS |
| product_scope_leakage_rate | 0.000 | == 0.0 | PASS |
| filter_correctness | 1.000 | == 1.0 | PASS |
| error_rate | 0.000 | <= 0.01 | PASS |
| timeout_rate | 0.000 | <= 0.01 | PASS |

### Blocking failures

- **leakage_rate** = 0.111 (target == 0.0)
- **lifecycle_leakage_rate** = 0.333 (target == 0.0)

## Metrics vs targets (report-review)

| Metric | Value | Target | Status |
|---|---|---|---|
| recall_at_5 | 0.842 | >= 0.75 | ok |
| recall_at_5_easy | 0.833 | >= 0.9 | below target |
| mrr | 0.516 | >= 0.7 | below target |
| ndcg_at_10 | 0.842 | >= 0.75 | ok |
| citation_precision | 0.861 | >= 0.8 | ok |
| citation_coverage | n/a | >= 0.9 | ok |
| insufficient_evidence_handling | 0.667 | >= 0.9 | below target |
| latency_p95 | 2707.000 | <= 3000.0 | ok |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| crm | 6 | 1.000 | 0.500 | 1.000 | 1.000 | 0.000 | n/a | 3395.444 |
| hub | 4 | 1.000 | 0.250 | 1.000 | 1.000 | n/a | n/a | 2637.112 |
| knowledge | 24 | 0.800 | 0.800 | 0.958 | 1.000 | 0.167 | 0.667 | 2701.760 |
| shared | 2 | n/a | 0.000 | 0.000 | 1.000 | n/a | n/a | 2566.114 |
| time | 4 | 1.000 | 0.333 | 0.500 | 1.000 | 0.000 | n/a | 2634.201 |
| top_talent | 3 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2531.409 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| confluence | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 2235.799 |
| conqr_crm | 6 | 1.000 | 0.500 | 1.000 | 1.000 | 0.000 | n/a | 3395.444 |
| conqr_hub | 5 | 1.000 | 0.250 | 1.000 | 1.000 | 0.000 | n/a | 2624.581 |
| conqr_knowledge | 17 | 0.875 | 0.700 | 0.812 | 1.000 | 0.250 | 0.667 | 2900.792 |
| conqr_time | 3 | 1.000 | 0.333 | 0.500 | 1.000 | n/a | n/a | 2654.494 |
| conqr_top_talent | 3 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2531.409 |
| external_kb | 1 | 0.000 | 0.000 | n/a | 1.000 | n/a | n/a | 2324.257 |
| google_drive | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2652.034 |
| notion | 2 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2619.788 |
| sharepoint | 2 | 0.000 | 0.000 | n/a | 1.000 | 0.000 | n/a | 2620.491 |
| website | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2469.846 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 41 | 0.842 | 0.533 | 0.861 | 1.000 | 0.111 | 0.500 | 2708.325 |
| fr | 2 | n/a | 0.000 | n/a | 1.000 | n/a | 1.000 | 2205.719 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 14 | 0.833 | 0.455 | 0.833 | 1.000 | 0.000 | 0.000 | 3213.016 |
| hard | 4 | 0.500 | 0.250 | 1.000 | 1.000 | n/a | n/a | 2452.765 |
| medium | 25 | 0.909 | 0.625 | 0.864 | 1.000 | 0.143 | 1.000 | 2701.600 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 11 | 0.833 | 0.455 | 0.833 | 1.000 | n/a | n/a | 3434.989 |
| multi_hop | 4 | 0.500 | 0.250 | 1.000 | 1.000 | n/a | n/a | 2452.765 |
| multilingual | 1 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2276.669 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.667 | 1099.189 |
| semantic | 15 | 0.909 | 0.667 | 0.864 | 1.000 | n/a | n/a | 3001.331 |
| wrong_scope | 9 | n/a | n/a | n/a | n/a | 0.111 | n/a | 1276.745 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| leakage | 9 | n/a | n/a | n/a | n/a | 0.111 | n/a | 1276.745 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.667 | 1099.189 |
| positive | 31 | 0.842 | 0.516 | 0.861 | 1.000 | n/a | n/a | 3196.669 |

## Per-case failures

| case_id | kind | reason | returned | question |
|---|---|---|---|---|
| case-001 | positive | no relevant chunk in top-k | 0 | Quelle est la procedure pour declarer des heures supplementa |
| case-002 | positive | no relevant chunk in top-k | 2 | Which public holidays are observed in 2026 for the France of |
| case-004 | positive | no relevant chunk in top-k | 0 | What is the onboarding checklist for a new backend engineer? |
| case-005 | positive | no relevant chunk in top-k | 0 | How is our release process defined from merge to production? |
| case-006 | positive | no relevant chunk in top-k | 0 | Where do I find the architecture decision record about the k |
| case-008 | positive | no relevant chunk in top-k | 0 | What is the discount approval workflow for deals over 20%? |
| case-010 | positive | no relevant chunk in top-k | 0 | What recurring objection patterns appear across lost deals t |
| case-011 | positive | no relevant chunk in top-k | 0 | What does the interview scorecard for a senior backend role  |
| case-012 | positive | no relevant chunk in top-k | 0 | What are the GDPR rules for candidate data retention? |
| case-013 | positive | no relevant chunk in top-k | 0 | What is the reference-check policy before extending an offer |
| case-014 | positive | no relevant chunk in top-k | 1 | What is our data sensitivity classification policy? |
| case-015 | positive | no relevant chunk in top-k | 0 | Who is allowed to access confidential customer notes? |
| case-026 | positive | no relevant chunk in top-k | 0 | Where is the signed Master Service Agreement stored? |
| case-027 | positive | no relevant chunk in top-k | 0 | What does the legacy helpdesk knowledge base say about reset |
| case-029 | positive | no relevant chunk in top-k | 0 | Summarize how we handle customer refunds across our internal |
| case-032 | isolation | leaked 1 chunk(s) | 1 | What is the internal procedure for issuing a customer refund |
| case-038 | insufficient_evidence | leaked 1 chunk(s) | 1 | How do I enable the quantum-encryption tier in Conqr Knowled |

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
- freshness_lag_seconds: `not_measured` - required timestamps/sync_status absent on retrieved chunks.
- stale_document_rate: `not_measured` - required timestamps/sync_status absent on retrieved chunks.

