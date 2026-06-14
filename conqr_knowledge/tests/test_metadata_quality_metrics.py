"""Group 7 — metadata quality KPIs (reuse the conqr_knowledge.metadata taxonomy)."""

from conqr_knowledge.eval.metrics import metadata_quality as mq


def _chunk(meta):
    return {"id": "c", "metadata": meta}


COMPLETE = {
    "tenant_id": "t1",
    "workspace_id": "ws1",
    "product_scope": "knowledge",
    "source_owner": "conqr_knowledge",
    "source_type": "knowledge_doc",
    "created_by": "u1",
    "lifecycle_state": "published",
    "version": 2,
    "content_hash": "h1",
}


def test_required_fields_come_from_schema():
    assert "tenant_id" in mq.REQUIRED_FIELDS and "created_by" in mq.REQUIRED_FIELDS


def test_completeness_and_missing_count():
    full = [_chunk(COMPLETE)]
    assert mq.metadata_completeness(full) == 1.0
    assert mq.missing_required_metadata_count(full) == 0
    partial = [_chunk({"tenant_id": "t1"})]  # 1 of 6 required present
    assert mq.metadata_completeness(partial) == 1 / len(mq.REQUIRED_FIELDS)
    assert mq.missing_required_metadata_count(partial) == len(mq.REQUIRED_FIELDS) - 1
    assert mq.metadata_completeness([]) is None


def test_enum_and_validity():
    good = [_chunk(COMPLETE)]
    assert mq.enum_validity_rate(good) == 1.0
    assert mq.metadata_validity_rate(good) == 1.0
    bad = [_chunk({**COMPLETE, "lifecycle_state": "bogus"})]
    assert mq.enum_validity_rate(bad) < 1.0
    assert mq.metadata_validity_rate(bad) == 0.0


def test_unknown_keys_flagged():
    chunks = [_chunk({**COMPLETE, "weird_key": 1})]
    assert mq.unknown_metadata_key_count(chunks) == 1
    # last_synced_at is an accepted alias and is NOT flagged
    assert mq.unknown_metadata_key_count([_chunk({"last_synced_at": "2026-01-01T00:00:00Z"})]) == 0


def test_source_url_coverage_external_only():
    external_with = _chunk({"source_owner": "confluence", "source_url": "https://x/y"})
    external_without = _chunk({"source_owner": "notion"})
    native = _chunk({"source_owner": "conqr_knowledge"})
    assert mq.source_url_coverage([external_with, external_without]) == 0.5
    assert mq.source_url_coverage([native]) is None  # no external chunks -> N/A


def test_coverages_and_bundle():
    chunks = [_chunk(COMPLETE), _chunk({"tenant_id": "t1"})]
    assert mq.content_hash_coverage(chunks) == 0.5
    assert mq.version_coverage(chunks) == 0.5
    assert mq.lifecycle_state_coverage(chunks) == 0.5
    out = mq.metadata_quality_metrics([_chunk(COMPLETE)])
    assert out["metadata_completeness"] == 1.0 and out["unknown_metadata_key_count"] == 0


def test_works_on_bare_metadata_dicts():
    assert mq.metadata_completeness([COMPLETE]) == 1.0  # not wrapped in {"metadata": ...}
