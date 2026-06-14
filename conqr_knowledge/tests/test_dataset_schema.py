"""Section 16 — additive dataset schema, CaseView accessors, validation (no regressions)."""

from pathlib import Path

from conqr_knowledge.eval.dataset import CaseView, iter_views, load_dataset, validate_dataset

REAL = (
    Path(__file__).resolve().parents[1]
    / ".."
    / "ragflow"
    / "test"
    / "data"
    / "conqrai_eval"
    / "conqrai_retrieval_eval.json"
)


def test_existing_43_cases_validate_clean():
    cases = load_dataset(REAL)
    assert len(cases) == 43
    issues = validate_dataset(cases)
    assert [i for i in issues if i["severity"] == "error"] == []


def test_caseview_reads_new_fields_from_metadata_and_toplevel():
    raw = {
        "question": "q",
        "case_id": "my-case",
        "relevant_chunk_ids": ["c1"],
        "graded_relevance": {"c1": 3.0},
        "metadata": {
            "case_type": "positive",
            "product_scope": "knowledge",
            "lang": "fr",
            "difficulty": "hard",
            "query_type": "multi_hop",
            "requires_citation": True,
            "expected_entities": ["ACME"],
            "expected_source_owners": ["confluence"],
            "expected_refusal": False,
        },
    }
    v = CaseView(raw=raw, index=3)
    assert v.case_id == "my-case"
    assert v.query_type == "multi_hop"
    assert v.requires_citation is True
    assert v.expected_entities == ["ACME"]
    assert v.graded_relevance == {"c1": 3.0}
    assert v.kind == "positive"
    assert v.case_type == "positive"


def test_caseview_classification():
    leak = CaseView(raw={"question": "q", "metadata": {"case_type": "leakage", "expect_empty": True}}, index=0)
    assert leak.kind == "isolation" and leak.case_type == "leakage"
    ne = CaseView(
        raw={
            "question": "q",
            "metadata": {"case_type": "leakage", "expect_empty": True, "negative_kind": "insufficient_evidence"},
        },
        index=0,
    )
    assert ne.kind == "insufficient_evidence" and ne.case_type == "no_evidence"
    assert ne.expected_refusal is True  # no-evidence implies refusal expected


def test_default_case_id_uses_index():
    v = CaseView(raw={"question": "q", "metadata": {}}, index=7)
    assert v.case_id == "case-007"


def test_validation_flags_bad_taxonomy_and_unknown_query_type():
    cases = [
        {"question": "ok", "metadata": {"product_scope": "not_a_scope"}},
        {"question": "ok", "metadata": {"query_type": "weird"}},
        {"question": "", "metadata": {}},
    ]
    issues = validate_dataset(cases)
    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]
    assert any(i["field"] == "product_scope" for i in errors)
    assert any(i["field"] == "question" for i in errors)
    assert any(i["field"] == "query_type" for i in warnings)


def test_case_type_breakdown_counts():
    cases = load_dataset(REAL)
    kinds = [v.case_type for v in iter_views(cases)]
    assert kinds.count("positive") == 31
    assert kinds.count("leakage") == 9
    assert kinds.count("no_evidence") == 3
