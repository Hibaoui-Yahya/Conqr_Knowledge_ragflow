"""Post-retrieval answerability check (Sprint 2.8).

Retrieval can return chunks that are *semantically near* a question yet do not
actually answer it (e.g. a "quantum-encryption tier" query that surfaces the
generic admin guide at similarity 0.39). Such a case should produce a
refusal / no-answer rather than a confident response.

This module decides, from the retrieved chunks alone, whether a question is
**answerable**. It is:

* **Heuristic by default** (deterministic, no model): a minimum-similarity floor,
  plus an "answer-bearing terms" test — the distinctive terms of the question (or
  the caller's expected entities) must actually appear in the retrieved evidence.
* **Optional LLM mode** later: pass a callable judge via :func:`is_answerable`'s
  ``llm_judge`` hook. Never mandatory.

It lives in the **gateway** layer because it is a production retrieval-quality
control used by both the Gateway/MCP path (to return ``insufficient_evidence``)
and the eval harness (to drive the refusal KPI). It is intentionally
conservative: when in doubt it returns *answerable* so it never over-refuses
genuine positives.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Callable

__all__ = [
    "AnswerabilityConfig",
    "AnswerabilityVerdict",
    "salient_terms",
    "evidence_term_overlap",
    "entity_coverage",
    "is_answerable",
    "answerability_record",
]

_TOKEN_RE = re.compile(r"[A-Za-zÀ-ÿ0-9']+")

# Common en/fr function words + ubiquitous product terms. Dropped before picking
# the "distinctive" question terms so that matching the product name alone
# ("Conqr Knowledge") never counts as answering the question.
_STOPWORDS = {
    # english
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "was", "were", "be", "do", "does", "did", "how", "what", "where",
    "when", "who", "why", "which", "our", "we", "us", "you", "your", "i", "my",
    "it", "its", "this", "that", "these", "those", "from", "by", "as", "at",
    "about", "into", "can", "could", "should", "would", "will", "shall", "may",
    "find", "say", "says", "tell", "know", "get", "use", "used", "enable",
    "allowed", "across", "only", "stored", "document", "documents",
    # french
    "le", "la", "les", "des", "une", "un", "de", "du", "et", "ou", "est", "sont",
    "pour", "avec", "dans", "sur", "quelle", "quel", "quels", "quelles", "qui",
    "que", "quoi", "comment", "ou", "notre", "nos", "vous", "votre", "ne", "pas",
    "se", "sa", "son", "ses", "ce", "cette", "ces", "au", "aux", "par",
    # generic product / domain words that appear in many docs
    "conqr", "knowledge", "company", "policy", "procedure", "entreprise",
    "politique", "procedure",
}


def _tokens(text: str | None) -> list[str]:
    return _TOKEN_RE.findall(text.lower()) if text else []


def salient_terms(question: str) -> set[str]:
    """Distinctive question terms: tokens of length >= 4 that are not stopwords."""
    return {t for t in _tokens(question) if len(t) >= 4 and t not in _STOPWORDS}


def _evidence_blob(chunks: Sequence[Mapping]) -> str:
    return "\n".join(ch.get("content") or ch.get("content_with_weight") or "" for ch in chunks).lower()


def evidence_term_overlap(question: str, chunks: Sequence[Mapping]) -> float | None:
    """Fraction of distinctive question terms that appear in the retrieved evidence.

    ``None`` when the question has no distinctive terms (cannot judge -> caller
    treats as answerable).
    """
    terms = salient_terms(question)
    if not terms:
        return None
    blob = _evidence_blob(chunks)
    return sum(1 for t in terms if t in blob) / len(terms)


def entity_coverage(expected_entities: Sequence[str], chunks: Sequence[Mapping]) -> float | None:
    """Fraction of expected entities present in the evidence. ``None`` if none expected."""
    ents = [e for e in (expected_entities or []) if e]
    if not ents:
        return None
    blob = _evidence_blob(chunks)
    return sum(1 for e in ents if e.lower() in blob) / len(ents)


def _max_similarity(chunks: Sequence[Mapping]) -> float | None:
    sims = [float(c["similarity"]) for c in chunks if c.get("similarity") is not None]
    return max(sims) if sims else None


@dataclass(frozen=True)
class AnswerabilityConfig:
    """Tunable thresholds for the heuristic answerability check."""

    min_similarity: float = 0.0  # extra floor on top of retrieval threshold (0 = rely on retrieval)
    min_evidence_overlap: float = 0.34  # >= ~1/3 of distinctive question terms must appear
    min_entity_overlap: float = 0.5  # OR >= half of the caller's expected entities


@dataclass(frozen=True)
class AnswerabilityVerdict:
    answerable: bool
    reason: str
    evidence_overlap: float | None = None
    entity_coverage: float | None = None
    max_similarity: float | None = None


def is_answerable(
    question: str,
    chunks: Sequence[Mapping],
    *,
    expected_entities: Sequence[str] | None = None,
    config: AnswerabilityConfig | None = None,
    llm_judge: Callable[[str, Sequence[Mapping]], bool] | None = None,
) -> AnswerabilityVerdict:
    """Decide whether the retrieved chunks actually answer the question.

    Heuristic logic (conservative — defaults to answerable when it cannot tell):

    1. No chunks -> not answerable.
    2. Below the optional similarity floor -> not answerable.
    3. Answerable iff the evidence contains enough of the distinctive question
       terms OR enough of the caller's expected entities; if neither signal is
       available (no distinctive terms, no entities) -> answerable.

    ``llm_judge`` (optional) overrides the heuristic when supplied: it receives
    ``(question, chunks)`` and returns a bool. Failures fall back to the
    heuristic so a flaky judge never breaks a run.
    """
    cfg = config or AnswerabilityConfig()
    if not chunks:
        return AnswerabilityVerdict(False, "no_retrieved_chunks")

    max_sim = _max_similarity(chunks)
    if cfg.min_similarity > 0 and max_sim is not None and max_sim < cfg.min_similarity:
        return AnswerabilityVerdict(False, "below_similarity_floor", max_similarity=max_sim)

    if llm_judge is not None:
        try:
            verdict = bool(llm_judge(question, chunks))
            return AnswerabilityVerdict(verdict, "llm_judge", max_similarity=max_sim)
        except Exception:  # noqa: BLE001 - judge is best-effort; fall back to heuristic
            pass

    overlap = evidence_term_overlap(question, chunks)
    ent_cov = entity_coverage(expected_entities or [], chunks)

    has_term_signal = overlap is not None
    has_entity_signal = ent_cov is not None
    if not has_term_signal and not has_entity_signal:
        # nothing distinctive to test -> do not over-refuse
        return AnswerabilityVerdict(True, "no_discriminating_signal", max_similarity=max_sim)

    answerable = (overlap is not None and overlap >= cfg.min_evidence_overlap) or (
        ent_cov is not None and ent_cov >= cfg.min_entity_overlap
    )
    reason = "evidence_answers_question" if answerable else "evidence_does_not_answer"
    return AnswerabilityVerdict(
        answerable, reason, evidence_overlap=overlap, entity_coverage=ent_cov, max_similarity=max_sim
    )


def answerability_record(verdict: AnswerabilityVerdict) -> dict[str, Any]:
    """Flatten a verdict for per-case result/report inclusion."""
    return {
        "answerable": verdict.answerable,
        "answerability_reason": verdict.reason,
        "answerability_evidence_overlap": verdict.evidence_overlap,
    }
