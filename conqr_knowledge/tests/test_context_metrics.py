"""Group 2 — context quality KPIs."""

from conqr_knowledge.eval.metrics import context as c


def _chunk(cid, sim=None, source_id=None, content="", content_hash=None):
    meta = {}
    if source_id is not None:
        meta["source_id"] = source_id
    if content_hash is not None:
        meta["content_hash"] = content_hash
    return {"id": cid, "document_id": f"doc_{cid}", "similarity": sim, "content": content, "metadata": meta}


def test_context_precision_recall_f1():
    assert c.context_precision(["a", "b", "c"], ["a", "b"]) == 2 / 3
    assert c.context_recall(["a", "b", "c"], ["a", "b", "z"]) == 2 / 3
    assert c.context_precision([], ["a"]) is None
    assert c.context_recall(["a"], []) is None
    f1 = c.context_f1(["a", "b"], ["a"])
    assert round(f1, 4) == round(2 * 0.5 * 1.0 / 1.5, 4)


def test_entity_coverage():
    texts = ["The CNSS registration certificate", "Directeur General"]
    assert c.context_entity_coverage(texts, ["CNSS", "Directeur", "ACME"]) == 2 / 3
    assert c.context_entity_coverage(texts, []) is None  # not applicable


def test_duplicate_and_redundancy():
    assert c.duplicate_chunk_rate(["a", "a", "b"]) == 1 / 3
    assert c.duplicate_chunk_rate([]) is None
    chunks = [_chunk("a", content_hash="h1"), _chunk("b", content_hash="h1"), _chunk("c", content_hash="h2")]
    assert c.chunk_redundancy_rate(chunks) == 1 / 3  # b duplicates a's content_hash


def test_source_diversity_one_and_many():
    one = [_chunk("a", source_id="s1"), _chunk("b", source_id="s1")]
    many = [_chunk("a", source_id="s1"), _chunk("b", source_id="s2")]
    assert c.unique_source_count(one) == 1
    assert c.source_diversity_score(one) == 0.5
    assert c.source_diversity_score(many) == 1.0
    assert c.source_diversity_score([]) is None


def test_similarity_handles_missing():
    chunks = [_chunk("a", sim=0.9), _chunk("b", sim=None), _chunk("c", sim=0.5)]
    assert c.average_similarity(chunks) == 0.7
    assert c.min_similarity(chunks) == 0.5
    assert c.max_similarity(chunks) == 0.9
    assert c.average_similarity([_chunk("x")]) is None  # all missing


def test_context_metrics_bundle():
    chunks = [_chunk("a", sim=0.9, source_id="s1", content="x"), _chunk("b", sim=0.8, source_id="s2", content="y")]
    out = c.context_metrics(chunks, ["a"])
    assert out["context_precision"] == 0.5
    assert out["unique_source_count"] == 2
    assert round(out["average_similarity"], 4) == 0.85
