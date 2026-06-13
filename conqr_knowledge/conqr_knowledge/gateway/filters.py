"""Filter construction — the leakage-enforcement core.

Every retrieval carries three MANDATORY guards as flat AND conditions:
`tenant_id`, `lifecycle_state` (published-only by default), and `sensitivity`
(bounded by the principal's clearance). Visibility (private/team/workspace/
tenant) is a disjunction-of-conjunctions that RAGFlow's flat condition list
cannot express in one query, so it is split into one condition-set per scope
the principal is entitled to (the retrieval layer issues one call per set and
merges). The caller never supplies conditions; the Gateway builds them all.
"""

from __future__ import annotations

from conqr_knowledge.gateway.models import Principal, RetrieveRequest
from conqr_knowledge.metadata.enums import LifecycleState, Sensitivity, Visibility

# clearance ladder: a principal may see sensitivities at or below their level
_CLEARANCE_LADDER = [
    Sensitivity.public,
    Sensitivity.internal,
    Sensitivity.confidential,
    Sensitivity.restricted,
]


def clearance_set(clearance: Sensitivity) -> list[str]:
    """Sensitivities a principal at `clearance` may retrieve (inclusive)."""
    idx = _CLEARANCE_LADDER.index(clearance)
    return [s.value for s in _CLEARANCE_LADDER[: idx + 1]]


def _cond(name: str, op: str, value) -> dict:
    return {"name": name, "comparison_operator": op, "value": value}


def mandatory_conditions(principal: Principal, allow_states: list[LifecycleState] | None = None) -> list[dict]:
    """Guards that are present on EVERY retrieval and cannot be removed by a caller.

    `allow_states` is an internal override (never bound from the public request);
    when None, retrieval is published-only.
    """
    states = [s.value for s in (allow_states or [LifecycleState.published])]
    conds = [
        _cond("tenant_id", "=", principal.tenant_id),
        _cond("lifecycle_state", "in", states),
        _cond("sensitivity", "in", clearance_set(principal.clearance)),
    ]
    if principal.allowed_source_owners is not None:
        conds.append(_cond("source_owner", "in", [s.value for s in principal.allowed_source_owners]))
    return conds


def request_conditions(req: RetrieveRequest) -> list[dict]:
    """Optional, caller-supplied NARROWING filters (can only restrict, never widen)."""
    out: list[dict] = []
    if req.product_scope:
        out.append(_cond("product_scope", "in", [p.value for p in req.product_scope]))
    if req.source_owner:
        out.append(_cond("source_owner", "in", [s.value for s in req.source_owner]))
    if req.source_type:
        out.append(_cond("source_type", "in", [s.value for s in req.source_type]))
    if req.tags:
        out.append(_cond("tags", "in", list(req.tags)))
    return out


def scope_condition_sets(principal: Principal) -> list[list[dict]]:
    """One pure-AND condition set per visibility scope the principal holds.

    Each set is individually expressible in a single RAGFlow call; the union of
    their results is the leak-safe, complete visibility semantics.
    """
    sets: list[list[dict]] = [
        # tenant-wide content is visible to every member of the tenant
        [_cond("visibility", "=", Visibility.tenant.value)],
        # the principal's own private content
        [_cond("visibility", "=", Visibility.private.value), _cond("owner", "=", principal.user_id)],
    ]
    if principal.workspace_id:
        sets.append(
            [
                _cond("visibility", "=", Visibility.workspace.value),
                _cond("workspace_id", "=", principal.workspace_id),
            ]
        )
    if principal.team:
        sets.append([_cond("visibility", "=", Visibility.team.value), _cond("team", "=", principal.team)])
    return sets


def build_query_conditions(
    principal: Principal, req: RetrieveRequest, allow_states: list[LifecycleState] | None = None
) -> list[list[dict]]:
    """Full condition sets: mandatory + caller-narrowing + one per visibility scope."""
    base = mandatory_conditions(principal, allow_states) + request_conditions(req)
    return [base + scope for scope in scope_condition_sets(principal)]


def to_metadata_condition(conditions: list[dict]) -> dict:
    """Wrap a flat condition list with a top-level AND (never OR at the top)."""
    return {"conditions": conditions, "logic": "and"}
