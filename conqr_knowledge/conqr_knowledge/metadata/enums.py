"""Canonical taxonomy enums (ADR-6 / T10b).

Single source of truth. The eval dataset, the Gateway filters, and the UI all
reference these. Values are the exact strings stored in RAGFlow `meta_fields`
and used in `metadata_condition` filters.
"""

from enum import Enum


class _StrEnum(str, Enum):
    """str-valued Enum so members serialise to their plain string value."""

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.value


class ProductScope(_StrEnum):
    knowledge = "knowledge"  # standalone Conqr Knowledge
    hub = "hub"
    crm = "crm"
    time = "time"
    top_talent = "top_talent"
    shared = "shared"


class SourceOwner(_StrEnum):
    conqr_knowledge = "conqr_knowledge"
    conqr_hub = "conqr_hub"
    conqr_crm = "conqr_crm"
    conqr_time = "conqr_time"
    conqr_top_talent = "conqr_top_talent"
    confluence = "confluence"
    notion = "notion"
    sharepoint = "sharepoint"
    google_drive = "google_drive"
    onedrive = "onedrive"
    website = "website"
    api = "api"
    external_kb = "external_kb"
    other = "other"


class SourceType(_StrEnum):
    knowledge_doc = "knowledge_doc"
    manual_note = "manual_note"
    uploaded_file = "uploaded_file"
    agent_knowledge = "agent_knowledge"
    hub_page = "hub_page"
    crm_lesson = "crm_lesson"
    crm_account = "crm_account"
    time_policy = "time_policy"
    talent_doc = "talent_doc"
    confluence_page = "confluence_page"
    notion_page = "notion_page"
    sharepoint_doc = "sharepoint_doc"
    drive_file = "drive_file"
    website_page = "website_page"
    api_record = "api_record"
    external_kb_article = "external_kb_article"


class SyncMode(_StrEnum):
    native = "native"
    push = "push"
    pull = "pull"
    scheduled = "scheduled"
    manual_import = "manual_import"


class SyncStatus(_StrEnum):
    synced = "synced"
    pending = "pending"
    failed = "failed"
    deleted = "deleted"
    archived = "archived"


class LifecycleState(_StrEnum):
    draft = "draft"
    in_review = "in_review"
    approved = "approved"
    published = "published"
    archived = "archived"
    deprecated = "deprecated"


class Visibility(_StrEnum):
    private = "private"
    team = "team"
    workspace = "workspace"
    tenant = "tenant"


class Sensitivity(_StrEnum):
    public = "public"
    internal = "internal"
    confidential = "confidential"
    restricted = "restricted"
