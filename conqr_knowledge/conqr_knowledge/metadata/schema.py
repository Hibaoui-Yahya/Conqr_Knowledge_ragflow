"""The canonical `KnowledgeMetadata` model (ADR-6 / T10b).

`extra="forbid"` makes unknown keys an error — RAGFlow accepts arbitrary
metadata, so this model is where the taxonomy is actually enforced.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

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


class KnowledgeMetadata(BaseModel):
    """Validated taxonomy for one knowledge object (document).

    Required fields have no default and must be supplied. Governance/source
    fields carry safe defaults so a bare upload is never silently "published"
    or "public".
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=False)

    # --- required (identity & ownership) ---
    tenant_id: str = Field(min_length=1)
    workspace_id: str = Field(min_length=1)
    product_scope: ProductScope
    source_owner: SourceOwner
    source_type: SourceType
    created_by: str = Field(min_length=1)

    # --- governance defaults (safe-by-default) ---
    sync_mode: SyncMode = SyncMode.native
    sync_status: SyncStatus = SyncStatus.synced
    lifecycle_state: LifecycleState = LifecycleState.draft
    visibility: Visibility = Visibility.private
    sensitivity: Sensitivity = Sensitivity.internal
    version: int = Field(default=1, ge=1)
    tags: list[str] = Field(default_factory=list)

    # --- optional provenance / timestamps ---
    source_id: str | None = None
    source_url: HttpUrl | None = None
    content_hash: str | None = None
    owner: str | None = None
    team: str | None = None
    created_at: datetime | None = None
    source_updated_at: datetime | None = None
    indexed_at: datetime | None = None
