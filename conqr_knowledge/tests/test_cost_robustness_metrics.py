"""Groups 10 & 11 — cost/token KPIs (no fake pricing) and robustness breakdown."""

from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.metrics import robustness as rob
from conqr_knowledge.eval.metrics.cost import PricingConfig, cost_metrics


def test_cost_not_measured_without_usage_or_pricing():
    out = cost_metrics([{"latency_ms": 10}], pricing=None)
    assert out["prompt_tokens"] == NOT_MEASURED
    assert out["total_tokens"] == NOT_MEASURED
    assert out["estimated_cost"] == NOT_MEASURED
    assert out["cost_per_case"] == NOT_MEASURED


def test_tokens_measured_but_cost_needs_pricing():
    records = [{"prompt_tokens": 1000, "completion_tokens": 500}, {"prompt_tokens": 2000, "completion_tokens": 0}]
    out = cost_metrics(records, pricing=None)
    assert out["prompt_tokens"] == 3000
    assert out["completion_tokens"] == 500
    assert out["total_tokens"] == 3500
    assert out["estimated_cost"] == NOT_MEASURED  # no pricing -> no invented cost


def test_cost_with_explicit_pricing_config():
    pricing = PricingConfig.from_mapping({"prompt_per_1k": 1.0, "completion_per_1k": 2.0, "currency": "USD"})
    records = [{"prompt_tokens": 1000, "completion_tokens": 500}]
    out = cost_metrics(records, pricing=pricing, n_successful_answers=1)
    assert out["estimated_cost"] == 1.0 * 1 + 2.0 * 0.5  # 2.0
    assert out["cost_per_case"] == 2.0
    assert out["cost_per_successful_answer"] == 2.0
    assert out["currency"] == "USD"
    assert PricingConfig.from_mapping(None) is None


def test_robustness_by_query_type():
    records = [
        {"query_type": "wrong_scope", "passed": True},
        {"query_type": "wrong_scope", "passed": False},
        {"query_type": "no_evidence", "passed": True},
        {"query_type": "multilingual", "lang": "fr", "passed": True},
        {"query_type": "exact", "lang": "en", "passed": True},
    ]
    m = rob.robustness_metrics(records)
    assert m["wrong_scope_query_handling"] == 0.5
    assert m["low_similarity_query_handling"] == 1.0  # no_evidence maps here
    assert m["multilingual_query_success"] == 1.0
    assert m["empty_query_handling"] is None  # no empty-type cases
    bd = rob.by_query_type(records)
    assert bd["wrong_scope"]["n"] == 2 and bd["wrong_scope"]["pass_rate"] == 0.5
