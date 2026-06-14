"""Metadata quality KPIs (group 7).

The taxonomy is reused verbatim from :mod:`conqr_knowledge.metadata` so this
module never drifts from the write-path contract. Works both on retrieved chunk
metadata and on a seeded-corpus metadata summary (any list of metadata dicts).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from conqr_knowledge.metadata.enums import (
    LifecycleState,
    ProductScope,
    Sensitivity,
    SourceOwner,
    SourceType,
    SyncMode,
    SyncStatus,
    Visibility,
)
from conqr_knowledge.metadata.schema import KnowledgeMetadata

# Required fields = schema fields with no default (single source of truth).
REQUIRED_FIELDS = tuple(name for name, f in KnowledgeMetadata.model_fields.items() if f.is_required())

# Accepted keys = every schema field, plus the sync-timestamp alias the eval
# dataset & freshness KPIs use (RAGFlow stores it; the schema models it as
# source_updated_at/indexed_at).
KNOWN_KEYS = set(KnowledgeMetadata.model_fields) | {"last_synced_at"}

# Enum fields and their valid value sets.
ENUM_FIELDS = {
    "product_scope": {e.value for e in ProductScope},
    "source_owner": {e.value for e in SourceOwner},
    "source_type": {e.value for e in SourceType},
    "sync_mode": {e.value for e in SyncMode},
    "sync_status": {e.value for e in SyncStatus},
    "lifecycle_state": {e.value for e in LifecycleState},
    "visibility": {e.value for e in Visibility},
    "sensitivity": {e.value for e in Sensitivity},
}

# Source owners whose content is external (and therefore should carry a source_url).
EXTERNAL_SOURCE_OWNERS = {e.value for e in SourceOwner if not e.value.startswith("conqr_")} - {"other"}


def _metas(items: Sequence[Mapping]) -> list[dict]:
    """Accept either chunk dicts ({metadata: {...}}) or bare metadata dicts."""
    out = []
    for it in items:
        if "metadata" in it and isinstance(it.get("metadata"), Mapping):
            out.append(dict(it["metadata"]))
        else:
            out.append(dict(it))
    return out


def metadata_completeness(items: Sequence[Mapping]) -> float | None:
    """Fraction of (chunk x required-field) cells that are present and non-empty."""
    metas = _metas(items)
    if not metas:
        return None
    total = len(metas) * len(REQUIRED_FIELDS)
    present = sum(1 for m in metas for f in REQUIRED_FIELDS if m.get(f) not in (None, ""))
    return present / total if total else None


def missing_required_metadata_count(items: Sequence[Mapping]) -> int:
    metas = _metas(items)
    return sum(1 for m in metas for f in REQUIRED_FIELDS if m.get(f) in (None, ""))


def unknown_metadata_key_count(items: Sequence[Mapping]) -> int:
    metas = _metas(items)
    return sum(1 for m in metas for k in m if k not in KNOWN_KEYS)


def enum_validity_rate(items: Sequence[Mapping]) -> float | None:
    """Fraction of present enum-field values that are valid taxonomy members. ``None`` if none present."""
    metas = _metas(items)
    total = 0
    valid = 0
    for m in metas:
        for field, allowed in ENUM_FIELDS.items():
            if field in m and m[field] is not None:
                total += 1
                if str(m[field]) in allowed:
                    valid += 1
    return valid / total if total else None


def metadata_validity_rate(items: Sequence[Mapping]) -> float | None:
    """Fraction of chunks with no invalid enum value AND no unknown key. ``None`` if empty."""
    metas = _metas(items)
    if not metas:
        return None

    def ok(m: Mapping) -> bool:
        for field, allowed in ENUM_FIELDS.items():
            if field in m and m[field] is not None and str(m[field]) not in allowed:
                return False
        return all(k in KNOWN_KEYS for k in m)

    return sum(1 for m in metas if ok(m)) / len(metas)


def _coverage(items: Sequence[Mapping], field: str) -> float | None:
    metas = _metas(items)
    if not metas:
        return None
    return sum(1 for m in metas if m.get(field) not in (None, "")) / len(metas)


def source_url_coverage(items: Sequence[Mapping]) -> float | None:
    """Among EXTERNAL-source chunks, the fraction carrying a source_url. ``None`` if none external."""
    external = [m for m in _metas(items) if m.get("source_owner") in EXTERNAL_SOURCE_OWNERS]
    if not external:
        return None
    return sum(1 for m in external if m.get("source_url") not in (None, "")) / len(external)


def content_hash_coverage(items: Sequence[Mapping]) -> float | None:
    return _coverage(items, "content_hash")


def version_coverage(items: Sequence[Mapping]) -> float | None:
    return _coverage(items, "version")


def lifecycle_state_coverage(items: Sequence[Mapping]) -> float | None:
    return _coverage(items, "lifecycle_state")


def metadata_quality_metrics(items: Sequence[Mapping]) -> dict[str, float | int | None]:
    """All group-7 KPIs over a set of chunks / metadata dicts."""
    return {
        "metadata_completeness": metadata_completeness(items),
        "metadata_validity_rate": metadata_validity_rate(items),
        "enum_validity_rate": enum_validity_rate(items),
        "missing_required_metadata_count": missing_required_metadata_count(items),
        "unknown_metadata_key_count": unknown_metadata_key_count(items),
        "source_url_coverage": source_url_coverage(items),
        "content_hash_coverage": content_hash_coverage(items),
        "version_coverage": version_coverage(items),
        "lifecycle_state_coverage": lifecycle_state_coverage(items),
    }
