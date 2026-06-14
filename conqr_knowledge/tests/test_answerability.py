"""Sprint 2.8 — post-retrieval answerability / insufficient-evidence layer."""

from conqr_knowledge.eval.answerability import (
    AnswerabilityConfig,
    entity_coverage,
    evidence_term_overlap,
    is_answerable,
    salient_terms,
)


def _chunk(content, sim=0.4):
    return {"id": "c", "content": content, "similarity": sim}


def test_salient_terms_drops_stopwords_and_product_noise():
    terms = salient_terms("How do I enable the quantum-encryption tier in Conqr Knowledge?")
    assert "quantum" in terms and "encryption" in terms and "tier" in terms
    # product noise + function words excluded
    assert "conqr" not in terms and "knowledge" not in terms and "the" not in terms


def test_evidence_overlap_and_entity_coverage():
    chunks = [_chunk("Up to five unused holiday days carry over and expire on March 31.")]
    assert evidence_term_overlap("how many carry-over holiday days expire", chunks) > 0.5
    assert entity_coverage(["March 31", "carry-over"], chunks) == 0.5  # only "March 31" present
    assert entity_coverage([], chunks) is None  # nothing expected -> N/A


def test_positive_question_is_answerable():
    chunks = [_chunk("Up to 5 unused holiday days carry into the next year and expire on March 31.")]
    v = is_answerable("How many carry-over holiday days are allowed and when do they expire?", chunks)
    assert v.answerable is True
    assert v.reason == "evidence_answers_question"


def test_semantically_near_but_unanswerable_is_refused():
    # The "quantum-encryption tier" probe matches the generic admin guide on
    # "Conqr Knowledge" alone, but none of the distinctive terms appear.
    chunks = [_chunk("The standalone admin guide covers KB creation, member roles, and retrieval settings in Conqr Knowledge.")]
    v = is_answerable("How do I enable the quantum-encryption tier in Conqr Knowledge?", chunks)
    assert v.answerable is False
    assert v.reason == "evidence_does_not_answer"


def test_no_chunks_is_unanswerable():
    v = is_answerable("anything at all", [])
    assert v.answerable is False and v.reason == "no_retrieved_chunks"


def test_entity_presence_keeps_case_answerable():
    # Distinctive question terms may be sparse, but matching the expected entities
    # is enough to consider the case answerable (no over-refusal).
    chunks = [_chunk("Candidate data is retained for a maximum of 24 months under GDPR.")]
    v = is_answerable(
        "retention",  # too short to yield distinctive terms
        chunks,
        expected_entities=["GDPR", "24 months"],
    )
    assert v.answerable is True


def test_similarity_floor_can_refuse():
    chunks = [_chunk("carry over holiday days expire March", sim=0.20)]
    cfg = AnswerabilityConfig(min_similarity=0.30)
    v = is_answerable("carry over holiday days expire", chunks, config=cfg)
    assert v.answerable is False and v.reason == "below_similarity_floor"


def test_llm_judge_override_and_fallback():
    chunks = [_chunk("irrelevant content")]
    # judge says answerable -> overrides heuristic refusal
    assert is_answerable("quantum tier enable", chunks, llm_judge=lambda q, c: True).answerable is True
    # a throwing judge falls back to the heuristic (refuse here)
    def boom(q, c):
        raise RuntimeError("judge down")

    assert is_answerable("quantum tier enable", chunks, llm_judge=boom).answerable is False
