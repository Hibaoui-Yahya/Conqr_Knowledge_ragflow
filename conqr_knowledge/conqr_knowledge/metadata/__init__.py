"""Canonical Conqr Knowledge metadata taxonomy (ADR-6) and its validation.

RAGFlow stores document metadata as free-form JSON with no validation; this
module is the single source of truth for the taxonomy and enforces it before
anything is written to the engine.
"""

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
from conqr_knowledge.metadata.validate import (
    MetadataValidationError,
    apply_defaults,
    to_meta_fields,
    validate_metadata,
)

__all__ = [
    "LifecycleState",
    "ProductScope",
    "Sensitivity",
    "SourceOwner",
    "SourceType",
    "SyncMode",
    "SyncStatus",
    "Visibility",
    "KnowledgeMetadata",
    "MetadataValidationError",
    "apply_defaults",
    "to_meta_fields",
    "validate_metadata",
]
