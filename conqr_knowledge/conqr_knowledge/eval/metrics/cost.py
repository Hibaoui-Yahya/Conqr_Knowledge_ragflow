"""Cost & token KPIs (group 10).

Everything is ``NOT_MEASURED`` unless real token usage / pricing is supplied.
No pricing is hardcoded: a :class:`PricingConfig` must be passed (from a config
file via the CLI) before any cost is computed. Token sums are reported whenever
per-case usage is present, independent of pricing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from conqr_knowledge.eval.metrics._common import NOT_MEASURED


@dataclass(frozen=True)
class PricingConfig:
    """Per-1k-token prices. All optional; missing prices -> that cost is NOT_MEASURED.

    This is *example/config* data only — never a hardcoded default in code.
    """

    prompt_per_1k: float | None = None
    completion_per_1k: float | None = None
    embedding_per_1k: float | None = None
    rerank_per_1k: float | None = None
    currency: str = "USD"

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any] | None) -> "PricingConfig | None":
        if not data:
            return None
        return cls(
            prompt_per_1k=data.get("prompt_per_1k"),
            completion_per_1k=data.get("completion_per_1k"),
            embedding_per_1k=data.get("embedding_per_1k"),
            rerank_per_1k=data.get("rerank_per_1k"),
            currency=data.get("currency", "USD"),
        )


def _sum(records: Sequence[Mapping], key: str) -> int | None:
    vals = [r[key] for r in records if r.get(key) is not None]
    return int(sum(vals)) if vals else None


def cost_metrics(
    records: Sequence[Mapping],
    pricing: PricingConfig | None = None,
    *,
    n_successful_answers: int | None = None,
) -> dict[str, Any]:
    """All group-10 KPIs.

    ``records`` carry optional ``prompt_tokens`` / ``completion_tokens`` /
    ``embedding_tokens`` / ``rerank_tokens`` per case. With no usage data every
    token metric is NOT_MEASURED; with no pricing every cost metric is
    NOT_MEASURED.
    """
    prompt = _sum(records, "prompt_tokens")
    completion = _sum(records, "completion_tokens")
    embed_tokens = _sum(records, "embedding_tokens")
    rerank_tokens = _sum(records, "rerank_tokens")
    total = None
    if prompt is not None or completion is not None:
        total = (prompt or 0) + (completion or 0)

    def _cost(tokens: int | None, rate: float | None) -> float | str | None:
        if tokens is None or rate is None:
            return NOT_MEASURED
        return tokens / 1000.0 * rate

    estimated = NOT_MEASURED
    if pricing is not None and total is not None and (pricing.prompt_per_1k or pricing.completion_per_1k):
        estimated = (prompt or 0) / 1000.0 * (pricing.prompt_per_1k or 0.0) + (completion or 0) / 1000.0 * (
            pricing.completion_per_1k or 0.0
        )

    n = len(records)
    cost_per_case: float | str | None = NOT_MEASURED
    cost_per_success: float | str | None = NOT_MEASURED
    if isinstance(estimated, (int, float)):
        cost_per_case = estimated / n if n else NOT_MEASURED
        if n_successful_answers:
            cost_per_success = estimated / n_successful_answers

    return {
        "prompt_tokens": prompt if prompt is not None else NOT_MEASURED,
        "completion_tokens": completion if completion is not None else NOT_MEASURED,
        "total_tokens": total if total is not None else NOT_MEASURED,
        "estimated_cost": estimated,
        "cost_per_case": cost_per_case,
        "cost_per_successful_answer": cost_per_success,
        "embedding_cost": _cost(embed_tokens, pricing.embedding_per_1k if pricing else None),
        "rerank_cost": _cost(rerank_tokens, pricing.rerank_per_1k if pricing else None),
        "currency": pricing.currency if pricing else NOT_MEASURED,
    }
