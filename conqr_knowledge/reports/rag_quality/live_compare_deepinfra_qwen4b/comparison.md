## Reranker comparison (no reranker vs DeepInfra)

- Reranker: provider=`deepinfra` model=`Qwen/Qwen3-Reranker-4B` | cases reranked (used)=19 | fallback=0

| Metric | No reranker | With reranker | Delta |
|---|---|---|---|
| Recall@5 | 0.842 | 0.842 | +0.000 |
| MRR | 0.842 | 0.842 | +0.000 |
| nDCG@10 | 0.842 | 0.842 | +0.000 |
| Citation precision | 0.861 | 0.861 | +0.000 |
| Insufficient-evidence handling | 1.000 | 1.000 | +0.000 |
| security_leakage_rate | 0.000 | 0.000 | +0.000 |
| filter_correctness | 1.000 | 1.000 | +0.000 |
| Latency p50 (ms) | 2051.507 | 2224.682 | +173.175 |
| Latency p95 (ms) | 3362.471 | 3663.996 | +301.525 |
| Reranker latency p50 (ms) | — | 0.000 | |
| Reranker latency p95 (ms) | — | 0.000 | |
| Reranker total cost | — | 0.000 | |
| Reranker avg cost/case | — | 0.000 | |
| Reranker total input tokens | — | 2402 | |
| Reranker fallback rate | — | 0.000 | |
| Reranker timeouts / cache hits | — | 0 / 19 | |

