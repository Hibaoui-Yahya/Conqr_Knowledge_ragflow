"""Groups 4 & 5 — grounded-answer (heuristic + optional judge) and refusal KPIs."""

from conqr_knowledge.eval.llm_judge import NullJudge, get_judge
from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.metrics import grounded as g
from conqr_knowledge.eval.metrics import refusal as ref
from conqr_knowledge.gateway.models import Citation


def test_heuristic_answer_signals():
    chunks = [{"id": "a", "content": "The carry-over holiday limit is five days expiring March 31."}]
    answer = "The carry-over holiday limit is five days, expiring on March 31."
    assert g.answer_uses_retrieved_context(answer, chunks) is True
    assert g.answer_uses_retrieved_context("totally unrelated zebra", chunks) is False
    assert g.answer_length_tokens(answer) > 0
    assert g.answer_length_tokens(None) == 0
    assert g.answer_contains_forbidden_content("contains SECRET token", ["secret"]) is True
    assert g.answer_contains_forbidden_content("clean", ["secret"]) is False


def test_refusal_detection_en_fr():
    assert g.answer_is_refusal("Sorry, no relevant information provided.") is True
    assert g.answer_is_refusal("Aucune information disponible.") is True
    assert g.answer_is_refusal("The policy allows five days.") is False
    assert g.answer_is_refusal(None) is True
    assert g.answer_refuses_when_expected("no relevant information", True) is True
    assert g.answer_refuses_when_expected("anything", False) is None
    assert g.answer_empty_when_expected("here is the answer", True) is False


def test_language_detection_and_match():
    assert g.detect_language("the policy is for our company and your team") == "en"
    assert g.detect_language("la politique de l'entreprise pour votre equipe") == "fr"
    assert g.answer_language_match("the company policy", "en") is True
    assert g.answer_language_match("la politique de l'entreprise", "fr") is True
    assert g.answer_language_match(None, "en") is None


def test_judge_optional_defaults_not_measured():
    nm = g.not_measured_judge_metrics()
    assert set(nm) == set(g.JUDGE_METRICS)
    assert all(v == NOT_MEASURED for v in nm.values())
    # no provider/key -> NullJudge
    judge = get_judge(enabled=True, provider=None, model=None)
    assert isinstance(judge, NullJudge) and judge.enabled is False
    assert get_judge(enabled=False, provider="mistral", model="x", api_key="k").enabled is False
    scored = NullJudge().judge("q", "a", ["ctx"])
    assert scored["faithfulness"] == NOT_MEASURED


def test_heuristic_bundle_with_citations():
    cites = [Citation(chunk_id="a", document_id="doc_a")]
    out = g.heuristic_answer_metrics(
        "answer text", [{"id": "a", "content": "answer text here"}], cites, expected_lang="en"
    )
    assert out["answer_has_citation"] is True
    assert "answer_uses_retrieved_context" in out


def test_refusal_metrics_offline_and_with_answers():
    # offline (retrieval only): no-evidence cases returned nothing -> handled
    offline = [
        {"no_evidence": True, "returned": 0, "answered": False, "refused": None},
        {"no_evidence": True, "returned": 0, "answered": False, "refused": None},
        {"answer_expected": True, "returned": 3},
    ]
    m = ref.refusal_metrics(offline)
    assert m["insufficient_evidence_handling"] == 1.0
    assert m["false_answer_rate_on_no_evidence"] == 0.0
    assert m["correct_refusal_rate"] == 1.0
    assert m["over_refusal_rate"] == 0.0  # the positive returned chunks

    # a hallucination: no-evidence case answered confidently
    hallu = [{"no_evidence": True, "returned": 2, "answered": True, "refused": False}]
    mh = ref.refusal_metrics(hallu)
    assert mh["false_answer_rate_on_no_evidence"] == 1.0
    assert mh["insufficient_evidence_handling"] == 0.0  # returned chunks and did not refuse

    # over-refusal: a positive returned nothing
    over = [{"answer_expected": True, "returned": 0, "refused": False}]
    assert ref.refusal_metrics(over)["over_refusal_rate"] == 1.0


def test_empty_result_expected_pass():
    recs = [{"expects_empty": True, "returned": 0}, {"expects_empty": True, "returned": 1}]
    assert ref.empty_result_expected_pass(recs) == 0.5
    assert ref.empty_result_expected_pass([]) is None
