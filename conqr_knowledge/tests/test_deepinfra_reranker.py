"""Sprint 2.8 — DeepInfra Qwen3-Reranker-4B adapter.

Covers the request/response contract, fail-open fallbacks, the authorization
guarantee (only Gateway-authorized chunks are sent), citation integrity after
reordering, and the --compare-reranker before/after table.
"""

import json
from pathlib import Path

import httpx
import pytest

from conqr_knowledge.eval import run_baseline as rb
from conqr_knowledge.eval.metrics.retrieval import mrr
from conqr_knowledge.eval.run_baseline import reranker_comparison_table
from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.reranker import DeepInfraReranker, RerankerConfig, get_reranker
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import Sensitivity

ENDPOINT = "https://api.deepinfra.com/v1/inference/Qwen/Qwen3-Reranker-4B"
MODEL = "Qwen/Qwen3-Reranker-4B"


def _cfg(api_key="tok", timeout=8.0):
    return RerankerConfig(provider="deepinfra", endpoint=ENDPOINT, model=MODEL, api_key=api_key, timeout=timeout)


def _chunk(cid, sim, content, tenant="tenant_demo", source_owner="conqr_knowledge"):
    return {
        "id": cid,
        "document_id": f"doc_{cid}",
        "similarity": sim,
        "content": content,
        "metadata": {
            "tenant_id": tenant,
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": source_owner,
        },
    }


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("POST", ENDPOINT), response=None)

    def json(self):
        return self._payload


def _capture_post(captured, payload):
    def fake_post(url, json=None, headers=None, timeout=None):
        captured.append({"url": url, "json": json, "headers": headers})
        return _Resp(payload)

    return fake_post


# --------------------------------------------------------------------------- direct

def test_get_reranker_routes_to_deepinfra():
    assert isinstance(get_reranker(_cfg()), DeepInfraReranker)


def test_valid_response_reorders_chunks(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta"), _chunk("c", 0.1, "gamma")]
    captured = []
    monkeypatch.setattr(httpx, "post", _capture_post(captured, {
        "scores": [0.10, 0.91, 0.78], "input_tokens": 42, "inference_status": {"cost": 0.0003, "runtime_ms": 12}
    }))
    out = DeepInfraReranker(_cfg()).run("q", chunks, top_k=3)
    assert out.used is True and out.status == "success"
    assert [c["id"] for c in out.chunks] == ["b", "c", "a"]  # by score desc
    assert out.chunks[0]["rerank_score"] == 0.91
    assert out.input_tokens == 42 and out.cost == 0.0003
    # request shape: queries + documents (in original order)
    assert captured[0]["json"]["queries"] == ["q"]
    assert captured[0]["json"]["documents"] == ["alpha", "beta", "gamma"]
    assert captured[0]["headers"]["Authorization"] == "bearer tok"


def test_malformed_json_falls_back(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]
    monkeypatch.setattr(httpx, "post", _capture_post([], {"unexpected": True}))  # no "scores"
    out = DeepInfraReranker(_cfg()).run("q", chunks, top_k=2)
    assert out.used is False and out.status == "fallback" and out.error
    assert [c["id"] for c in out.chunks] == ["a", "b"]  # original similarity order


def test_wrong_score_count_falls_back(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta"), _chunk("c", 0.1, "gamma")]
    monkeypatch.setattr(httpx, "post", _capture_post([], {"scores": [0.9, 0.1]}))  # 2 scores for 3 docs
    out = DeepInfraReranker(_cfg()).run("q", chunks, top_k=3)
    assert out.used is False and out.status == "fallback"
    assert [c["id"] for c in out.chunks] == ["a", "b", "c"]


def test_timeout_falls_back(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]

    def boom(*a, **k):
        raise httpx.TimeoutException("rerank timed out")

    monkeypatch.setattr(httpx, "post", boom)
    out = DeepInfraReranker(_cfg()).run("q", chunks, top_k=2)
    assert out.used is False and out.status == "fallback"
    assert "Timeout" in out.error
    assert [c["id"] for c in out.chunks] == ["a", "b"]


def test_non_200_falls_back(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp({"scores": [0.9, 0.1]}, status=500))
    out = DeepInfraReranker(_cfg()).run("q", chunks, top_k=2)
    assert out.used is False and out.status == "fallback"
    assert [c["id"] for c in out.chunks] == ["a", "b"]


def test_missing_token_disables_without_calling_endpoint(monkeypatch):
    chunks = [_chunk("a", 0.9, "alpha"), _chunk("b", 0.5, "beta")]
    called = []
    monkeypatch.setattr(httpx, "post", lambda *a, **k: called.append(1))
    out = DeepInfraReranker(_cfg(api_key=None)).run("q", chunks, top_k=2)
    assert out.used is False and out.status == "disabled"
    assert called == []  # never contacts DeepInfra without a token
    assert [c["id"] for c in out.chunks] == ["a", "b"]


# --------------------------------------------------------------------------- through retrieve()

def _principal():
    return Principal(tenant_id="tenant_demo", user_id="u", clearance=Sensitivity.internal)


def _target():
    return RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"])


class _ConditionFake:
    def __init__(self, corpus):
        self.corpus = corpus

    @staticmethod
    def _match(meta, cond):
        actual = meta.get(cond["name"])
        op, val = cond["comparison_operator"], cond["value"]
        if op == "=":
            return actual is not None and str(actual) == str(val)
        if op == "in":
            return actual is not None and str(actual) in {str(v) for v in val}
        return False

    def retrieve(self, target, body):
        conds = body["metadata_condition"]["conditions"]
        chunks = [dict(c) for c in self.corpus if all(self._match(c["metadata"], cond) for cond in conds)]
        return {"data": {"total": len(chunks), "chunks": chunks}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


def test_unauthorized_chunk_never_sent_to_deepinfra(monkeypatch):
    corpus = [
        _chunk("ok1", 0.6, "authorized alpha"),
        _chunk("ok2", 0.5, "authorized beta"),
        _chunk("leak", 0.99, "SECRET cross-tenant content", tenant="tenant_other"),
    ]
    captured = []
    monkeypatch.setattr(httpx, "post", _capture_post(captured, {"scores": [0.9, 0.8]}))
    resp = retrieve(
        _principal(), RetrieveRequest(question="q"), client=_ConditionFake(corpus), target=_target(),
        reranker=DeepInfraReranker(_cfg()),
    )
    sent_docs = captured[0]["json"]["documents"]
    assert "SECRET cross-tenant content" not in sent_docs  # unauthorized never sent
    assert set(sent_docs) == {"authorized alpha", "authorized beta"}
    assert "leak" not in {c["id"] for c in resp.chunks}


def test_citations_stay_attached_after_reranking(monkeypatch):
    corpus = [
        _chunk("a", 0.9, "alpha", source_owner="conqr_knowledge"),
        _chunk("b", 0.5, "beta", source_owner="confluence"),
        _chunk("c", 0.1, "gamma", source_owner="notion"),
    ]
    # promote "c" (gamma) to rank 1 via score
    monkeypatch.setattr(httpx, "post", _capture_post([], {"scores": [0.2, 0.3, 0.99]}))
    resp = retrieve(
        _principal(), RetrieveRequest(question="q", top_k=3), client=_ConditionFake(corpus), target=_target(),
        reranker=DeepInfraReranker(_cfg()),
    )
    assert [c["id"] for c in resp.chunks] == ["c", "b", "a"]
    # citation order follows reranked chunk order, and provenance stays with its chunk
    assert [c.chunk_id for c in resp.citations] == ["c", "b", "a"]
    assert resp.citations[0].source_owner == "notion"  # c's metadata, not a's
    assert resp.reranker["reranker_used"] is True and resp.reranker["reranker_status"] == "success"


def test_reranker_improves_mrr_via_deepinfra(monkeypatch):
    # relevant chunk ranks low by similarity; DeepInfra promotes it -> MRR 1/3 -> 1.0
    corpus = [
        _chunk("noise1", 0.9, "general notes"),
        _chunk("noise2", 0.8, "more notes"),
        _chunk("rel", 0.4, "the answer-bearing chunk"),
    ]
    base = retrieve(_principal(), RetrieveRequest(question="q"), client=_ConditionFake(corpus), target=_target())
    base_ids = [c["id"] for c in base.chunks]
    assert mrr(base_ids, ["rel"]) == pytest.approx(1 / 3)

    monkeypatch.setattr(httpx, "post", _capture_post([], {"scores": [0.1, 0.2, 0.99]}))  # promote rel
    rer = retrieve(_principal(), RetrieveRequest(question="q"), client=_ConditionFake(corpus), target=_target(),
                   reranker=DeepInfraReranker(_cfg()))
    assert mrr([c["id"] for c in rer.chunks], ["rel"]) == 1.0


# --------------------------------------------------------------------------- comparison table

def test_comparison_table_includes_before_after_mrr():
    no_rr = {"recall_at_5": 0.84, "mrr": 0.52, "ndcg_at_10": 0.84, "citation_precision": 0.86,
             "insufficient_evidence_handling": 1.0, "security_leakage_rate": 0.0, "filter_correctness": 1.0,
             "latency_p50": 800, "latency_p95": 2700}
    with_rr = {**no_rr, "mrr": 0.78, "latency_p95": 3200}
    results_with = [{"reranker_used": True, "reranker_status": "success", "reranker_latency_ms": 120,
                     "reranker_provider": "deepinfra", "reranker_model": MODEL, "reranker_cost": 0.0003}]
    md = reranker_comparison_table(no_rr, with_rr, results_with)
    assert "Reranker comparison" in md
    assert "MRR" in md and "0.520" in md and "0.780" in md  # before & after MRR
    assert "+0.260" in md  # delta
    assert "deepinfra" in md and MODEL in md


# --------------------------------------------------------------------------- CLI compare mode

_DATASET = str(
    Path(__file__).resolve().parents[2] / "ragflow" / "test" / "data" / "conqrai_eval" / "conqrai_retrieval_eval.json"
)


def _time_chunk(cid):
    return _chunk(cid, 0.9, "policy text about the topic", source_owner="conqr_time") | {
        "metadata": {
            "tenant_id": "tenant_demo", "lifecycle_state": "published", "sensitivity": "internal",
            "visibility": "tenant", "source_owner": "conqr_time", "source_type": "time_policy", "product_scope": "time",
        }
    }


def test_compare_reranker_cli_writes_comparison(tmp_path, monkeypatch):
    corpus = [_time_chunk("chk_time_holiday_carryover_01"), _time_chunk("chk_time_overtime_submit_01")]
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake(corpus))

    def fake_post(url, json=None, headers=None, timeout=None):
        n = len(json["documents"])
        return _Resp({"scores": [1.0 / (i + 1) for i in range(n)], "input_tokens": 7,
                      "inference_status": {"cost": 0.0}})

    monkeypatch.setattr(httpx, "post", fake_post)
    rc = rb.main([
        "--base-url", "http://x", "--api-token", "t", "--dataset-ids", "kb1",
        "--eval-json", _DATASET, "--output-dir", str(tmp_path),
        "--case-type", "positive", "--limit", "2",
        "--gateway-reranker-provider", "deepinfra",
        "--gateway-reranker-endpoint", ENDPOINT,
        "--gateway-reranker-model", MODEL,
        "--gateway-reranker-api-key", "tok",
        "--compare-reranker", "--fail-on-gates",
    ])
    assert rc == 0
    assert (tmp_path / "comparison.md").exists()
    comp = (tmp_path / "comparison.md").read_text(encoding="utf-8")
    assert "MRR" in comp and "No reranker" in comp and "With reranker" in comp
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["blocking_pass"] is True
    # reranker metadata recorded per case
    assert any(r.get("reranker_provider") == "deepinfra" for r in j["per_case"])
