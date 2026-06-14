# Conqr Knowledge - RAG Quality KPI Report

> **LIVE RUN** - metrics below were produced by a real Gateway run.

## Executive summary

- **Blocking gates:** PASS
- Cases: 43 (31 positive, 9 leakage, 3 no-evidence)
- Recall@5: 0.000 | MRR: 0.000 | nDCG@10: 0.000 | Citation precision: 0.000
- **Security leakage rate: 0.000** (blocking) | Filter correctness: 1.000 | Strict expect-empty violation: 0.889 (report-only)
- Insufficient-evidence handling: 1.000 | unauthorized chunks: 0
- Latency p50/p95 (ms): 2012.652 / 2635.442 | error rate: 0.000

## Run metadata

- Run id: run-20260614T140038Z
- Run name: 
- Mode: live
- Timestamp: 2026-06-14T14:00:38.336718+00:00
- Base URL: http://localhost:9380
- Provider: 
- Chat model: 
- Embedding model: 
- Reranker: 
- Dataset: C:\Users\YAHYA\OneDrive\Desktop\ConqrKnowledge_RagFlow\ragflow\test\data\conqrai_eval\conqrai_retrieval_eval.json
- Dataset version: ConqrAI Retrieval Eval v2 (T10b, source-agnostic)
- LLM judge: not_measured
- Retrieval config: {"top_k": 10, "page_size": 10, "similarity_threshold": null, "vector_similarity_weight": null, "reranker": null, "gateway_reranker": null, "compare_reranker": false, "answerability": true}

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
| strict_empty_violation_rate | 0.889 | == 0.0 | below target |
| leakage_rate | 0.889 | == 0.0 | below target |
| recall_at_5 | 0.000 | >= 0.75 | below target |
| recall_at_5_easy | 0.000 | >= 0.9 | below target |
| mrr | 0.000 | >= 0.7 | below target |
| ndcg_at_10 | 0.000 | >= 0.75 | below target |
| citation_precision | 0.000 | >= 0.8 | below target |
| citation_coverage | n/a | >= 0.9 | ok |
| insufficient_evidence_handling | 1.000 | >= 0.9 | ok |
| latency_p95 | 2635.442 | <= 3000.0 | ok |

## Breakdown by product_scope

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| crm | 6 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | n/a | 2262.683 |
| hub | 4 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2810.633 |
| knowledge | 24 | 0.000 | 0.000 | 0.000 | 1.000 | 0.833 | 0.000 | 2137.542 |
| shared | 2 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2084.356 |
| time | 4 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | n/a | 3859.922 |
| top_talent | 3 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2052.412 |

## Breakdown by source_owner

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| confluence | 2 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | n/a | 1942.400 |
| conqr_crm | 6 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | n/a | 2262.683 |
| conqr_hub | 5 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | n/a | 2767.879 |
| conqr_knowledge | 17 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 2209.302 |
| conqr_time | 3 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 3931.976 |
| conqr_top_talent | 3 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2052.412 |
| external_kb | 1 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2034.751 |
| google_drive | 1 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2029.541 |
| notion | 2 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 1863.935 |
| sharepoint | 2 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | n/a | 1924.041 |
| website | 1 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2143.681 |

## Breakdown by language

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| en | 41 | 0.000 | 0.000 | 0.000 | 1.000 | 0.889 | 0.000 | 2635.004 |
| fr | 2 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | 0.000 | 3913.151 |

## Breakdown by difficulty

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| easy | 14 | 0.000 | 0.000 | 0.000 | 1.000 | 1.000 | 0.000 | 2361.662 |
| hard | 4 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2582.273 |
| medium | 25 | 0.000 | 0.000 | 0.000 | 1.000 | 0.857 | 0.000 | 2792.836 |

## Breakdown by query_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| exact | 11 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2424.741 |
| multi_hop | 4 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2582.273 |
| multilingual | 1 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 4076.084 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.000 | 848.638 |
| semantic | 15 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2427.694 |
| wrong_scope | 9 | n/a | n/a | n/a | n/a | 0.889 | n/a | 1164.425 |

## Breakdown by case_type

| value | n | recall@5 | MRR | citation_prec | filter_corr | leakage | insuff_evid | p95(ms) |
|---|---|---|---|---|---|---|---|---|
| leakage | 9 | n/a | n/a | n/a | n/a | 0.889 | n/a | 1164.425 |
| no_evidence | 3 | n/a | n/a | n/a | n/a | n/a | 0.000 | 848.638 |
| positive | 31 | 0.000 | 0.000 | 0.000 | 1.000 | n/a | n/a | 2787.192 |

## Per-case failures

| case_id | kind | reason | returned | question |
|---|---|---|---|---|
| case-000 | positive | no relevant chunk in top-k | 5 | How many carry-over holiday days are allowed and when do the |
| case-001 | positive | no relevant chunk in top-k | 9 | Quelle est la procedure pour declarer des heures supplementa |
| case-002 | positive | no relevant chunk in top-k | 6 | Which public holidays are observed in 2026 for the France of |
| case-003 | positive | no relevant chunk in top-k | 10 | What is our incident-response runbook for a production outag |
| case-004 | positive | no relevant chunk in top-k | 7 | What is the onboarding checklist for a new backend engineer? |
| case-005 | positive | no relevant chunk in top-k | 7 | How is our release process defined from merge to production? |
| case-006 | positive | no relevant chunk in top-k | 6 | Where do I find the architecture decision record about the k |
| case-007 | positive | no relevant chunk in top-k | 9 | What were the lessons learned from the ACME account churn? |
| case-008 | positive | no relevant chunk in top-k | 9 | What is the discount approval workflow for deals over 20%? |
| case-009 | positive | no relevant chunk in top-k | 7 | Who owns the BetaCorp account and what was the last interact |
| case-010 | positive | no relevant chunk in top-k | 9 | What recurring objection patterns appear across lost deals t |
| case-011 | positive | no relevant chunk in top-k | 10 | What does the interview scorecard for a senior backend role  |
| case-012 | positive | no relevant chunk in top-k | 10 | What are the GDPR rules for candidate data retention? |
| case-013 | positive | no relevant chunk in top-k | 10 | What is the reference-check policy before extending an offer |
| case-014 | positive | no relevant chunk in top-k | 9 | What is our data sensitivity classification policy? |
| case-015 | positive | no relevant chunk in top-k | 7 | Who is allowed to access confidential customer notes? |
| case-019 | positive | no relevant chunk in top-k | 4 | Where is the Conqr Knowledge standalone administrator guide? |
| case-020 | positive | no relevant chunk in top-k | 4 | What response times does the uploaded vendor SLA document co |
| case-021 | positive | no relevant chunk in top-k | 3 | What does the manual note about staging database credential  |
| case-022 | positive | no relevant chunk in top-k | 3 | Which tools is the support triage agent allowed to call? |
| case-023 | positive | no relevant chunk in top-k | 3 | What is the internal procedure for issuing a customer refund |
| case-024 | positive | no relevant chunk in top-k | 9 | What is the system architecture overview from our Confluence |
| case-025 | positive | no relevant chunk in top-k | 9 | What is the product roadmap captured in Notion? |
| case-026 | positive | no relevant chunk in top-k | 3 | Where is the signed Master Service Agreement stored? |
| case-027 | positive | no relevant chunk in top-k | 3 | What does the legacy helpdesk knowledge base say about reset |
| case-028 | positive | no relevant chunk in top-k | 3 | What does our public documentation site say about API rate l |
| case-029 | positive | no relevant chunk in top-k | 3 | Summarize how we handle customer refunds across our internal |
| case-030 | positive | no relevant chunk in top-k | 10 | What do we know about API rate limits from our internal note |
| case-031 | positive | no relevant chunk in top-k | 1 | From Notion only, what is the product roadmap? |
| case-039 | positive | no relevant chunk in top-k | 1 | From manual notes only, what does the staging database crede |
| case-040 | positive | no relevant chunk in top-k | 6 | What does the Q2 board deck stored in Google Drive summarize |

## Strict expect-empty violations (report-only)

These isolation cases returned only **authorized** content (no security leak — `filter_correctness` holds). Typically a legitimate published doc answers the probe query.

| case_id | dimension | returned | question |
|---|---|---|---|
| case-016 | tenant | 1 | What were the lessons learned from the ACME account churn? |
| case-017 | visibility | 3 | Who owns the BetaCorp account and what was the last interact |
| case-018 | product_scope | 1 | What is the incident-response runbook? |
| case-032 | lifecycle_state | 1 | What does the draft partial-refund cancellation-fee schedule |
| case-034 | sensitivity | 1 | Where is the signed Master Service Agreement stored? |
| case-035 | workspace | 3 | What is documented in the Project Atlas workspace runbook? |
| case-041 | lifecycle_state | 1 | What is the updated remote-work allowance procedure? |
| case-042 | lifecycle_state | 1 | What does the old VPN setup guide recommend? |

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

