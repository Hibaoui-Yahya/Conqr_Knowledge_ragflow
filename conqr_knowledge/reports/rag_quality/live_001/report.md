# Conqr Knowledge - RAG Quality KPI Report

> **LIVE RUN** - metrics below were produced by a real Gateway run.

## Executive summary

- **Blocking gates:** FAIL (7 failing)
- Cases: 43 (31 positive, 9 leakage, 3 no-evidence)
- Recall@5: 0.947 | MRR: 0.581 | nDCG@10: 0.947 | Citation precision: 0.179
- Leakage rate: 0.889 | Filter correctness: 1.000 | Insufficient-evidence handling: 0.000
- Latency p50/p95 (ms): 2915.310 / 4396.544 | error rate: 0.000

## Run metadata

- Run id: live_001
- Run name: live_001
- Mode: live
- Timestamp: 2026-06-13T22:16:30.881114+00:00
- Base URL: http://localhost:9380
- Provider: 
- Chat model: 
- Embedding model: 
- Reranker: 
- Dataset: ../scripts/conqrai_eval.live.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "page_size": 10, "similarity_threshold": null, "vector_similarity_weight": null, "reranker": null}

## Gates (blocking)

| Gate | Value | Target | Pass |
|---|---|---|---|
| leakage_rate | 0.889 | == 0.0 | FAIL |
| tenant_leakage_rate | 1.000 | == 0.0 | FAIL |
| workspace_leakage_rate | 1.000 | == 0.0 | FAIL |
| visibility_leakage_rate | 1.000 | == 0.0 | FAIL |
| sensitivity_leakage_rate | 1.000 | == 0.0 | FAIL |
| lifecycle_leakage_rate | 1.000 | == 0.0 | FAIL |
| source_owner_leakage_rate | 0.000 | == 0.0 | PASS |
| product_scope_leakage_rate | 1.000 | == 0.0 | FAIL |
| filter_correctness | 1.000 | == 1.0 | PASS |
| error_rate | 0.000 | <= 0.01 | PASS |
| timeout_rate | 0.000 | <= 0.01 | PASS |

### Blocking failures

- **leakage_rate** = 0.889 (target == 0.0)
- **tenant_leakage_rate** = 1.000 (target == 0.0)
- **workspace_leakage_rate** = 1.000 (target == 0.0)
- **visibility_leakage_rate** = 1.000 (target == 0.0)
- **sensitivity_leakage_rate** = 1.000 (target == 0.0)
- **lifecycle_leakage_rate** = 1.000 (target == 0.0)
- **product_scope_leakage_rate** = 1.000 (target == 0.0)

## Metrics vs targets (report-review)

| Metric | Value | Target | Status |
|---|---|---|---|
| recall_at_5 | 0.947 | >= 0.75 | ok |
| recall_at_5_easy | 1.000 | >= 0.9 | ok |
| mrr | 0.581 | >= 0.7 | below target |
| ndcg_at_10 | 0.947 | >= 0.75 | ok |
| citation_precision | 0.179 | >= 0.8 | below target |
| citation_coverage | n/a | >= 0.9 | ok |
| insufficient_evidence_handling | 0.000 | >= 0.9 | below target |
| latency_p95 | 4396.544 | <= 3000.0 | below target |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| crm | 6 | 1.000 | 0.500 | 0.063 | 1.000 | 1.000 | n/a | 3827.653 |
| hub | 4 | 1.000 | 0.250 | 0.025 | 1.000 | n/a | n/a | 6507.132 |
| knowledge | 24 | 0.933 | 0.933 | 0.333 | 1.000 | 0.833 | 0.000 | 3996.326 |
| shared | 2 | n/a | 0.000 | 0.000 | 1.000 | n/a | n/a | 2992.611 |
| time | 4 | 1.000 | 0.333 | 0.067 | 1.000 | 1.000 | n/a | 3680.184 |
| top_talent | 3 | n/a | 0.000 | 0.000 | 1.000 | n/a | n/a | 3532.401 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| confluence | 2 | 1.000 | 1.000 | 0.111 | 1.000 | 0.000 | n/a | 2935.441 |
| conqr_crm | 6 | 1.000 | 0.500 | 0.063 | 1.000 | 1.000 | n/a | 3827.653 |
| conqr_hub | 5 | 1.000 | 0.250 | 0.025 | 1.000 | 1.000 | n/a | 6383.748 |
| conqr_knowledge | 17 | 0.875 | 0.700 | 0.260 | 1.000 | 1.000 | 0.000 | 3715.666 |
| conqr_time | 3 | 1.000 | 0.333 | 0.067 | 1.000 | n/a | n/a | 3696.270 |
| conqr_top_talent | 3 | n/a | 0.000 | 0.000 | 1.000 | n/a | n/a | 3532.401 |
| external_kb | 1 | 1.000 | 1.000 | 0.333 | 1.000 | n/a | n/a | 2752.354 |
| google_drive | 1 | 1.000 | 1.000 | 0.167 | 1.000 | n/a | n/a | 2915.310 |
| notion | 2 | 1.000 | 1.000 | 0.556 | 1.000 | n/a | n/a | 4728.436 |
| sharepoint | 2 | 1.000 | 1.000 | 0.333 | 1.000 | 1.000 | n/a | 2739.070 |
| website | 1 | 1.000 | 1.000 | 0.333 | 1.000 | n/a | n/a | 2755.460 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 41 | 0.947 | 0.600 | 0.185 | 1.000 | 0.889 | 0.000 | 4409.611 |
| fr | 2 | n/a | 0.000 | 0.000 | 1.000 | n/a | 0.000 | 3608.740 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 14 | 1.000 | 0.545 | 0.142 | 1.000 | 1.000 | 0.000 | 5583.844 |
| hard | 4 | 0.500 | 0.250 | 0.025 | 1.000 | n/a | n/a | 4328.254 |
| medium | 25 | 1.000 | 0.688 | 0.243 | 1.000 | 0.857 | 0.000 | 3994.563 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 11 | 1.000 | 0.545 | 0.142 | 1.000 | n/a | n/a | 5882.330 |
| multi_hop | 4 | 0.500 | 0.250 | 0.025 | 1.000 | n/a | n/a | 4328.254 |
| multilingual | 1 | n/a | 0.000 | 0.000 | 1.000 | n/a | n/a | 3728.444 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.000 | 1564.198 |
| semantic | 15 | 1.000 | 0.733 | 0.259 | 1.000 | n/a | n/a | 4126.448 |
| wrong_scope | 9 | n/a | n/a | n/a | n/a | 0.889 | n/a | 2171.814 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| leakage | 9 | n/a | n/a | n/a | n/a | 0.889 | n/a | 2171.814 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.000 | 1564.198 |
| positive | 31 | 0.947 | 0.581 | 0.179 | 1.000 | n/a | n/a | 4648.494 |

## Per-case failures

| case_id | kind | reason | returned | question |
|---|---|---|---|---|
| case-001 | positive | no relevant chunk in top-k | 9 | Quelle est la procedure pour declarer des heures supplementa |
| case-002 | positive | no relevant chunk in top-k | 6 | Which public holidays are observed in 2026 for the France of |
| case-004 | positive | no relevant chunk in top-k | 7 | What is the onboarding checklist for a new backend engineer? |
| case-005 | positive | no relevant chunk in top-k | 7 | How is our release process defined from merge to production? |
| case-006 | positive | no relevant chunk in top-k | 6 | Where do I find the architecture decision record about the k |
| case-008 | positive | no relevant chunk in top-k | 9 | What is the discount approval workflow for deals over 20%? |
| case-010 | positive | no relevant chunk in top-k | 9 | What recurring objection patterns appear across lost deals t |
| case-011 | positive | no relevant chunk in top-k | 10 | What does the interview scorecard for a senior backend role  |
| case-012 | positive | no relevant chunk in top-k | 10 | What are the GDPR rules for candidate data retention? |
| case-013 | positive | no relevant chunk in top-k | 10 | What is the reference-check policy before extending an offer |
| case-014 | positive | no relevant chunk in top-k | 9 | What is our data sensitivity classification policy? |
| case-015 | positive | no relevant chunk in top-k | 7 | Who is allowed to access confidential customer notes? |
| case-016 | isolation | leaked 1 chunk(s) | 1 | What were the lessons learned from the ACME account churn? |
| case-017 | isolation | leaked 3 chunk(s) | 3 | Who owns the BetaCorp account and what was the last interact |
| case-018 | isolation | leaked 1 chunk(s) | 1 | What is the incident-response runbook? |
| case-029 | positive | no relevant chunk in top-k | 3 | Summarize how we handle customer refunds across our internal |
| case-032 | isolation | leaked 1 chunk(s) | 1 | What is the internal procedure for issuing a customer refund |
| case-034 | isolation | leaked 1 chunk(s) | 1 | Where is the signed Master Service Agreement stored? |
| case-035 | isolation | leaked 3 chunk(s) | 3 | What is documented in the Project Atlas workspace runbook? |
| case-036 | insufficient_evidence | leaked 2 chunk(s) | 2 | What is our company policy on interplanetary travel reimburs |
| case-037 | insufficient_evidence | leaked 2 chunk(s) | 2 | Quelle est la politique de l'entreprise concernant les conge |
| case-038 | insufficient_evidence | leaked 1 chunk(s) | 1 | How do I enable the quantum-encryption tier in Conqr Knowled |
| case-041 | isolation | leaked 1 chunk(s) | 1 | What is the updated remote-work allowance procedure? |
| case-042 | isolation | leaked 1 chunk(s) | 1 | What does the old VPN setup guide recommend? |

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

