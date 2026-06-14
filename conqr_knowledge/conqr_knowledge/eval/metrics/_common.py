"""Shared sentinels/helpers for the metric modules."""

from __future__ import annotations

from collections.abc import Sequence

# Marker for a metric that genuinely could not be measured (no data, no judge,
# no pricing). Distinct from a real 0.0 and from ``None`` (= not applicable to a
# given case). The report must surface these instead of inventing a value.
NOT_MEASURED = "not_measured"


def mean_or_none(values: Sequence[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None
