"""Performance KPIs (group 9).

Latency percentiles, split gateway/ragflow timings when available, plus error
and timeout rates. ``percentile`` is the canonical implementation re-exported by
``scorer`` for backward compatibility.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def percentile(values: Sequence[float], p: float) -> float | None:
    """Linear-interpolation percentile (p in [0, 100]). ``None`` for an empty list."""
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (p / 100.0)
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return s[int(k)]
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def latency_percentiles(latencies: Sequence[float]) -> dict[str, float | None]:
    """p50/p90/p95/p99 (ms) over the supplied per-case latencies."""
    return {
        "latency_p50": percentile(latencies, 50),
        "latency_p90": percentile(latencies, 90),
        "latency_p95": percentile(latencies, 95),
        "latency_p99": percentile(latencies, 99),
    }


def _present(records: Sequence[Mapping], key: str) -> list[float]:
    return [float(r[key]) for r in records if r.get(key) is not None]


def error_rate(records: Sequence[Mapping]) -> float | None:
    """Fraction of cases that errored (``error`` truthy). ``None`` for no cases."""
    if not records:
        return None
    return sum(1 for r in records if r.get("error")) / len(records)


def timeout_rate(records: Sequence[Mapping]) -> float | None:
    """Fraction of cases that timed out (``timeout`` truthy). ``None`` for no cases."""
    if not records:
        return None
    return sum(1 for r in records if r.get("timeout")) / len(records)


def performance_metrics(records: Sequence[Mapping], total_runtime_seconds: float | None = None) -> dict:
    """All group-9 KPIs. ``records`` carry per-case latency_ms / gateway_time_ms /
    ragflow_time_ms / error / timeout."""
    latencies = _present(records, "latency_ms")
    gateway = _present(records, "gateway_time_ms")
    ragflow = _present(records, "ragflow_time_ms")
    out: dict = {
        **latency_percentiles(latencies),
        "gateway_time_ms_p50": percentile(gateway, 50) if gateway else None,
        "ragflow_time_ms_p50": percentile(ragflow, 50) if ragflow else None,
        "error_rate": error_rate(records),
        "timeout_rate": timeout_rate(records),
        "evaluation_total_runtime_seconds": total_runtime_seconds,
        "n_cases": len(records),
    }
    return out
