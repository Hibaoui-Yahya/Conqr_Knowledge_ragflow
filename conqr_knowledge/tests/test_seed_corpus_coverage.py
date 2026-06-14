"""Sprint 2.8 — seed corpus now covers all 31 positive cases; id-map transform.

Proves (offline) that after re-seeding the expanded corpus, recall is measurable
over all 31 positive cases (not 19), and that apply_id_map drops unmapped
placeholders exactly as the live build does.
"""

import importlib.util
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_DATASET = _ROOT / "ragflow" / "test" / "data" / "conqrai_eval" / "conqrai_retrieval_eval.json"
_SCRIPTS = _ROOT / "scripts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed():
    return _load("seed_conqr_eval_corpus", _SCRIPTS / "seed_conqr_eval_corpus.py")


def _apply():
    return _load("apply_id_map", _SCRIPTS / "apply_id_map.py")


def _positive_cases():
    cases = json.loads(_DATASET.read_text(encoding="utf-8"))["cases"]
    out = []
    for c in cases:
        m = c.get("metadata", {})
        if m.get("negative_kind") == "insufficient_evidence":
            continue
        if m.get("case_type") == "leakage" or m.get("expect_empty"):
            continue
        out.append(c)
    return out


def test_corpus_covers_every_positive_case():
    seed = _seed()
    corpus_chunks = {ch for d in seed.CORPUS for ch in d["chunks"]}
    positives = _positive_cases()
    assert len(positives) == 31
    uncovered = [
        c["question"]
        for c in positives
        if not (set(c.get("relevant_chunk_ids") or []) & corpus_chunks)
    ]
    assert uncovered == [], f"positive cases with no seeded chunk: {uncovered}"


def test_apply_id_map_full_map_makes_all_31_measurable():
    seed, apply = _seed(), _apply()
    dataset = json.loads(_DATASET.read_text(encoding="utf-8"))
    # synthesise a full placeholder->real map from the corpus (1 fake real id each)
    docs_map = {d["doc"]: f"real_{d['doc']}" for d in seed.CORPUS}
    chunks_map = {ch: f"real_{ch}" for d in seed.CORPUS for ch in d["chunks"]}
    live, stats = apply.apply_map(dataset, docs_map, chunks_map)
    assert stats["n_positive"] == 31
    assert stats["n_positive_measurable"] == 31
    assert stats["dropped_chunk_placeholders"] == []


def test_apply_id_map_drops_unmapped_placeholders():
    apply = _apply()
    dataset = {
        "cases": [
            {"question": "q", "relevant_doc_ids": ["doc_a"], "relevant_chunk_ids": ["chk_a", "chk_unmapped"],
             "metadata": {"case_type": "positive"}},
        ]
    }
    live, stats = apply.apply_map(dataset, {"doc_a": "REAL_DOC"}, {"chk_a": "REAL_CHK"})
    case = live["cases"][0]
    assert case["relevant_chunk_ids"] == ["REAL_CHK"]  # unmapped dropped
    assert case["relevant_doc_ids"] == ["REAL_DOC"]
    assert stats["dropped_chunk_placeholders"] == ["chk_unmapped"]
    assert stats["n_positive_measurable"] == 1
