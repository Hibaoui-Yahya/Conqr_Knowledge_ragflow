"""Group 1 — retrieval ranking KPIs, with known examples and edge cases."""

import math

from conqr_knowledge.eval.metrics import retrieval as r


def test_recall_precision_hit_miss():
    retrieved = ["a", "b", "c", "d"]
    relevant = ["b", "d", "z"]
    assert r.recall_at_k(retrieved, relevant, 4) == 2 / 3
    assert r.recall_at_k(retrieved, relevant, 1) == 0.0
    assert r.precision_at_k(retrieved, relevant, 4) == 0.5
    assert r.hit_rate_at_k(retrieved, relevant, 2) == 1.0  # b at rank 2
    assert r.hit_rate_at_k(["x", "y"], relevant, 5) == 0.0
    assert r.miss_rate_at_k(["x", "y"], relevant, 5) == 1.0


def test_mrr_first_rank_mean_rank():
    assert r.mrr(["a", "b", "c"], ["b"]) == 0.5
    assert r.first_relevant_rank(["a", "b", "c"], ["c"]) == 3
    assert r.first_relevant_rank(["a"], ["z"]) is None
    assert r.mrr(["a"], ["z"]) == 0.0  # relevant exists but not retrieved -> 0.0
    assert r.mrr(["a", "b"], []) is None  # no ground truth -> not applicable (like recall/ndcg)
    assert r.mean_rank(["a", "b", "c"], ["a", "c"]) == 2.0  # ranks 1 and 3
    assert r.mean_rank(["a"], ["z"]) is None


def test_map_at_k_multiple_relevant():
    # relevant at ranks 1 and 3 -> AP = (1/1 + 2/3) / 2
    assert math.isclose(r.map_at_k(["a", "x", "b"], ["a", "b"], 3), (1.0 + 2 / 3) / 2)
    assert r.map_at_k(["a", "b"], ["a", "b"], 3) == 1.0  # perfect
    assert r.map_at_k(["x"], ["a"], 3) == 0.0


def test_ndcg_binary_and_graded():
    # binary: relevant {b} in [a,b,c] -> 1/log2(3)
    assert math.isclose(r.ndcg_at_k(["a", "b", "c"], ["b"], 3), 1.0 / math.log2(3))
    assert math.isclose(r.ndcg_at_k(["a", "b"], ["a", "b"], 3), 1.0)
    # graded: gains drive both DCG and the ideal ordering
    gains = {"a": 3.0, "b": 1.0}
    val = r.ndcg_at_k(["b", "a"], [], 2, gains=gains)
    assert 0.0 < val < 1.0


def test_empty_inputs_no_divzero():
    assert r.recall_at_k([], ["a"], 5) == 0.0
    assert r.recall_at_k(["a"], [], 5) is None  # no relevant -> N/A
    assert r.precision_at_k([], ["a"], 5) is None
    assert r.hit_rate_at_k(["a"], [], 5) is None
    assert r.map_at_k(["a"], [], 5) is None
    assert r.ndcg_at_k(["a"], [], 5) is None
    assert r.ndcg_at_k([], ["a"], 5) == 0.0


def test_ranking_metrics_bundle_keys():
    out = r.ranking_metrics(["a", "b"], ["b"])
    for k in (1, 3, 5, 10):
        assert f"recall_at_{k}" in out and f"ndcg_at_{k}" in out and f"map_at_{k}" in out
    assert out["mrr"] == 0.5 and out["first_relevant_rank"] == 2
