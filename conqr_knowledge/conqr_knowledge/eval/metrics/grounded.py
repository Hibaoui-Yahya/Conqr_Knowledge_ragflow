"""Grounded-answer KPIs (group 4).

Two modes:

* **Heuristic / offline** — deterministic, no model required. Implemented here.
* **LLM judge** — faithfulness / groundedness / relevance / correctness /
  hallucination-risk / instruction-following. Optional; delegated to
  :mod:`conqr_knowledge.eval.llm_judge`. When no judge is configured every judge
  metric is reported as ``NOT_MEASURED`` (never invented).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from conqr_knowledge.eval.metrics._common import NOT_MEASURED
from conqr_knowledge.eval.metrics.citation import answer_has_citation

# Refusal markers in the two dataset languages (en, fr). Matched case-insensitively.
_REFUSAL_PATTERNS = (
    "no relevant information",
    "no relevant info",
    "i don't have",
    "i do not have",
    "cannot find",
    "can't find",
    "couldn't find",
    "not enough information",
    "insufficient information",
    "unable to answer",
    "i'm sorry",
    "sorry,",
    "aucune information",
    "pas d'information",
    "je ne peux pas",
    "impossible de",
    "désolé",
    "aucun document",
    "aucune politique",
)

# Cheap language fingerprints (token presence). Good enough to flag en/fr drift.
_FR_MARKERS = {
    "le",
    "la",
    "les",
    "des",
    "une",
    "un",
    "est",
    "pour",
    "avec",
    "dans",
    "sur",
    "aucune",
    "aucun",
    "politique",
    "vous",
    "votre",
    "nos",
    "notre",
    "ne",
    "pas",
    "procédure",
    "conges",
    "congés",
    "entreprise",
    "documents",
    "voyage",
}
_EN_MARKERS = {
    "the",
    "and",
    "is",
    "are",
    "for",
    "with",
    "this",
    "that",
    "you",
    "your",
    "our",
    "policy",
    "procedure",
    "company",
    "document",
    "there",
    "of",
    "to",
}

_TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ']+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def answer_length_tokens(answer: str | None) -> int:
    """Whitespace/punctuation token count of the answer (0 when absent)."""
    return len(_tokens(answer)) if answer else 0


def answer_is_refusal(answer: str | None) -> bool:
    """True if the answer text looks like a refusal / "no evidence" response."""
    if not answer:
        return True
    low = answer.lower()
    return any(p in low for p in _REFUSAL_PATTERNS)


def answer_uses_retrieved_context(answer: str | None, chunks: Sequence[Mapping], threshold: float = 0.15) -> bool:
    """Heuristic: does the answer share enough content tokens with the retrieved chunks?

    Token-overlap (answer tokens that also occur in the concatenated chunk text)
    over answer tokens, compared to ``threshold``. False for an empty answer or
    when nothing was retrieved.
    """
    if not answer or not chunks:
        return False
    ans = [t for t in _tokens(answer) if len(t) > 3]
    if not ans:
        return False
    ctx = set()
    for ch in chunks:
        ctx.update(_tokens(ch.get("content") or ""))
    overlap = sum(1 for t in ans if t in ctx) / len(ans)
    return overlap >= threshold


def answer_contains_forbidden_content(answer: str | None, forbidden: Sequence[str]) -> bool:
    """True if any forbidden substring appears in the answer (case-insensitive)."""
    if not answer or not forbidden:
        return False
    low = answer.lower()
    return any(term and term.lower() in low for term in forbidden)


def answer_refuses_when_expected(answer: str | None, expected_refusal: bool) -> bool | None:
    """``None`` when refusal is not expected; else True iff the answer refused."""
    if not expected_refusal:
        return None
    return answer_is_refusal(answer)


def answer_empty_when_expected(answer: str | None, expect_empty: bool) -> bool | None:
    """``None`` when emptiness is not expected; else True iff the answer is empty/refusal."""
    if not expect_empty:
        return None
    return answer_is_refusal(answer)


def detect_language(text: str | None) -> str | None:
    """Lightweight en/fr detector. ``None`` when undecidable (too little signal)."""
    if not text:
        return None
    toks = set(_tokens(text))
    fr = len(toks & _FR_MARKERS)
    en = len(toks & _EN_MARKERS)
    if fr == 0 and en == 0:
        return None
    if fr == en:
        return None
    return "fr" if fr > en else "en"


def answer_language_match(answer: str | None, expected_lang: str | None) -> bool | None:
    """``None`` if no expected language / no answer / undecidable; else detected == expected."""
    if not answer or not expected_lang:
        return None
    detected = detect_language(answer)
    if detected is None:
        return None
    return detected == expected_lang


def heuristic_answer_metrics(
    answer: str | None,
    chunks: Sequence[Mapping],
    citations: Sequence[Any],
    *,
    expected_refusal: bool = False,
    expect_empty: bool = False,
    forbidden: Sequence[str] | None = None,
    expected_lang: str | None = None,
) -> dict[str, Any]:
    """All offline/heuristic group-4A KPIs for one case."""
    return {
        "answer_has_citation": answer_has_citation(answer, citations),
        "answer_uses_retrieved_context": answer_uses_retrieved_context(answer, chunks),
        "answer_contains_forbidden_content": answer_contains_forbidden_content(answer, forbidden or []),
        "answer_refuses_when_expected": answer_refuses_when_expected(answer, expected_refusal),
        "answer_empty_when_expected": answer_empty_when_expected(answer, expect_empty),
        "answer_length_tokens": answer_length_tokens(answer),
        "answer_language_match": answer_language_match(answer, expected_lang),
    }


JUDGE_METRICS = (
    "faithfulness",
    "groundedness",
    "answer_relevance",
    "answer_correctness",
    "hallucination_risk",
    "instruction_following",
)


def not_measured_judge_metrics() -> dict[str, str]:
    """The group-4B judge metrics, all marked NOT_MEASURED (no judge configured)."""
    return {m: NOT_MEASURED for m in JUDGE_METRICS}
