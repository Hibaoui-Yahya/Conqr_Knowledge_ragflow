"""Group 3 — citation quality KPIs."""

from conqr_knowledge.eval.metrics import citation as cit
from conqr_knowledge.gateway.models import Citation


def _c(chunk_id, **kw):
    return Citation(chunk_id=chunk_id, document_id=f"doc_{chunk_id}", **kw)


def test_precision_recall_f1_with_objects_and_dicts():
    cites = [_c("a"), _c("b")]
    assert cit.citation_precision(cites, ["a"]) == 0.5
    assert cit.citation_recall(cites, ["a", "z"]) == 0.5
    # dict citations also work
    assert cit.citation_precision([{"chunk_id": "a"}], ["a"]) == 1.0
    assert cit.citation_f1([_c("a")], ["a"]) == 1.0


def test_no_answer_or_no_citations_do_not_crash():
    assert cit.citation_precision([], ["a"]) is None
    assert cit.citation_recall([], []) is None
    assert cit.answer_has_citation(None, [_c("a")]) is False
    assert cit.answer_has_citation("answer", []) is False
    assert cit.answer_has_citation("answer", [_c("a")]) is True


def test_required_pass_gate():
    # not required -> not applicable
    assert cit.citation_required_pass(False, []) is None
    # required but no citation -> fails
    assert cit.citation_required_pass(True, []) is False
    # required, valid citation that was retrieved -> passes
    assert cit.citation_required_pass(True, [_c("a")], retrieved_ids=["a"]) is True
    # required, citation not among retrieved -> not valid
    assert cit.citation_required_pass(True, [_c("ghost")], retrieved_ids=["a"]) is False


def test_source_accuracy():
    cites = [_c("a", source_owner="notion"), _c("b", source_owner="confluence")]
    assert cit.citation_source_accuracy(cites, {"source_owner": ["notion"]}) == 0.5
    assert cit.citation_source_accuracy(cites, {"source_owner": ["notion", "confluence"]}) == 1.0
    assert cit.citation_source_accuracy(cites, None) is None
    assert cit.citation_source_accuracy([], {"source_owner": "notion"}) is None


def test_coverage_and_uncited_aggregates():
    # (has_answer, n_citations) per case
    per_case = [(True, 2), (True, 0), (False, 0)]
    assert cit.citation_coverage(per_case) == 0.5  # 1 of 2 answered cases cited
    assert cit.uncited_answer_rate(per_case) == 0.5
    assert cit.citation_coverage([(False, 0)]) is None  # nothing answered
