"""Group 8 — freshness & sync KPIs (missing data -> not_measured, never 0)."""

from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.metrics import freshness as fr


def _chunk(meta):
    return {"id": "c", "metadata": meta}


def test_freshness_lag_measured_and_not_measured():
    fresh = _chunk({"source_updated_at": "2026-06-01T00:00:00Z", "indexed_at": "2026-06-01T01:00:00Z"})
    assert fr.freshness_lag_seconds([fresh]) == 3600.0
    # no timestamps -> NOT_MEASURED (not 0.0)
    assert fr.freshness_lag_seconds([_chunk({"source_owner": "x"})]) == NOT_MEASURED
    assert fr.freshness_lag_seconds([]) is None


def test_stale_document_rate():
    stale = _chunk({"source_updated_at": "2026-06-02T00:00:00Z", "indexed_at": "2026-06-01T00:00:00Z"})
    current = _chunk({"source_updated_at": "2026-06-01T00:00:00Z", "indexed_at": "2026-06-02T00:00:00Z"})
    assert fr.stale_document_rate([stale, current]) == 0.5
    assert fr.stale_document_rate([_chunk({})]) == NOT_MEASURED


def test_sync_rates():
    chunks = [_chunk({"sync_status": "synced"}), _chunk({"sync_status": "failed"}), _chunk({"sync_status": "synced"})]
    assert round(fr.sync_success_rate(chunks), 4) == round(2 / 3, 4)
    assert round(fr.sync_failure_rate(chunks), 4) == round(1 / 3, 4)
    assert fr.sync_success_rate([_chunk({})]) == NOT_MEASURED


def test_deleted_and_archived_return_rates():
    chunks = [
        _chunk({"sync_status": "deleted"}),
        _chunk({"lifecycle_state": "archived"}),
        _chunk({"lifecycle_state": "published"}),
    ]
    assert round(fr.deleted_content_return_rate(chunks), 4) == round(1 / 3, 4)
    assert round(fr.archived_content_return_rate(chunks), 4) == round(1 / 3, 4)  # one archived chunk
    assert fr.deleted_content_return_rate([]) is None


def test_bundle_does_not_crash_on_empty_meta():
    out = fr.freshness_metrics([_chunk({})])
    assert out["freshness_lag_seconds"] == NOT_MEASURED
    assert out["deleted_content_return_rate"] == 0.0
