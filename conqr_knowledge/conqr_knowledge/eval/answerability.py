"""Backward-compatible re-export of the answerability check.

The implementation moved to :mod:`conqr_knowledge.gateway.answerability` (Sprint
2.8 follow-up) because it is now a production retrieval-quality control used by
the Gateway/MCP path as well as the eval harness. This shim keeps existing
``conqr_knowledge.eval.answerability`` imports working.
"""

from __future__ import annotations

from conqr_knowledge.gateway.answerability import (
    AnswerabilityConfig,
    AnswerabilityVerdict,
    answerability_record,
    entity_coverage,
    evidence_term_overlap,
    is_answerable,
    salient_terms,
)

__all__ = [
    "AnswerabilityConfig",
    "AnswerabilityVerdict",
    "answerability_record",
    "entity_coverage",
    "evidence_term_overlap",
    "is_answerable",
    "salient_terms",
]
