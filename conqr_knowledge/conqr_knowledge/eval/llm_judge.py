"""Optional LLM-judge for grounded-answer KPIs (framework group 4B).

The judge is **never mandatory**. The default :class:`NullJudge` reports every
judge metric as ``NOT_MEASURED``. A real judge is only constructed when a
provider, model and API key are all supplied and ``--no-llm-judge`` was not
passed; it calls an OpenAI-compatible ``/chat/completions`` endpoint (Mistral is
OpenAI-compatible) and asks for a strict JSON score block. Any failure degrades
to NOT_MEASURED rather than raising — judging must not break a baseline run.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable

from conqr_knowledge.eval.metrics._common import NOT_MEASURED
from conqr_knowledge.eval.metrics.grounded import JUDGE_METRICS

# OpenAI-compatible base URLs for the providers we know about.
_PROVIDER_BASE_URLS = {
    "mistral": "https://api.mistral.ai/v1",
    "openai": "https://api.openai.com/v1",
}

_RUBRIC = (
    "You are a strict RAG answer judge. Given a QUESTION, the retrieved CONTEXT, "
    "the model ANSWER and an optional REFERENCE, score each metric from 0.0 to 1.0 "
    "(hallucination_risk is 0.0=no risk, 1.0=high risk). Respond with ONLY a compact "
    "JSON object with exactly these keys: " + ", ".join(JUDGE_METRICS) + "."
)


@runtime_checkable
class LLMJudge(Protocol):
    enabled: bool

    def judge(
        self, question: str, answer: str | None, contexts: Sequence[str], reference: str | None = None
    ) -> dict[str, Any]: ...


class NullJudge:
    """Judge that measures nothing (the default when no judge is configured)."""

    enabled = False
    reason = "no llm judge configured"

    def judge(self, question, answer, contexts, reference=None) -> dict[str, Any]:
        return {m: NOT_MEASURED for m in JUDGE_METRICS}


class OpenAICompatibleJudge:
    """Best-effort judge over any OpenAI-compatible chat endpoint."""

    enabled = True

    def __init__(self, provider: str, model: str, api_key: str, base_url: str | None = None, timeout: float = 30.0):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url or _PROVIDER_BASE_URLS.get(provider, _PROVIDER_BASE_URLS["openai"])
        self.timeout = timeout

    def judge(self, question, answer, contexts, reference=None) -> dict[str, Any]:
        if not answer:
            return {m: NOT_MEASURED for m in JUDGE_METRICS}
        try:
            import httpx  # lazy: only needed when a real judge runs
        except ImportError:
            return {m: NOT_MEASURED for m in JUDGE_METRICS}
        prompt = (
            f"QUESTION:\n{question}\n\nCONTEXT:\n" + "\n---\n".join(contexts) + f"\n\nANSWER:\n{answer}\n\n"
            f"REFERENCE:\n{reference or '(none)'}\n"
        )
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [{"role": "system", "content": _RUBRIC}, {"role": "user", "content": prompt}],
                    "temperature": 0.0,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            scores = json.loads(content[content.find("{") : content.rfind("}") + 1])
        except Exception:  # noqa: BLE001 - judging is best-effort; never break the run
            return {m: NOT_MEASURED for m in JUDGE_METRICS}
        return {m: scores.get(m, NOT_MEASURED) for m in JUDGE_METRICS}


def get_judge(
    *,
    enabled: bool = True,
    provider: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> LLMJudge:
    """Return a configured judge, or :class:`NullJudge` when anything is missing.

    ``api_key`` falls back to ``CK_JUDGE_API_KEY`` then a provider-specific env
    var (e.g. ``MISTRAL_API_KEY``). ``--no-llm-judge`` maps to ``enabled=False``.
    """
    if not enabled or not provider or not model:
        return NullJudge()
    key = api_key or os.environ.get("CK_JUDGE_API_KEY") or os.environ.get(f"{provider.upper()}_API_KEY")
    if not key:
        return NullJudge()
    return OpenAICompatibleJudge(provider=provider, model=model, api_key=key, base_url=base_url)
