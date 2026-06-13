"""Validation entry points used by the Gateway write path.

`validate_metadata` is the gate every write must pass. `to_meta_fields`
flattens a validated model into the plain `{str: str|list}` shape RAGFlow
stores in `meta_fields` and filters on via `metadata_condition`.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import ValidationError

from conqr_knowledge.metadata.schema import KnowledgeMetadata

# Optional fields that receive a safe default if omitted. Required fields are
# intentionally absent here so that omitting them still raises.
_DEFAULTS: dict[str, Any] = {
    "sync_mode": "native",
    "sync_status": "synced",
    "lifecycle_state": "draft",
    "visibility": "private",
    "sensitivity": "internal",
    "version": 1,
    "tags": [],
}


class MetadataValidationError(ValueError):
    """Raised when metadata fails the taxonomy contract.

    `errors` is a list of `{field, message, type}` dicts suitable for a 422
    response body.
    """

    def __init__(self, errors: list[dict[str, Any]]):
        self.errors = errors
        summary = "; ".join(f"{e['field']}: {e['message']}" for e in errors)
        super().__init__(f"invalid knowledge metadata: {summary}")


def apply_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of `raw` with missing OPTIONAL fields defaulted.

    Does not invent required fields (so validation still rejects their
    absence). Explicit `None` is left as-is and will be rejected by validation
    where the field is non-nullable.
    """
    out = dict(raw)
    for key, default in _DEFAULTS.items():
        if key not in out:
            out[key] = list(default) if isinstance(default, list) else default
    return out


def validate_metadata(raw: dict[str, Any], *, fill_defaults: bool = True) -> KnowledgeMetadata:
    """Validate raw metadata against the taxonomy.

    Rejects: missing required fields, unknown enum values, unknown keys
    (`extra="forbid"`), and malformed `source_url`. Applies safe defaults for
    omitted optional fields when `fill_defaults` is True.
    """
    data = apply_defaults(raw) if fill_defaults else raw
    try:
        return KnowledgeMetadata(**data)
    except ValidationError as exc:
        errors = [
            {
                "field": ".".join(str(p) for p in e.get("loc", ())) or "<root>",
                "message": e.get("msg", "invalid"),
                "type": e.get("type", "value_error"),
            }
            for e in exc.errors()
        ]
        raise MetadataValidationError(errors) from exc


def to_meta_fields(md: KnowledgeMetadata) -> dict[str, Any]:
    """Flatten a validated model to RAGFlow `meta_fields`.

    Enums -> their string value, datetimes -> ISO-8601, URLs -> str, `None`
    dropped, `tags` kept as a list. The result is what gets PATCHed to
    `/api/v1/datasets/{id}/documents/{id}` and matched by `metadata_condition`.
    """
    out: dict[str, Any] = {}
    for key, value in md.model_dump().items():
        if value is None:
            continue
        if isinstance(value, Enum):
            out[key] = value.value
        elif isinstance(value, datetime):
            out[key] = value.isoformat()
        elif isinstance(value, list):
            out[key] = [v.value if isinstance(v, Enum) else str(v) for v in value]
        else:
            out[key] = value
    # source_url is an HttpUrl/Url object after dump in some pydantic versions
    if "source_url" in out:
        out["source_url"] = str(out["source_url"])
    return out
