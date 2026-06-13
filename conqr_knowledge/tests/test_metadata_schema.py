"""S2-1 unit tests — canonical metadata schema + validation (AC1-AC6).

Pure unit tests; no RAGFlow stack required.
"""

import pytest

from conqr_knowledge.metadata import (
    KnowledgeMetadata,
    LifecycleState,
    MetadataValidationError,
    ProductScope,
    Sensitivity,
    SourceOwner,
    SourceType,
    SyncMode,
    SyncStatus,
    Visibility,
    to_meta_fields,
    validate_metadata,
)

VALID = {
    "tenant_id": "tenant_demo",
    "workspace_id": "ws_main",
    "product_scope": "knowledge",
    "source_owner": "conqr_knowledge",
    "source_type": "uploaded_file",
    "created_by": "user_1",
}

REQUIRED_FIELDS = ["tenant_id", "workspace_id", "product_scope", "source_owner", "source_type", "created_by"]


def test_valid_minimal_is_accepted():
    md = validate_metadata(VALID)
    assert isinstance(md, KnowledgeMetadata)
    assert md.tenant_id == "tenant_demo"


# AC4 — omitted optionals get safe defaults
def test_defaults_applied():
    md = validate_metadata(VALID)
    assert md.sync_mode is SyncMode.native
    assert md.sync_status is SyncStatus.synced
    assert md.lifecycle_state is LifecycleState.draft  # never silently published
    assert md.visibility is Visibility.private  # never silently shared
    assert md.sensitivity is Sensitivity.internal
    assert md.version == 1
    assert md.tags == []


# AC1 — missing required field is rejected, naming the field
@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_missing_required_rejected(field):
    raw = {k: v for k, v in VALID.items() if k != field}
    with pytest.raises(MetadataValidationError) as exc:
        validate_metadata(raw)
    assert any(field == e["field"] for e in exc.value.errors)


# AC2 — unknown enum value is rejected
@pytest.mark.parametrize(
    "field,bad",
    [
        ("product_scope", "banana"),
        ("source_owner", "dropbox_clone"),
        ("source_type", "spreadsheet"),
        ("sync_mode", "telepathy"),
        ("lifecycle_state", "live"),
        ("visibility", "global"),
        ("sensitivity", "secret"),
    ],
)
def test_unknown_enum_rejected(field, bad):
    raw = {**VALID, field: bad}
    with pytest.raises(MetadataValidationError) as exc:
        validate_metadata(raw)
    assert any(field == e["field"] for e in exc.value.errors)


# AC3 — unknown key is rejected (extra="forbid")
def test_unknown_key_rejected():
    raw = {**VALID, "foo": "bar"}
    with pytest.raises(MetadataValidationError) as exc:
        validate_metadata(raw)
    assert any("foo" in e["field"] for e in exc.value.errors)


# AC2 (positive) — every declared enum member is accepted
@pytest.mark.parametrize("member", list(ProductScope))
def test_all_product_scopes_accepted(member):
    assert validate_metadata({**VALID, "product_scope": member.value}).product_scope is member


@pytest.mark.parametrize("member", list(SourceOwner))
def test_all_source_owners_accepted(member):
    assert validate_metadata({**VALID, "source_owner": member.value}).source_owner is member


@pytest.mark.parametrize("member", list(SourceType))
def test_all_source_types_accepted(member):
    assert validate_metadata({**VALID, "source_type": member.value}).source_type is member


@pytest.mark.parametrize("member", list(LifecycleState))
def test_all_lifecycle_states_accepted(member):
    assert validate_metadata({**VALID, "lifecycle_state": member.value}).lifecycle_state is member


# AC6 — source_url validation
def test_source_url_valid_accepted():
    md = validate_metadata({**VALID, "source_url": "https://conqrai.atlassian.net/wiki/x/123"})
    assert str(md.source_url).startswith("https://")


def test_source_url_absent_allowed():
    assert validate_metadata(VALID).source_url is None


def test_source_url_malformed_rejected():
    with pytest.raises(MetadataValidationError) as exc:
        validate_metadata({**VALID, "source_url": "not a url"})
    assert any("source_url" == e["field"] for e in exc.value.errors)


# AC5 — flatten to RAGFlow meta_fields
def test_to_meta_fields_is_flat_and_stringy():
    md = validate_metadata(
        {
            **VALID,
            "lifecycle_state": "published",
            "tags": ["hr", "leave"],
            "source_url": "https://example.com/doc",
            "version": 3,
        }
    )
    mf = to_meta_fields(md)
    # enums flattened to their string values
    assert mf["product_scope"] == "knowledge"
    assert mf["lifecycle_state"] == "published"
    assert mf["visibility"] == "private"
    # lists preserved, url stringified, ints preserved, no None values
    assert mf["tags"] == ["hr", "leave"]
    assert mf["source_url"] == "https://example.com/doc"
    assert mf["version"] == 3
    assert all(v is not None for v in mf.values())
    assert "owner" not in mf  # None-valued optionals dropped


def test_roundtrip_meta_fields_keys():
    mf = to_meta_fields(validate_metadata(VALID))
    for required in REQUIRED_FIELDS:
        assert required in mf
    # safe defaults present in the flattened form
    assert mf["lifecycle_state"] == "draft"
    assert mf["sync_mode"] == "native"
