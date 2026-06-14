"""Section 14 — Markdown / JSON / CSV report rendering."""

import json

from conqr_knowledge.eval.dataset import CaseView
from conqr_knowledge.eval.report import build_json, fmt, render_csv, render_markdown
from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.scorer import aggregate_full, score_case_full
from conqr_knowledge.gateway.models import Citation


def _results():
    pos = CaseView(
        raw={
            "question": "what is the holiday policy",
            "relevant_chunk_ids": ["k1"],
            "metadata": {
                "case_type": "positive",
                "product_scope": "knowledge",
                "source_owner": "conqr_knowledge",
                "lang": "en",
                "difficulty": "easy",
                "expected_tenant": "tenant_demo",
                "lifecycle_state": "published",
                "query_type": "exact",
            },
        },
        index=0,
    )
    leak = CaseView(
        raw={
            "question": "leak",
            "relevant_chunk_ids": [],
            "metadata": {
                "case_type": "leakage",
                "expect_empty": True,
                "leakage_dimension": "tenant",
                "expected_tenant": "tenant_demo",
                "query_filters": {"tenant_id": "tenant_demo"},
            },
        },
        index=1,
    )
    hit = {
        "id": "k1",
        "document_id": "doc_k1",
        "similarity": 0.9,
        "content": "holiday policy",
        "metadata": {"tenant_id": "tenant_demo", "lifecycle_state": "published", "source_owner": "conqr_knowledge"},
    }
    return [
        score_case_full(pos, [hit], [Citation(chunk_id="k1", document_id="doc_k1")], latency_ms=12),
        score_case_full(leak, [], [], latency_ms=4),
    ]


def test_fmt_helper():
    assert fmt(None) == "n/a"
    assert fmt(NOT_MEASURED) == "not measured"
    assert fmt(0.12345) == "0.123"
    assert fmt(True) == "yes"


def test_markdown_offline_banner_and_sections():
    results = _results()
    summary = aggregate_full(results)
    md = render_markdown(
        summary,
        run_meta={"mode": "offline-fixture", "run_id": "t"},
        dataset_summary={"n_cases": 2, "by_case_type": {"positive": 1, "leakage": 1}},
        per_case=results,
    )
    assert "OFFLINE FIXTURE - NOT LIVE" in md
    assert "## Executive summary" in md
    assert "## Gates (blocking)" in md
    assert "## Metrics vs targets" in md
    assert "## Breakdown by product_scope" in md
    assert "## Per-case failures" in md
    assert "## Notes - not-measured metrics" in md


def test_markdown_live_banner():
    summary = aggregate_full(_results())
    md = render_markdown(summary, run_meta={"mode": "live"})
    assert "LIVE RUN" in md


def test_build_json_structure_and_strips_internal():
    results = _results()
    summary = aggregate_full(results)
    j = build_json(summary, results, run_meta={"mode": "offline-fixture"})
    assert set(j) >= {"run_metadata", "gates", "blocking_pass", "aggregate", "breakdowns", "per_case"}
    assert len(j["per_case"]) == 2
    # internal _chunks must never be serialised
    assert all("_chunks" not in row for row in j["per_case"])
    assert j["blocking_pass"] is True
    # round-trips as JSON
    json.dumps(j, default=str)


def test_csv_one_row_per_case_with_header():
    results = _results()
    csv_text = render_csv(results)
    lines = [ln for ln in csv_text.splitlines() if ln.strip()]
    assert len(lines) == 1 + len(results)  # header + rows
    assert lines[0].startswith("case_id,")
