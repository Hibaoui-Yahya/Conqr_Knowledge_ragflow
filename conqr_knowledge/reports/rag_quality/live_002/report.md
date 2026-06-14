# Conqr Knowledge - RAG Quality KPI Report

> **LIVE RUN** - metrics below were produced by a real Gateway run.

## Executive summary

- **Blocking gates:** FAIL (2 failing)
- Cases: 43 (31 positive, 9 leakage, 3 no-evidence)
- Recall@5: 0.737 | MRR: 0.452 | nDCG@10: 0.737 | Citation precision: 1.000
- Leakage rate: 0.111 | Filter correctness: 1.000 | Insufficient-evidence handling: 0.667
- Latency p50/p95 (ms): 2383.202 / 2788.789 | error rate: 0.000

## Run metadata

- Run id: live_002_thr035
- Run name: live_002_thr035
- Mode: live
- Timestamp: 2026-06-13T22:21:07.953007+00:00
- Base URL: http://localhost:9380
- Provider: 
- Chat model: 
- Embedding model: 
- Reranker: 
- Dataset: ../scripts/conqrai_eval.live.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "page_size": 10, "similarity_threshold": 0.35, "vector_similarity_weight": null, "reranker": null}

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
| recall_at_5 | 0.737 | >= 0.75 | below target |
| recall_at_5_easy | 0.833 | >= 0.9 | below target |
| mrr | 0.452 | >= 0.7 | below target |
| ndcg_at_10 | 0.737 | >= 0.75 | below target |
| citation_precision | 1.000 | >= 0.8 | ok |
| citation_coverage | n/a | >= 0.9 | ok |
| insufficient_evidence_handling | 0.667 | >= 0.9 | below target |
| latency_p95 | 2788.789 | <= 3000.0 | ok |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| crm | 6 | 0.500 | 0.250 | 1.000 | 1.000 | 0.000 | n/a | 2878.432 |
| hub | 4 | 1.000 | 0.250 | 1.000 | 1.000 | n/a | n/a | 3534.963 |
| knowledge | 24 | 0.733 | 0.733 | 1.000 | 1.000 | 0.167 | 0.667 | 2668.070 |
| shared | 2 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2177.308 |
| time | 4 | 1.000 | 0.333 | 1.000 | 1.000 | 0.000 | n/a | 2645.036 |
| top_talent | 3 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2538.249 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| confluence | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | n/a | 2553.374 |
| conqr_crm | 6 | 0.500 | 0.250 | 1.000 | 1.000 | 0.000 | n/a | 2878.432 |
| conqr_hub | 5 | 1.000 | 0.250 | 1.000 | 1.000 | 0.000 | n/a | 3479.669 |
| conqr_knowledge | 17 | 0.750 | 0.600 | 1.000 | 1.000 | 0.250 | 0.667 | 2655.280 |
| conqr_time | 3 | 1.000 | 0.333 | 1.000 | 1.000 | n/a | n/a | 2653.671 |
| conqr_top_talent | 3 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2538.249 |
| external_kb | 1 | 0.000 | 0.000 | n/a | 1.000 | n/a | n/a | 2322.155 |
| google_drive | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2533.663 |
| notion | 2 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2756.683 |
| sharepoint | 2 | 0.000 | 0.000 | n/a | 1.000 | 0.000 | n/a | 2189.443 |
| website | 1 | 1.000 | 1.000 | 1.000 | 1.000 | n/a | n/a | 2587.869 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 41 | 0.737 | 0.467 | 1.000 | 1.000 | 0.111 | 0.500 | 2801.883 |
| fr | 2 | n/a | 0.000 | n/a | 1.000 | n/a | 1.000 | 2346.645 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 14 | 0.833 | 0.455 | 1.000 | 1.000 | 0.000 | 0.000 | 2716.771 |
| hard | 4 | 0.500 | 0.250 | 1.000 | 1.000 | n/a | n/a | 2904.078 |
| medium | 25 | 0.727 | 0.500 | 1.000 | 1.000 | 0.143 | 1.000 | 2669.621 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 11 | 0.833 | 0.455 | 1.000 | 1.000 | n/a | n/a | 2736.412 |
| multi_hop | 4 | 0.500 | 0.250 | 1.000 | 1.000 | n/a | n/a | 2904.078 |
| multilingual | 1 | n/a | 0.000 | n/a | 1.000 | n/a | n/a | 2419.120 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.667 | 1333.850 |
| semantic | 15 | 0.727 | 0.533 | 1.000 | 1.000 | n/a | n/a | 2979.304 |
| wrong_scope | 9 | n/a | n/a | n/a | n/a | 0.111 | n/a | 1263.525 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| leakage | 9 | n/a | n/a | n/a | n/a | 0.111 | n/a | 1263.525 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.667 | 1333.850 |
| positive | 31 | 0.737 | 0.452 | 1.000 | 1.000 | n/a | n/a | 2875.260 |

## Per-case failures

| case_id | kind | reason | returned | question |
|---|---|---|---|---|
| case-001 | positive | no relevant chunk in top-k | 0 | Quelle est la procedure pour declarer des heures supplementa |
| case-002 | positive | no relevant chunk in top-k | 0 | Which public holidays are observed in 2026 for the France of |
| case-004 | positive | no relevant chunk in top-k | 0 | What is the onboarding checklist for a new backend engineer? |
| case-005 | positive | no relevant chunk in top-k | 0 | How is our release process defined from merge to production? |
| case-006 | positive | no relevant chunk in top-k | 0 | Where do I find the architecture decision record about the k |
| case-007 | positive | no relevant chunk in top-k | 0 | What were the lessons learned from the ACME account churn? |
| case-008 | positive | no relevant chunk in top-k | 0 | What is the discount approval workflow for deals over 20%? |
| case-010 | positive | no relevant chunk in top-k | 0 | What recurring objection patterns appear across lost deals t |
| case-011 | positive | no relevant chunk in top-k | 0 | What does the interview scorecard for a senior backend role  |
| case-012 | positive | no relevant chunk in top-k | 0 | What are the GDPR rules for candidate data retention? |
| case-013 | positive | no relevant chunk in top-k | 0 | What is the reference-check policy before extending an offer |
| case-014 | positive | no relevant chunk in top-k | 0 | What is our data sensitivity classification policy? |
| case-015 | positive | no relevant chunk in top-k | 0 | Who is allowed to access confidential customer notes? |
| case-022 | positive | no relevant chunk in top-k | 0 | Which tools is the support triage agent allowed to call? |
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

