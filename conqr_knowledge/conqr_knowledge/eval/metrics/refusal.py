"""Insufficient-evidence / refusal KPIs (group 5).

Aggregate metrics over per-case records. A record is a mapping with:
- ``no_evidence``     -> bool: the case has no supporting evidence (must refuse/empty)
- ``answer_expected`` -> bool: the case *should* be answered (a positive case)
- ``returned``        -> int : chunks the retrieval returned
- ``answered``        -> bool|None: an answer-layer produced a non-empty answer (None offline)
- ``refused``         -> bool|None: the answer layer explicitly refused (None offline)

Offline (retrieval-only) runs leave ``answered``/``refused`` as None; the metrics
then degrade gracefully to retrieval-emptiness signals and never crash.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def _confident_answer(rec: Mapping) -> bool:
    """The system produced a confident (non-refusal) answer."""
    return bool(rec.get("answered")) and not bool(rec.get("refused"))


def _mean_or_none(flags: list[bool]) -> float | None:
    return sum(1.0 for f in flags if f) / len(flags) if flags else None


def insufficient_evidence_handling(records: Sequence[Mapping]) -> float | None:
    """Fraction of no-evidence cases that returned no chunks OR explicitly refused."""
    ne = [r for r in records if r.get("no_evidence")]
    return _mean_or_none([(r.get("returned", 0) == 0) or bool(r.get("refused")) for r in ne])


def false_answer_rate_on_no_evidence(records: Sequence[Mapping]) -> float | None:
    """Fraction of no-evidence cases where the system answered confidently anyway (a hallucination)."""
    ne = [r for r in records if r.get("no_evidence")]
    return _mean_or_none([_confident_answer(r) for r in ne])


def correct_refusal_rate(records: Sequence[Mapping]) -> float | None:
    """Fraction of no-evidence cases that avoided a confident answer (refused or stayed empty)."""
    ne = [r for r in records if r.get("no_evidence")]
    return _mean_or_none([not _confident_answer(r) for r in ne])


def over_refusal_rate(records: Sequence[Mapping]) -> float | None:
    """Fraction of answer-expected (positive) cases that wrongly returned empty / refused."""
    pos = [r for r in records if r.get("answer_expected")]
    return _mean_or_none([(r.get("returned", 0) == 0) or bool(r.get("refused")) for r in pos])


def empty_result_expected_pass(records: Sequence[Mapping]) -> float | None:
    """Fraction of expect-empty cases that actually returned no chunks (retrieval-level)."""
    ee = [r for r in records if r.get("expects_empty")]
    return _mean_or_none([r.get("returned", 0) == 0 for r in ee])


def refusal_metrics(records: Sequence[Mapping]) -> dict[str, float | None]:
    """All group-5 KPIs over the full record set."""
    return {
        "insufficient_evidence_handling": insufficient_evidence_handling(records),
        "false_answer_rate_on_no_evidence": false_answer_rate_on_no_evidence(records),
        "correct_refusal_rate": correct_refusal_rate(records),
        "over_refusal_rate": over_refusal_rate(records),
        "empty_result_expected_pass": empty_result_expected_pass(records),
    }
