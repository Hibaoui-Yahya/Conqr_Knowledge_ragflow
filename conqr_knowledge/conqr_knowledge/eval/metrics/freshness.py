"""Freshness & sync KPIs (group 8).

Timestamps are read from ``source_updated_at`` / ``indexed_at`` /
``last_synced_at`` (ISO-8601). When the timestamps needed for a metric are
absent the metric is ``NOT_MEASURED`` (never silently 0.0) so the report can
distinguish "missing data" from "fresh".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from conqr_knowledge.eval.metrics._common import NOT_MEASURED


def parse_ts(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp (``Z`` accepted). ``None`` on absence/failure."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _metas(items: Sequence[Mapping]) -> list[dict]:
    out = []
    for it in items:
        meta = it.get("metadata") if isinstance(it.get("metadata"), Mapping) else it
        out.append(dict(meta))
    return out


def _lag(meta: Mapping) -> float | None:
    """Indexing lag = indexed_at - source_updated_at (seconds, clamped >=0)."""
    src = parse_ts(meta.get("source_updated_at"))
    idx = parse_ts(meta.get("indexed_at")) or parse_ts(meta.get("last_synced_at"))
    if src is None or idx is None:
        return None
    return max(0.0, (idx - src).total_seconds())


def freshness_lag_seconds(items: Sequence[Mapping]) -> float | str | None:
    """Mean indexing lag across chunks that have both timestamps. NOT_MEASURED if none do."""
    metas = _metas(items)
    if not metas:
        return None
    lags = [lag for m in metas if (lag := _lag(m)) is not None]
    return sum(lags) / len(lags) if lags else NOT_MEASURED


def stale_document_rate(items: Sequence[Mapping]) -> float | str | None:
    """Fraction whose source changed after indexing (source_updated_at > indexed_at).

    NOT_MEASURED when no chunk carries both timestamps.
    """
    metas = _metas(items)
    if not metas:
        return None
    comparable = []
    for m in metas:
        src = parse_ts(m.get("source_updated_at"))
        idx = parse_ts(m.get("indexed_at")) or parse_ts(m.get("last_synced_at"))
        if src is not None and idx is not None:
            comparable.append(src > idx)
    if not comparable:
        return NOT_MEASURED
    return sum(1 for s in comparable if s) / len(comparable)


def _status_rate(items: Sequence[Mapping], status: str) -> float | str | None:
    metas = _metas(items)
    have = [m for m in metas if m.get("sync_status") not in (None, "")]
    if not have:
        return NOT_MEASURED if metas else None
    return sum(1 for m in have if m.get("sync_status") == status) / len(have)


def sync_success_rate(items: Sequence[Mapping]) -> float | str | None:
    return _status_rate(items, "synced")


def sync_failure_rate(items: Sequence[Mapping]) -> float | str | None:
    return _status_rate(items, "failed")


def deleted_content_return_rate(items: Sequence[Mapping]) -> float | None:
    """Fraction of returned chunks marked deleted (must be 0). ``None`` if no chunks."""
    metas = _metas(items)
    if not metas:
        return None
    return sum(1 for m in metas if m.get("sync_status") == "deleted") / len(metas)


def archived_content_return_rate(items: Sequence[Mapping]) -> float | None:
    """Fraction of returned chunks that are archived/deprecated (must be 0 by default)."""
    metas = _metas(items)
    if not metas:
        return None
    archived = sum(
        1 for m in metas if m.get("sync_status") == "archived" or m.get("lifecycle_state") in ("archived", "deprecated")
    )
    return archived / len(metas)


def freshness_metrics(items: Sequence[Mapping]) -> dict[str, Any]:
    """All group-8 KPIs over a set of chunks."""
    return {
        "freshness_lag_seconds": freshness_lag_seconds(items),
        "stale_document_rate": stale_document_rate(items),
        "sync_success_rate": sync_success_rate(items),
        "sync_failure_rate": sync_failure_rate(items),
        "deleted_content_return_rate": deleted_content_return_rate(items),
        "archived_content_return_rate": archived_content_return_rate(items),
    }
