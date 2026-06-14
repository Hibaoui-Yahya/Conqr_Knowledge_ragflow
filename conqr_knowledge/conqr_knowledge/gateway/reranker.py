"""Optional Gateway-side reranking (Sprint 2.8).

RAGFlow can rerank server-side via ``rerank_id`` (set on ``RetrieveRequest.reranker``),
but that requires a rerank model wired into the engine — unavailable for some
providers (e.g. Mistral). This module adds an **optional, provider-agnostic
reranker that runs in the Gateway**, after the multi-scope merge and before the
final top-k truncation / citation build. It reorders the candidate chunks by a
relevance score for ``(query, chunk_text)``.

Design:

* **Opt-in.** With no reranker configured, retrieval behaviour is unchanged
  (``NoopReranker`` preserves the similarity order).
* **Fail-open.** A remote reranker that errors, times out, or returns a malformed
  / wrong-length response falls back to the input similarity order — reranking
  must never break, fail, or drop a retrieval.
* **Authorization-safe.** The reranker only ever sees the chunks the Gateway
  already returned (post-filter), so unauthorized content is never sent to a
  third-party rerank service.
* **Pluggable.** :class:`DeepInfraReranker` targets DeepInfra's hosted
  ``Qwen/Qwen3-Reranker-4B``; :class:`ExternalReranker` targets the generic
  Cohere/Jina/TEI contract; :class:`FunctionReranker` runs an in-process scorer
  (local model / tests).

Each reranker exposes ``run(query, chunks, *, top_k) -> RerankOutcome`` carrying
the reordered chunks plus status/latency/cost for per-case reporting. The chosen
score is written to each chunk as ``rerank_score``; ``similarity`` is left intact.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel, Field

# status values for reranker_status
STATUS_SUCCESS = "success"
STATUS_FALLBACK = "fallback"
STATUS_DISABLED = "disabled"


def _text(chunk: dict) -> str:
    return chunk.get("content") or chunk.get("content_with_weight") or ""


def _safe_error(exc: Exception) -> str:
    """Short, token-free error message for the report."""
    return f"{type(exc).__name__}: {str(exc)[:160]}"


@dataclass
class RerankOutcome:
    """Result of a rerank attempt: reordered chunks + observability fields."""

    chunks: list[dict]
    used: bool = False
    status: str = STATUS_DISABLED
    latency_ms: float | None = None
    input_tokens: int | None = None
    cost: float | None = None
    error: str | None = None
    provider: str | None = None
    model: str | None = None
    request_id: str | None = None
    cache_hit: bool = False

    @property
    def is_timeout(self) -> bool:
        return bool(self.error) and "timeout" in self.error.lower()

    def as_dict(self) -> dict[str, Any]:
        """Per-case record keys (merged into the baseline result)."""
        return {
            "reranker_provider": self.provider,
            "reranker_model": self.model,
            "reranker_used": self.used,
            "reranker_status": self.status,
            "reranker_latency_ms": self.latency_ms,
            "reranker_input_tokens": self.input_tokens,
            "reranker_cost": self.cost,
            "reranker_error": self.error,
            "reranker_request_id": self.request_id,
            "reranker_cache_hit": self.cache_hit,
        }


@runtime_checkable
class Reranker(Protocol):
    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome: ...

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]: ...


class NoopReranker:
    """Default reranker: returns chunks unchanged (optionally truncated)."""

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]:
        return chunks[:top_n] if top_n else chunks

    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome:
        return RerankOutcome(chunks=list(chunks)[:top_k], used=False, status=STATUS_DISABLED)


def _apply_scores_sorted(chunks: Sequence[dict], scores: Sequence[float], top_k: int) -> list[dict]:
    """Attach ``rerank_score`` to each chunk and return them sorted desc (stable on ties)."""
    scored: list[tuple[int, dict]] = []
    for i, ch in enumerate(chunks):
        scored.append((i, {**ch, "rerank_score": float(scores[i])}))
    scored.sort(key=lambda t: (-t[1]["rerank_score"], t[0]))
    return [ch for _, ch in scored][:top_k]


class FunctionReranker:
    """Rerank by an in-process scoring callable ``score(query, chunk) -> float``.

    Useful for tests (a fake cross-encoder) and for embedding a local model
    without an HTTP hop. Higher score ranks first; ties keep input order (stable).
    """

    def __init__(self, score_fn):
        self._score_fn = score_fn

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]:
        scores = [float(self._score_fn(query, ch)) for ch in chunks]
        return _apply_scores_sorted(chunks, scores, top_n or len(chunks))

    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome:
        chunks = list(chunks)
        if not chunks:
            return RerankOutcome(chunks=chunks, used=False, status=STATUS_DISABLED, provider="function")
        t0 = time.perf_counter()
        ordered = self.rerank(query, chunks, top_n=top_k)
        return RerankOutcome(
            chunks=ordered,
            used=True,
            status=STATUS_SUCCESS,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            provider="function",
            model="in-process",
        )


class ExternalReranker:
    """Best-effort reranker over a generic HTTP rerank endpoint (Cohere/Jina/TEI).

    Sends ``{"model", "query", "documents":[text...], "top_n"}`` and reads
    ``{"results":[{"index","relevance_score"}...]}``. Any failure returns the
    input order so a retrieval never breaks.
    """

    def __init__(self, config: "RerankerConfig"):
        self.config = config

    def _call(self, query: str, chunks: list[dict], top_n: int | None) -> list[dict] | None:
        try:
            import httpx
        except ImportError:  # pragma: no cover
            return None
        documents = [_text(c) for c in chunks]
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        payload: dict[str, Any] = {"model": self.config.model, "query": query, "documents": documents}
        if top_n:
            payload["top_n"] = top_n
        try:
            resp = httpx.post(self.config.endpoint, json=payload, headers=headers, timeout=self.config.timeout)
            resp.raise_for_status()
            results = resp.json().get("results") or []
        except Exception:  # noqa: BLE001 - best-effort
            return None
        ordered: list[dict] = []
        for r in results:
            idx = r.get("index")
            if idx is None or not (0 <= idx < len(chunks)):
                continue
            ordered.append({**chunks[idx], "rerank_score": r.get("relevance_score")})
        return ordered or None

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]:
        ordered = self._call(query, chunks, top_n)
        if ordered is None:
            return chunks[:top_n] if top_n else chunks
        return ordered[:top_n] if top_n else ordered

    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome:
        chunks = list(chunks)
        if not chunks:
            return RerankOutcome(chunks=chunks, used=False, status=STATUS_DISABLED,
                                 provider=self.config.provider, model=self.config.model)
        t0 = time.perf_counter()
        ordered = self._call(query, chunks, top_k)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        if ordered is None:
            return RerankOutcome(chunks[:top_k], used=False, status=STATUS_FALLBACK, latency_ms=latency_ms,
                                 error="rerank endpoint error", provider=self.config.provider, model=self.config.model)
        return RerankOutcome(ordered[:top_k], used=True, status=STATUS_SUCCESS, latency_ms=latency_ms,
                             provider=self.config.provider, model=self.config.model)


class DeepInfraReranker:
    """DeepInfra hosted reranker (default ``Qwen/Qwen3-Reranker-4B``).

    Request : ``{"queries": [query], "documents": [chunk_text, ...]}``
    Response: ``{"scores": [...], "input_tokens": N, "inference_status": {"cost": ...}}``

    Sends only the chunk contents the Gateway already authorized. Fails open: any
    timeout / non-200 / malformed JSON / wrong score count / missing token leaves
    the original similarity order untouched (``used=False, status=fallback`` —
    ``disabled`` for a missing token).
    """

    PROVIDER = "deepinfra"

    def __init__(self, config: "RerankerConfig"):
        self.config = config

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]:
        return self.run(query, list(chunks), top_k=top_n or len(chunks)).chunks

    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome:
        provider, model = self.PROVIDER, self.config.model
        chunks = list(chunks)
        if not chunks:
            return RerankOutcome(chunks=chunks, used=False, status=STATUS_DISABLED, provider=provider, model=model)
        if not self.config.api_key:
            # missing token -> disable cleanly (never call the endpoint)
            return RerankOutcome(chunks[:top_k], used=False, status=STATUS_DISABLED,
                                 error="missing DEEPINFRA_TOKEN", provider=provider, model=model)
        try:
            import httpx
        except ImportError:  # pragma: no cover
            return RerankOutcome(chunks[:top_k], used=False, status=STATUS_FALLBACK,
                                 error="httpx unavailable", provider=provider, model=model)

        documents = [_text(c) for c in chunks]
        headers = {"Authorization": f"bearer {self.config.api_key}", "Content-Type": "application/json"}
        t0 = time.perf_counter()
        try:
            resp = httpx.post(
                self.config.endpoint,
                json={"queries": [query], "documents": documents},
                headers=headers,
                timeout=self.config.timeout,
            )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            resp.raise_for_status()
            data = resp.json()
            scores = data.get("scores")
            if not isinstance(scores, list) or len(scores) != len(documents):
                raise ValueError(f"expected {len(documents)} scores, got {type(scores).__name__} len="
                                 f"{len(scores) if isinstance(scores, list) else 'n/a'}")
            ordered = _apply_scores_sorted(chunks, scores, top_k)
            inf = data.get("inference_status") or {}
            return RerankOutcome(
                chunks=ordered,
                used=True,
                status=STATUS_SUCCESS,
                latency_ms=latency_ms,
                input_tokens=data.get("input_tokens"),
                cost=inf.get("cost"),
                provider=provider,
                model=model,
                request_id=data.get("request_id"),
            )
        except Exception as exc:  # noqa: BLE001 - fail open, never break retrieval
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return RerankOutcome(
                chunks=chunks[:top_k],
                used=False,
                status=STATUS_FALLBACK,
                latency_ms=latency_ms,
                error=_safe_error(exc),
                provider=provider,
                model=model,
            )


class RerankerConfig(BaseModel):
    """Config for an external Gateway reranker. ``None``/unconfigured -> no reranking."""

    provider: str = "external"  # deepinfra | cohere | jina | tei | external (generic)
    endpoint: str = ""  # full URL of the rerank endpoint
    model: str = ""
    api_key: str | None = None
    top_n: int | None = None  # rerank candidates considered (None = all merged candidates)
    timeout: float = Field(default=8.0, ge=0.1)  # seconds
    fail_open: bool = True  # on error fall back to similarity order (never break retrieval)

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.model)

    @classmethod
    def from_env(cls, env: dict | None = None) -> "RerankerConfig | None":
        """Build from ``CK_GATEWAY_RERANKER_*`` (+ ``DEEPINFRA_TOKEN``). ``None`` if unconfigured."""
        env = env if env is not None else os.environ
        endpoint = env.get("CK_GATEWAY_RERANKER_ENDPOINT", "")
        model = env.get("CK_GATEWAY_RERANKER_MODEL", "")
        if not (endpoint and model):
            return None
        provider = env.get("CK_GATEWAY_RERANKER_PROVIDER") or "external"
        api_key = (
            env.get("DEEPINFRA_TOKEN") if provider == "deepinfra" else None
        ) or env.get("CK_GATEWAY_RERANKER_API_KEY")
        top_n = env.get("CK_GATEWAY_RERANKER_TOP_N")
        timeout_ms = env.get("CK_GATEWAY_RERANKER_TIMEOUT_MS")
        fail_open = (env.get("CK_GATEWAY_RERANKER_FAIL_OPEN", "true").lower() != "false")
        return cls(
            provider=provider,
            endpoint=endpoint,
            model=model,
            api_key=api_key or None,
            top_n=int(top_n) if top_n else None,
            timeout=(float(timeout_ms) / 1000.0) if timeout_ms else 8.0,
            fail_open=fail_open,
        )


def get_reranker(config: RerankerConfig | None) -> Reranker:
    """Return the provider's reranker when configured, else the no-op reranker."""
    if config is None or not config.configured:
        return NoopReranker()
    if config.provider == DeepInfraReranker.PROVIDER:
        return DeepInfraReranker(config)
    return ExternalReranker(config)


def apply_reranker(reranker: Reranker | None, query: str, candidates: Sequence[dict], *, top_k: int) -> list[dict]:
    """Rerank ``candidates`` (if a reranker is set) then truncate to ``top_k``.

    Thin compatibility helper that discards status; prefer ``reranker.run(...)``
    when you need the reranker_* observability fields.
    """
    cands = list(candidates)
    if reranker is None or isinstance(reranker, NoopReranker):
        return cands[:top_k]
    return reranker.run(query, cands, top_k=top_k).chunks


def warmup_reranker(
    reranker: Reranker, *, query: str = "warmup ping", document: str = "synthetic warmup document for model load"
) -> RerankOutcome:
    """One-time tiny call to load/warm a remote reranker before the baseline loop.

    Uses **synthetic** input only (never real chunks) — no authorization concern —
    and its latency is recorded separately from baseline metrics. A no-op reranker
    just reports ``disabled``.
    """
    chunk = {"id": "__warmup__", "content": document, "metadata": {}}
    return reranker.run(query, [chunk], top_k=1)


class CachingReranker:
    """Wrap a reranker with a JSONL score cache keyed by (query, chunk ids+text, model).

    A cache hit reuses the stored scores (re-attaching them to the current chunks and
    reordering) without calling the remote service, so re-running a comparison costs
    nothing and adds no latency. Only ``success`` outcomes are cached. A cache hit
    reports ``cost=0.0`` (no incremental API spend) and ``cache_hit=True``. Thread-safe
    for concurrent baseline runs.
    """

    def __init__(self, inner: Reranker, cache_path: str | Path, model: str | None):
        self._inner = inner
        self._path = Path(cache_path)
        self._model = model
        self._lock = threading.Lock()
        self._mem: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if isinstance(rec, dict) and rec.get("key"):
                    self._mem[rec["key"]] = rec
            except Exception:  # noqa: BLE001 - a corrupt line never breaks a run
                continue

    @staticmethod
    def _key(query: str, chunks: Sequence[dict], model: str | None) -> str:
        h = hashlib.sha256()
        h.update(f"q:{query}|m:{model or ''}".encode("utf-8"))
        for c in chunks:
            cid = str(c.get("id") or "")
            text_hash = hashlib.sha256(_text(c).encode("utf-8")).hexdigest()[:16]
            h.update(f"|c:{cid}:{text_hash}".encode("utf-8"))
        return h.hexdigest()

    def rerank(self, query: str, chunks: list[dict], *, top_n: int | None = None) -> list[dict]:
        return self.run(query, list(chunks), top_k=top_n or len(chunks)).chunks

    def run(self, query: str, chunks: list[dict], *, top_k: int) -> RerankOutcome:
        chunks = list(chunks)
        if not chunks:
            return self._inner.run(query, chunks, top_k=top_k)
        key = self._key(query, chunks, self._model)
        rec = self._mem.get(key)
        if rec is not None and rec.get("status") == STATUS_SUCCESS and isinstance(rec.get("scores_by_id"), dict):
            scores = [float(rec["scores_by_id"].get(str(c.get("id")), 0.0)) for c in chunks]
            ordered = _apply_scores_sorted(chunks, scores, top_k)
            return RerankOutcome(
                chunks=ordered, used=True, status=STATUS_SUCCESS, latency_ms=0.0,
                input_tokens=rec.get("input_tokens"), cost=0.0, provider=rec.get("provider"),
                model=self._model, request_id=rec.get("request_id"), cache_hit=True,
            )
        outcome = self._inner.run(query, chunks, top_k=top_k)
        if outcome.status == STATUS_SUCCESS:
            scores_by_id = {str(c.get("id")): c.get("rerank_score") for c in outcome.chunks}
            self._store(key, outcome, scores_by_id)
        return outcome

    def _store(self, key: str, outcome: RerankOutcome, scores_by_id: dict) -> None:
        rec = {
            "key": key, "status": outcome.status, "scores_by_id": scores_by_id,
            "provider": outcome.provider, "input_tokens": outcome.input_tokens,
            "cost": outcome.cost, "request_id": outcome.request_id,
        }
        with self._lock:
            if key in self._mem:
                return
            self._mem[key] = rec
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
