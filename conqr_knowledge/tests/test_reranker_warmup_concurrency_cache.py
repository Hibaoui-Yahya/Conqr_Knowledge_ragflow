"""Sprint 2.8 — reranker warm-up, bounded concurrency, cost/safety summary, score cache."""

import json
from pathlib import Path

import httpx

from conqr_knowledge.eval import run_baseline as rb
from conqr_knowledge.eval.run_baseline import reranker_run_summary, run_baseline_full
from conqr_knowledge.gateway.models import Citation, RetrievalResponse
from conqr_knowledge.gateway.reranker import (
    CachingReranker,
    NoopReranker,
    RerankOutcome,
    warmup_reranker,
)

ENDPOINT = "https://api.deepinfra.com/v1/inference/Qwen/Qwen3-Reranker-4B"
MODEL = "Qwen/Qwen3-Reranker-4B"


# --------------------------------------------------------------------------- warm-up

class _CountingReranker:
    def __init__(self):
        self.calls = 0
        self.last_query = None

    def run(self, query, chunks, *, top_k):
        self.calls += 1
        self.last_query = query
        scored = [{**c, "rerank_score": float(len(chunks) - i)} for i, c in enumerate(chunks)]
        scored.sort(key=lambda c: -c["rerank_score"])
        return RerankOutcome(chunks=scored[:top_k], used=True, status="success", latency_ms=5.0,
                             input_tokens=10, cost=0.001, provider="deepinfra", model=MODEL, request_id="req-1")

    def rerank(self, query, chunks, *, top_n=None):
        return self.run(query, list(chunks), top_k=top_n or len(chunks)).chunks


def test_warmup_sends_synthetic_doc_only():
    rr = _CountingReranker()
    out = warmup_reranker(rr)
    assert rr.calls == 1
    assert out.used is True and out.status == "success"
    assert rr.last_query  # a synthetic query string was sent


def test_warmup_noop_is_disabled():
    out = warmup_reranker(NoopReranker())
    assert out.used is False and out.status == "disabled"


# --------------------------------------------------------------------------- concurrency

def _auth_chunk(cid):
    return {
        "id": cid, "document_id": f"doc_{cid}", "similarity": 0.9, "content": f"content for {cid}",
        "metadata": {"tenant_id": "tenant_demo", "visibility": "tenant", "sensitivity": "internal",
                     "lifecycle_state": "published", "source_owner": "conqr_knowledge"},
    }


def _cases(n):
    return [
        {
            "question": f"question number {i}",
            "relevant_chunk_ids": [f"c{i}"],
            "metadata": {"case_id": f"case-{i:03d}", "case_type": "positive", "expected_tenant": "tenant_demo",
                         "expected_visibility": "tenant", "sensitivity": "internal", "lang": "en", "difficulty": "easy"},
        }
        for i in range(n)
    ]


def _gateway_for(cases):
    qmap = {c["question"]: [_auth_chunk(c["relevant_chunk_ids"][0])] for c in cases}

    def go(principal, req):
        chunks = qmap.get(req.question, [])
        cits = [Citation(chunk_id=c["id"], document_id=c["document_id"]) for c in chunks]
        return RetrievalResponse(total=len(chunks), chunks=chunks, citations=cits, reranker=None)

    return go


def test_concurrency_preserves_order_and_matches_serial():
    cases = _cases(8)
    gw = _gateway_for(cases)
    s_serial, r_serial = run_baseline_full(cases, gw, concurrency=1)
    s_conc, r_conc = run_baseline_full(cases, gw, concurrency=4)
    # per-case ordering preserved
    assert [r["case_id"] for r in r_conc] == [f"case-{i:03d}" for i in range(8)]
    assert [r["case_id"] for r in r_serial] == [r["case_id"] for r in r_conc]
    # identical metrics regardless of concurrency
    assert s_conc["recall_at_5"] == s_serial["recall_at_5"] == 1.0
    assert s_conc["security_leakage_rate"] == 0.0
    assert s_conc["n_positive"] == 8


# --------------------------------------------------------------------------- cost/safety summary

def test_reranker_run_summary_aggregates():
    results = [
        {"reranker_status": "success", "reranker_input_tokens": 100, "reranker_cost": 0.001,
         "reranker_latency_ms": 200, "reranker_request_id": "r1"},
        {"reranker_status": "success", "reranker_input_tokens": 120, "reranker_cost": 0.002,
         "reranker_latency_ms": 400, "reranker_cache_hit": True},
        {"reranker_status": "fallback", "reranker_error": "ReadTimeout: timed out", "reranker_latency_ms": 8000},
        {"reranker_status": "fallback", "reranker_error": "HTTPStatusError: 500"},
    ]
    s = reranker_run_summary(results)
    assert s["cases_with_reranker"] == 4
    assert s["success"] == 2 and s["fallback"] == 2 and s["timeout"] == 1
    assert s["cache_hits"] == 1
    assert s["fallback_rate"] == 0.5
    assert s["total_input_tokens"] == 220
    assert abs(s["total_cost"] - 0.003) < 1e-9
    assert abs(s["avg_cost_per_case"] - 0.003 / 4) < 1e-9
    assert s["request_ids"] == ["r1"]


# --------------------------------------------------------------------------- cache

def test_caching_reranker_hits_and_persists(tmp_path):
    inner = _CountingReranker()
    chunks = [_auth_chunk("a"), _auth_chunk("b"), _auth_chunk("c")]
    cache_path = tmp_path / "reranker_cache.jsonl"
    rr = CachingReranker(inner, cache_path, MODEL)

    first = rr.run("the query", list(chunks), top_k=3)
    assert inner.calls == 1 and first.cache_hit is False
    order = [c["id"] for c in first.chunks]

    second = rr.run("the query", list(chunks), top_k=3)
    assert inner.calls == 1  # served from cache, inner NOT called again
    assert second.cache_hit is True and second.status == "success" and second.cost == 0.0
    assert [c["id"] for c in second.chunks] == order  # identical order

    # persisted to disk and reloaded by a fresh instance
    assert cache_path.exists()
    assert len(cache_path.read_text(encoding="utf-8").strip().splitlines()) == 1
    inner2 = _CountingReranker()
    rr2 = CachingReranker(inner2, cache_path, MODEL)
    third = rr2.run("the query", list(chunks), top_k=3)
    assert inner2.calls == 0 and third.cache_hit is True


def test_caching_key_changes_with_model_and_chunks(tmp_path):
    inner = _CountingReranker()
    chunks = [_auth_chunk("a"), _auth_chunk("b")]
    rr = CachingReranker(inner, tmp_path / "c.jsonl", MODEL)
    rr.run("q", list(chunks), top_k=2)
    rr.run("q", [_auth_chunk("a"), _auth_chunk("z")], top_k=2)  # different chunk id -> miss
    assert inner.calls == 2
    rr_other_model = CachingReranker(_CountingReranker(), tmp_path / "c.jsonl", "other-model")
    rr_other_model.run("q", list(chunks), top_k=2)  # same chunks, different model -> miss
    assert rr_other_model._inner.calls == 1


# --------------------------------------------------------------------------- CLI

_DATASET = str(
    Path(__file__).resolve().parents[2] / "ragflow" / "test" / "data" / "conqrai_eval" / "conqrai_retrieval_eval.json"
)


class _ConditionFake:
    def __init__(self):
        self.corpus = [
            {"id": cid, "document_id": f"d_{cid}", "similarity": 0.9, "content": "policy text",
             "metadata": {"tenant_id": "tenant_demo", "lifecycle_state": "published", "sensitivity": "internal",
                          "visibility": "tenant", "source_owner": "conqr_time", "source_type": "time_policy",
                          "product_scope": "time"}}
            for cid in ("chk_time_holiday_carryover_01", "chk_time_overtime_submit_01")
        ]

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
        return {"data": {"chunks": [dict(c) for c in self.corpus if all(self._match(c["metadata"], x) for x in conds)]}}

    def set_doc_metadata(self, *a, **k):  # pragma: no cover
        return {}


def _stub_deepinfra(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None):
        n = len(json["documents"])

        class _R:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"scores": [1.0 / (i + 1) for i in range(n)], "input_tokens": 7,
                        "request_id": "req-xyz", "inference_status": {"cost": 0.0002}}

        return _R()

    monkeypatch.setattr(httpx, "post", fake_post)


def test_cli_warmup_concurrency_and_cache(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake())
    _stub_deepinfra(monkeypatch)
    rc = rb.main([
        "--base-url", "http://x", "--api-token", "t", "--dataset-ids", "kb1",
        "--eval-json", _DATASET, "--output-dir", str(tmp_path),
        "--case-type", "positive", "--limit", "2",
        "--gateway-reranker-provider", "deepinfra", "--gateway-reranker-endpoint", ENDPOINT,
        "--gateway-reranker-model", MODEL, "--gateway-reranker-api-key", "tok",
        "--reranker-warmup", "--reranker-concurrency", "3", "--fail-on-gates",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "reranker warmup" in out
    assert (tmp_path / "reranker_cache.jsonl").exists()  # cache enabled by default
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["blocking_pass"] is True
    assert j["run_metadata"]["reranker_concurrency"] == 3
    assert j["run_metadata"]["reranker_warmup"]["status"] == "success"
    assert j["aggregate"]["reranker_summary"]["success"] >= 1
    assert all(r.get("reranker_used") for r in j["per_case"] if r["kind"] == "positive")


def test_cli_concurrency_cap_clamps_without_force(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rb, "HttpRagflowClient", lambda: _ConditionFake())
    _stub_deepinfra(monkeypatch)
    rc = rb.main([
        "--base-url", "http://x", "--api-token", "t", "--dataset-ids", "kb1",
        "--eval-json", _DATASET, "--output-dir", str(tmp_path),
        "--case-type", "positive", "--limit", "2",
        "--gateway-reranker-provider", "deepinfra", "--gateway-reranker-endpoint", ENDPOINT,
        "--gateway-reranker-model", MODEL, "--gateway-reranker-api-key", "tok",
        "--reranker-concurrency", "9",  # above the cap of 5
    ])
    assert rc == 0
    assert "clamped to safety cap 5" in capsys.readouterr().out
    j = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert j["run_metadata"]["reranker_concurrency"] == 5
