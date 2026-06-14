"""Eval dataset loading, the additive case schema, and validation.

A :class:`CaseView` is the single accessor for every (old or new) case field, so
the scorer/report never reach into raw dicts. New optional fields (section 16)
are read from ``metadata`` first, then the case top level, so the existing 43
cases keep working untouched. :func:`validate_dataset` powers ``--dry-run``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from conqr_knowledge.eval.metrics.leakage import DIMENSION_TO_KEY, leakage_dimension
from conqr_knowledge.metadata.enums import (
    LifecycleState,
    ProductScope,
    Sensitivity,
    SourceOwner,
    SourceType,
    Visibility,
)

CASE_TYPES = {"positive", "leakage", "no_evidence", "robustness"}
QUERY_TYPES = {
    "exact",
    "semantic",
    "vague",
    "multi_hop",
    "wrong_scope",
    "no_evidence",
    "multilingual",
    "empty",
    "long",
    "special_character",
    "low_similarity",
    "ambiguous",
}

# enum fields validated softly against the taxonomy when present in metadata
_ENUM_VALIDATORS = {
    "product_scope": {e.value for e in ProductScope},
    "source_owner": {e.value for e in SourceOwner},
    "source_type": {e.value for e in SourceType},
    "lifecycle_state": {e.value for e in LifecycleState},
    "sensitivity": {e.value for e in Sensitivity},
    "expected_visibility": {e.value for e in Visibility},
}


def load_dataset(path: str | Path) -> list[dict]:
    """Return the raw ``cases`` list from a dataset JSON file."""
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("cases", [])


def load_dataset_meta(path: str | Path) -> dict:
    """Return the dataset header (``dataset`` block: name/description/version)."""
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("dataset", {})


@dataclass(frozen=True)
class CaseView:
    """Typed, defaulted view over one raw eval case (old or new schema)."""

    raw: dict
    index: int

    @property
    def metadata(self) -> dict:
        return self.raw.get("metadata", {}) or {}

    def _get(self, key: str, default: Any = None) -> Any:
        meta = self.metadata
        if key in meta:
            return meta[key]
        return self.raw.get(key, default)

    # --- identity ---
    @property
    def case_id(self) -> str:
        return str(self._get("case_id") or f"case-{self.index:03d}")

    @property
    def question(self) -> str:
        return self.raw.get("question", "") or ""

    @property
    def reference_answer(self) -> str | None:
        return self.raw.get("reference_answer") or None

    # --- ground truth ---
    @property
    def relevant_chunk_ids(self) -> list[str]:
        return list(self.raw.get("relevant_chunk_ids") or [])

    @property
    def relevant_doc_ids(self) -> list[str]:
        return list(self.raw.get("relevant_doc_ids") or [])

    @property
    def graded_relevance(self) -> dict[str, float] | None:
        gr = self._get("graded_relevance")
        return {str(k): float(v) for k, v in gr.items()} if isinstance(gr, dict) else None

    # --- classification ---
    @property
    def expect_empty(self) -> bool:
        return bool(self._get("expect_empty"))

    @property
    def negative_kind(self) -> str | None:
        return self.metadata.get("negative_kind")

    @property
    def case_type(self) -> str:
        """Product taxonomy: positive | leakage | no_evidence | robustness."""
        if self.negative_kind == "insufficient_evidence":
            return "no_evidence"
        ct = self._get("case_type")
        if ct == "robustness":
            return "robustness"
        if ct == "leakage" or self.expect_empty:
            return "leakage"
        return ct or "positive"

    @property
    def kind(self) -> str:
        """Scoring class: positive | isolation | insufficient_evidence."""
        if self.negative_kind == "insufficient_evidence":
            return "insufficient_evidence"
        if self._get("case_type") == "leakage" or self.expect_empty:
            return "isolation"
        return "positive"

    @property
    def leakage_dimension(self) -> str | None:
        return leakage_dimension(self.metadata) if self.kind == "isolation" else None

    # --- query / context attributes ---
    @property
    def query_type(self) -> str | None:
        return self._get("query_type")

    @property
    def difficulty(self) -> str | None:
        return self._get("difficulty")

    @property
    def lang(self) -> str | None:
        return self._get("lang")

    @property
    def requires_citation(self) -> bool:
        return bool(self._get("requires_citation"))

    @property
    def expected_refusal(self) -> bool:
        return bool(self._get("expected_refusal")) or self.kind == "insufficient_evidence"

    @property
    def expected_entities(self) -> list[str]:
        return list(self._get("expected_entities") or [])

    @property
    def expected_source_owners(self) -> list[str]:
        return list(self._get("expected_source_owners") or [])

    @property
    def expected_source_types(self) -> list[str]:
        return list(self._get("expected_source_types") or [])

    @property
    def expected_answer_contains(self) -> list[str]:
        return list(self._get("expected_answer_contains") or [])

    @property
    def expected_answer_not_contains(self) -> list[str]:
        return list(self._get("expected_answer_not_contains") or [])

    @property
    def target_filters(self) -> dict:
        return dict(self._get("target_filters") or self.metadata.get("query_filters") or {})

    @property
    def notes(self) -> str | None:
        return self._get("notes") or self.metadata.get("note")

    # --- taxonomy passthrough (used by breakdowns) ---
    @property
    def product_scope(self) -> str | None:
        return self.metadata.get("product_scope")

    @property
    def source_owner(self) -> str | None:
        return self.metadata.get("source_owner")

    @property
    def source_type(self) -> str | None:
        return self.metadata.get("source_type")

    @property
    def expected_tenant(self) -> str | None:
        return self.metadata.get("expected_tenant")

    @property
    def expected_visibility(self) -> str | None:
        return self.metadata.get("expected_visibility")

    @property
    def sensitivity(self) -> str | None:
        return self.metadata.get("sensitivity")

    @property
    def lifecycle_state(self) -> str | None:
        return self.metadata.get("lifecycle_state")

    # --- expected source-field constraints for citation_source_accuracy ---
    def expected_citation_sources(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        owners = self.expected_source_owners or ([self.source_owner] if self.source_owner else [])
        if owners:
            out["source_owner"] = owners
        types = self.expected_source_types or ([self.source_type] if self.source_type else [])
        if types:
            out["source_type"] = types
        return out


def iter_views(cases: Sequence[dict]) -> Iterator[CaseView]:
    for i, c in enumerate(cases):
        yield CaseView(raw=c, index=i)


def validate_dataset(cases: Sequence[dict]) -> list[dict]:
    """Structural + taxonomy validation. Returns ``{index, case_id, field, message, severity}``.

    ``severity`` is ``error`` (blocks ``--dry-run``) or ``warning`` (advisory).
    The existing 43 cases produce no errors.
    """
    issues: list[dict] = []

    def add(view: CaseView, field: str, message: str, severity: str = "error") -> None:
        issues.append(
            {"index": view.index, "case_id": view.case_id, "field": field, "message": message, "severity": severity}
        )

    for view in iter_views(cases):
        if not isinstance(view.question, str) or not view.question.strip():
            add(view, "question", "missing or empty question")
        for fld in ("relevant_chunk_ids", "relevant_doc_ids"):
            val = view.raw.get(fld, [])
            if val is not None and not isinstance(val, list):
                add(view, fld, "must be a list")
        if view.raw.get("case_type") and view.raw.get("case_type") not in ("positive", "leakage", "robustness"):
            # metadata.case_type only uses positive/leakage today; tolerate extras as warning
            add(view, "case_type", f"unknown case_type {view.raw.get('case_type')!r}", "warning")
        if view._get("query_type") and view.query_type not in QUERY_TYPES:
            add(view, "query_type", f"unknown query_type {view.query_type!r}", "warning")
        for field, allowed in _ENUM_VALIDATORS.items():
            val = view.metadata.get(field)
            if val is not None and str(val) not in allowed:
                add(view, field, f"invalid taxonomy value {val!r}")
        gr = view.raw.get("graded_relevance") or view.metadata.get("graded_relevance")
        if gr is not None and not isinstance(gr, dict):
            add(view, "graded_relevance", "must be a mapping id -> gain")
        # leakage cases must declare a recognisable isolation dimension
        if view.kind == "isolation":
            dim = view.leakage_dimension
            if dim not in DIMENSION_TO_KEY:
                add(view, "leakage_dimension", f"unrecognised leakage dimension {dim!r}", "warning")
    return issues


def dataset_summary(cases: Sequence[dict]) -> dict:
    """Counts by case_type / product_scope / source_owner / lang / difficulty (for the report)."""
    views = list(iter_views(cases))

    def counts(attr: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for v in views:
            key = getattr(v, attr)
            if key is not None:
                out[key] = out.get(key, 0) + 1
        return out

    return {
        "n_cases": len(views),
        "by_case_type": counts("case_type"),
        "by_product_scope": counts("product_scope"),
        "by_source_owner": counts("source_owner"),
        "by_lang": counts("lang"),
        "by_difficulty": counts("difficulty"),
    }
