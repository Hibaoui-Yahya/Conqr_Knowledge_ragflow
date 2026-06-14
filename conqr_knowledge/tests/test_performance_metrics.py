"""Group 9 — performance KPIs (latency percentiles, error/timeout rates)."""

import math

from conqr_knowledge.eval.metrics import performance as perf


def test_percentile_interpolation():
    assert perf.percentile([10], 50) == 10
    assert perf.percentile([10, 20, 30, 40], 50) == 25.0
    assert math.isclose(perf.percentile([1, 2, 3, 4], 95), 3.85)
    assert perf.percentile([], 50) is None


def test_latency_percentiles_p50_p95():
    lat = list(range(1, 101))  # 1..100 ms
    pct = perf.latency_percentiles(lat)
    assert pct["latency_p50"] == 50.5
    assert pct["latency_p95"] >= pct["latency_p90"] >= pct["latency_p50"]
    assert pct["latency_p99"] >= pct["latency_p95"]


def test_error_and_timeout_rates_count_failures():
    records = [
        {"latency_ms": 10, "error": False, "timeout": False},
        {"latency_ms": 20, "error": True, "timeout": False},
        {"latency_ms": 30, "error": True, "timeout": True},
        {"latency_ms": 40},
    ]
    assert perf.error_rate(records) == 0.5
    assert perf.timeout_rate(records) == 0.25
    assert perf.error_rate([]) is None


def test_performance_metrics_bundle_split_timings():
    records = [
        {"latency_ms": 10, "gateway_time_ms": 8, "ragflow_time_ms": 5},
        {"latency_ms": 30, "gateway_time_ms": 25, "ragflow_time_ms": 18},
    ]
    out = perf.performance_metrics(records, total_runtime_seconds=1.25)
    assert out["latency_p50"] == 20.0
    assert out["gateway_time_ms_p50"] is not None
    assert out["ragflow_time_ms_p50"] is not None
    assert out["evaluation_total_runtime_seconds"] == 1.25
    assert out["error_rate"] == 0.0


def test_missing_split_timings_are_none():
    out = perf.performance_metrics([{"latency_ms": 10}], total_runtime_seconds=0.1)
    assert out["gateway_time_ms_p50"] is None
    assert out["ragflow_time_ms_p50"] is None
