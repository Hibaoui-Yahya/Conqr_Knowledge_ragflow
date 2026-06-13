"""S2-3 unit tests — filter construction (the leakage-enforcement core)."""

import pytest
from pydantic import ValidationError

from conqr_knowledge.gateway.filters import (
    build_query_conditions,
    clearance_set,
    mandatory_conditions,
    scope_condition_sets,
    to_metadata_condition,
)
from conqr_knowledge.gateway.models import Principal, RetrieveRequest
from conqr_knowledge.metadata.enums import LifecycleState, Sensitivity, SourceOwner


def _names(conds):
    return [c["name"] for c in conds]


def _by_name(conds, name):
    return next(c for c in conds if c["name"] == name)


def test_mandatory_conditions_present(alice):
    conds = mandatory_conditions(alice)
    assert {"tenant_id", "lifecycle_state", "sensitivity"} <= set(_names(conds))
    assert _by_name(conds, "tenant_id") == {"name": "tenant_id", "comparison_operator": "=", "value": "tenant_demo"}


def test_default_is_published_only(alice):
    conds = mandatory_conditions(alice)
    assert _by_name(conds, "lifecycle_state")["value"] == ["published"]


def test_allow_states_override(alice):
    conds = mandatory_conditions(alice, allow_states=[LifecycleState.published, LifecycleState.approved])
    assert _by_name(conds, "lifecycle_state")["value"] == ["published", "approved"]


def test_clearance_set_internal():
    assert clearance_set(Sensitivity.internal) == ["public", "internal"]


def test_clearance_set_restricted_includes_all():
    assert clearance_set(Sensitivity.restricted) == ["public", "internal", "confidential", "restricted"]


def test_clearance_set_public_minimal():
    assert clearance_set(Sensitivity.public) == ["public"]


def test_logic_is_always_and(alice):
    mc = to_metadata_condition(mandatory_conditions(alice))
    assert mc["logic"] == "and"


def test_scope_sets_full_principal(alice):
    # tenant + private + workspace + team
    assert len(scope_condition_sets(alice)) == 4


def test_scope_sets_minimal_principal():
    p = Principal(tenant_id="t", user_id="u")  # no team, no workspace
    # tenant + private only
    assert len(scope_condition_sets(p)) == 2


def test_every_query_set_carries_tenant_filter(alice):
    req = RetrieveRequest(question="x")
    for conds in build_query_conditions(alice, req):
        tenant_cond = _by_name(conds, "tenant_id")
        assert tenant_cond["value"] == "tenant_demo"  # caller cannot remove it


def test_allowed_source_owners_enforced():
    p = Principal(tenant_id="t", user_id="u", allowed_source_owners=[SourceOwner.conqr_knowledge])
    conds = mandatory_conditions(p)
    so = _by_name(conds, "source_owner")
    assert so == {"name": "source_owner", "comparison_operator": "in", "value": ["conqr_knowledge"]}


def test_request_cannot_inject_isolation_fields():
    # extra="forbid": a caller cannot smuggle tenant_id / lifecycle_state / sensitivity
    with pytest.raises(ValidationError):
        RetrieveRequest(question="x", tenant_id="evil")
    with pytest.raises(ValidationError):
        RetrieveRequest(question="x", lifecycle_state="draft")
    with pytest.raises(ValidationError):
        RetrieveRequest(question="x", sensitivity="restricted")


def test_request_narrowing_conditions_added(alice):
    from conqr_knowledge.metadata.enums import ProductScope, SourceType

    req = RetrieveRequest(
        question="x", product_scope=[ProductScope.knowledge], source_type=[SourceType.manual_note], tags=["hr"]
    )
    conds = build_query_conditions(alice, req)[0]
    assert _by_name(conds, "product_scope")["value"] == ["knowledge"]
    assert _by_name(conds, "source_type")["value"] == ["manual_note"]
    assert _by_name(conds, "tags") == {"name": "tags", "comparison_operator": "in", "value": ["hr"]}
