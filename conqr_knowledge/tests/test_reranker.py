"""Sprint 2.8 — optional Gateway-side reranking.

Proves (offline, with a fake cross-encoder) that promoting the relevant chunk
improves MRR, and that an unconfigured reranker leaves behaviour unchanged.
"""

import httpx
import pytest

from conqr_knowledge.eval.metrics.retrieval import mrr
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.reranker import (
    ExternalReranker,
    FunctionReranker,
    NoopReranker,
    RerankerConfig,
    apply_reranker,
    get_reranker,
)
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import Sensitivity

_META = {
    "tenant_id": "tenant_demo",
    "visibility": "tenant",
    "sensitivity": "internal",
    "lifecycle_state": "published",
    "source_owner": "conqr_knowledge",
}


def _chunk(cid, sim, content):
    return {"id": cid, "document_id": f"doc_{cid}", "similarity": sim, "content": content, "metadata": dict(_META)}


class _ThreeChunkClient:
    """Returns the same three chunks for every scope call; relevant one ranks low."""

    CHUNKS = [
        _chunk("noise1", 0.90, "general onboarding and account setup notes"),
        _chunk("noise2", 0.80, "miscellaneous office logistics"),
        _chunk("rel", 0.50, "rotate staging database credentials every 90 days"),
    ]

    def retrieve(self, target, body):
        return {"data": {"total": 3, "chunks": [dict(c) for c in self.CHUNKS]}}


def _principal():
    return Principal(tenant_id="tenant_demo", user_id="u", clearance=Sensitivity.internal)


def _target():
    return RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"])


def test_get_reranker_defaults_to_noop():
    assert isinstance(get_reranker(None), NoopReranker)
    assert isinstance(get_reranker(RerankerConfig()), NoopReranker)  # not configured
    cfg = RerankerConfig(endpoint="http://rr/v1/rerank", model="rerank-v3")
    assert cfg.configured is True
    assert isinstance(get_reranker(cfg), ExternalReranker)


def test_function_reranker_orders_by_score_and_truncates():
    chunks = [_chunk("a", 0.9, "x"), _chunk("b", 0.1, "y"), _chunk("c", 0.5, "z")]
    rr = FunctionReranker(lambda q, ch: {"a": 0.1, "b": 0.9, "c": 0.5}[ch["id"]])
    out = rr.rerank("q", chunks, top_n=2)
    assert [c["id"] for c in out] == ["b", "c"]
    assert out[0]["rerank_score"] == 0.9


def test_apply_reranker_noop_just_truncates():
    chunks = [_chunk("a", 0.9, "x"), _chunk("b", 0.5, "y")]
    assert [c["id"] for c in apply_reranker(NoopReranker(), "q", chunks, top_k=1)] == ["a"]


def test_reranker_improves_mrr_through_retrieve():
    relevant = ["rel"]
    p, t, client = _principal(), _target(), _ThreeChunkClient()

    # baseline: similarity order puts the relevant chunk at rank 3 -> MRR = 1/3
    base = retrieve(p, RetrieveRequest(question="db credential rotation"), client=client, target=t)
    base_ids = [c["id"] for c in base.chunks]
    assert base_ids[0] != "rel"
    base_mrr = mrr(base_ids, relevant)
    assert base_mrr == pytest.approx(1 / 3)

    # a fake cross-encoder that recognises the relevant chunk promotes it to rank 1
    def score(query, chunk):
        return 1.0 if "credential" in (chunk.get("content") or "") else 0.0

    reranked = retrieve(
        p,
        RetrieveRequest(question="db credential rotation"),
        client=client,
        target=t,
        reranker=FunctionReranker(score),
    )
    reranked_ids = [c["id"] for c in reranked.chunks]
    assert reranked_ids[0] == "rel"
    assert mrr(reranked_ids, relevant) == 1.0
    assert mrr(reranked_ids, relevant) > base_mrr


def test_external_reranker_reorders_on_success(monkeypatch):
    cfg = RerankerConfig(endpoint="http://rr/v1/rerank", model="rerank-v3", api_key="k")
    rr = ExternalReranker(cfg)
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"index": 1, "relevance_score": 0.99}, {"index": 0, "relevance_score": 0.10}]}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp())
    out = rr.rerank("q", chunks)
    assert [c["id"] for c in out] == ["b", "a"]
    assert out[0]["rerank_score"] == 0.99


def test_external_reranker_is_best_effort_on_failure(monkeypatch):
    cfg = RerankerConfig(endpoint="http://rr/v1/rerank", model="rerank-v3")
    rr = ExternalReranker(cfg)
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]

    def boom(*a, **k):
        raise httpx.ConnectError("rerank endpoint down")

    monkeypatch.setattr(httpx, "post", boom)
    out = rr.rerank("q", chunks)
    assert [c["id"] for c in out] == ["a", "b"]  # falls back to input order
