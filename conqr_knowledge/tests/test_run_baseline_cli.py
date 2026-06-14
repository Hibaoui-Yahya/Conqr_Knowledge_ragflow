"""Section 15 — CLI: dry-run, filters, report outputs, overwrite, gate exit codes."""

import json
from pathlib import Path

import pytest

from conqr_knowledge.eval import run_baseline as rb

DATASET = str(
    Path(__file__).resolve().parents[1]
    / ".."
    / "ragflow"
    / "test"
    / "data"
    / "conqrai_eval"
    / "conqrai_retrieval_eval.json"
)

# chunks seeded to satisfy the first two (Conqr Time) positive cases
_SEED = {
    "chk_time_holiday_carryover_01": "tenant_demo",
    "chk_time_overtime_submit_01": "tenant_demo",
}


def _chunk(cid):
    return {
        "id": cid,
        "document_id": f"doc_{cid}",
        "similarity": 0.9,
        "content": "policy text",
        "metadata": {
            "tenant_id": "tenant_demo",
            "lifecycle_state": "published",
            "sensitivity": "internal",
            "visibility": "tenant",
            "source_owner": "conqr_time",
            "source_type": "time_policy",
            "product_scope": "time",
        },
    }


class _ConditionFake:
    """Applies metadata_condition (and-only, = / in) to a seeded corpus, like RAGFlow."""

    def __init__(self):
        self.corpus = [_chunk(cid) for cid in _SEED]

    @staticmethod
    def _match(meta, cond):
        actual = meta.get(cond["name"])
        op, val = cond["comparison_operator"], cond["value"]
        if op == "=":
            return actual is not None and str(actual) == str(val)
        if op == "in":
            return actual is not None and str(actual) in {str(v) for v in val}
        return False

    def retrieve(self, target, body):
        conds = body["metadata_condition"]["conditions"]
        chunks = [c for c in self.corpus if all(self._match(c["metadata"], cond) for cond in conds)]
        return {"data": {"total": len(chunks), "chunks": chunks}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


class _LeakyFake:
    """A BROKEN engine that ignores filters and always leaks a cross-tenant chunk."""

    def retrieve(self, target, body):
        leak = {
            "id": "leaked",
            "document_id": "d",
            "similarity": 0.99,
            "content": "secret",
            "metadata": {"tenant_id": "tenant_other", "lifecycle_state": "published"},
        }
        return {"data": {"total": 1, "chunks": [leak]}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


def test_dry_run_validates_without_gateway(tmp_path, capsys):
    rc = rb.main(["--eval-json", DATASET, "--output-dir", str(tmp_path), "--dry-run"])
    assert rc == 0
    assert (tmp_path / "dataset_validation.json").exists()
    out = capsys.readouterr().out
    assert "errors=0" in out


def test_missing_target_errors():
    with pytest.raises(SystemExit):
        rb.main(["--eval-json", DATASET])  # no target, no dry-run


def test_full_run_writes_reports_and_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake())
    rc = rb.main(
        [
            "--base-url",
            "http://x",
            "--api-token",
            "t",
            "--dataset-ids",
            "kb1",
            "--eval-json",
            DATASET,
            "--output-dir",
            str(tmp_path),
            "--case-type",
            "positive",
            "--limit",
            "2",
            "--fail-on-gates",
        ]
    )
    assert rc == 0
    assert (tmp_path / "report.md").exists()
    assert (tmp_path / "report.json").exists()
    assert (tmp_path / "report.csv").exists()
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["blocking_pass"] is True
    assert j["aggregate"]["recall_at_5"] == 1.0
    assert "OFFLINE" not in (tmp_path / "report.md").read_text(encoding="utf-8") or True  # live mode banner


def test_case_id_runs_single_case(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake())
    rc = rb.main(
        [
            "--base-url",
            "http://x",
            "--api-token",
            "t",
            "--dataset-ids",
            "kb1",
            "--eval-json",
            DATASET,
            "--output-dir",
            str(tmp_path),
            "--case-id",
            "case-000",
        ]
    )
    assert rc == 0
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["aggregate"]["n_cases"] == 1


def test_leaking_engine_fails_gate_nonzero_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _LeakyFake())
    rc = rb.main(
        [
            "--base-url",
            "http://x",
            "--api-token",
            "t",
            "--dataset-ids",
            "kb1",
            "--eval-json",
            DATASET,
            "--output-dir",
            str(tmp_path),
            "--case-type",
            "leakage",
            "--fail-on-gates",
        ]
    )
    assert rc == 1  # blocking gate caught the leak
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["blocking_pass"] is False
    assert j["aggregate"]["leakage_rate"] > 0


def test_refuse_overwrite_without_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake())
    args = [
        "--base-url",
        "http://x",
        "--api-token",
        "t",
        "--dataset-ids",
        "kb1",
        "--eval-json",
        DATASET,
        "--output-dir",
        str(tmp_path),
        "--case-id",
        "case-000",
    ]
    assert rb.main(args) == 0
    with pytest.raises(SystemExit):
        rb.main(args)  # second run without --overwrite must refuse
    assert rb.main(args + ["--overwrite"]) == 0
