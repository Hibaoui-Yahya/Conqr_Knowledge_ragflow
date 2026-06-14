#!/usr/bin/env python
"""Produce the *live* eval dataset by substituting placeholder ids with real ones.

The committed eval set (``conqrai_retrieval_eval.json``) carries placeholder
ground-truth ids (``doc_*`` / ``chk_*``). Seeding writes a placeholder->real id
map (``scripts/eval_id_map.json``). This script applies that map to produce
``scripts/conqrai_eval.live.json`` — the dataset the live baseline actually runs
against.

Contract (matches how the first live baseline was built):
  * a mapped ``relevant_doc_id`` / ``relevant_chunk_id`` is replaced by its real id;
  * an UNMAPPED placeholder is DROPPED (so its case's recall is ``None`` and is
    excluded from the recall average rather than counted as a guaranteed miss).

After re-seeding the expanded corpus (all 31 positive cases get real chunk ids),
re-running this script makes recall measurable over all 31 positive cases.

Pure file transform — no RAGFlow calls. Reports how many positive cases became
measurable so the coverage claim is auditable.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_DATASET = _ROOT / "ragflow" / "test" / "data" / "conqrai_eval" / "conqrai_retrieval_eval.json"
_DEFAULT_MAP = _ROOT / "scripts" / "eval_id_map.json"
_DEFAULT_OUT = _ROOT / "scripts" / "conqrai_eval.live.json"


def _is_positive(case: dict) -> bool:
    m = case.get("metadata", {}) or {}
    if m.get("negative_kind") == "insufficient_evidence":
        return False
    return not (m.get("case_type") == "leakage" or m.get("expect_empty"))


def apply_map(dataset: dict, docs_map: dict, chunks_map: dict) -> tuple[dict, dict]:
    """Return (live_dataset, stats). Mapped ids substituted, unmapped dropped."""
    out = json.loads(json.dumps(dataset))  # deep copy
    dropped_docs: list[str] = []
    dropped_chunks: list[str] = []
    measurable = 0
    positives = 0

    for case in out.get("cases", []):
        doc_ids = case.get("relevant_doc_ids") or []
        chunk_ids = case.get("relevant_chunk_ids") or []
        new_docs, new_chunks = [], []
        for d in doc_ids:
            (new_docs if docs_map.get(d) else dropped_docs).append(docs_map.get(d, d))
        for c in chunk_ids:
            (new_chunks if chunks_map.get(c) else dropped_chunks).append(chunks_map.get(c, c))
        case["relevant_doc_ids"] = new_docs
        case["relevant_chunk_ids"] = new_chunks
        if _is_positive(case):
            positives += 1
            if new_chunks:
                measurable += 1

    stats = {
        "n_cases": len(out.get("cases", [])),
        "n_positive": positives,
        "n_positive_measurable": measurable,
        "dropped_doc_placeholders": [d for d in dropped_docs if str(d).startswith("doc_")],
        "dropped_chunk_placeholders": [c for c in dropped_chunks if str(c).startswith("chk_")],
    }
    return out, stats


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Apply the placeholder->real id map to produce the live eval dataset.")
    p.add_argument("--dataset", default=str(_DEFAULT_DATASET), help="placeholder eval dataset JSON")
    p.add_argument("--map", default=str(_DEFAULT_MAP), help="placeholder->real id map (from seeding)")
    p.add_argument("--out", default=str(_DEFAULT_OUT), help="output live dataset JSON")
    args = p.parse_args(argv)

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    id_map = json.loads(Path(args.map).read_text(encoding="utf-8"))
    docs_map = {k: v for k, v in (id_map.get("docs") or {}).items() if v}
    chunks_map = {k: v for k, v in (id_map.get("chunks") or {}).items() if v}

    if id_map.get("_status", "").startswith("PENDING"):
        print("ERROR: id map is PENDING (no live ids yet). Seed the corpus first.", file=sys.stderr)
        return 2

    live, stats = apply_map(dataset, docs_map, chunks_map)
    Path(args.out).write_text(json.dumps(live, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote live dataset -> {args.out}")
    print(f"  cases={stats['n_cases']} positive={stats['n_positive']} "
          f"measurable={stats['n_positive_measurable']}/{stats['n_positive']}")
    if stats["dropped_chunk_placeholders"]:
        print(f"  UNMAPPED (dropped) chunk placeholders: {stats['dropped_chunk_placeholders']}")
        print("  -> these positive cases are NOT yet measurable; re-seed those docs to map them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
