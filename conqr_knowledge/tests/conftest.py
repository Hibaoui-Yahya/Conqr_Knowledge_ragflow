"""Shared fixtures: a faithful in-memory fake RAGFlow + principals/registry.

`FakeRagflowClient` mimics RAGFlow's document-level metadata filtering: it
applies the request's `metadata_condition` (logic=and) to a seeded corpus and
returns matching chunks. This lets us prove the Gateway's filter construction
is leak-safe without a live engine.
"""

from __future__ import annotations

import pytest

from conqr_knowledge.gateway.auth import StaticPrincipalResolver
from conqr_knowledge.gateway.config import TenantRegistry
from conqr_knowledge.gateway.models import Principal, RagflowTarget
from conqr_knowledge.metadata.enums import Sensitivity


def _chunk(cid: str, sim: float, meta: dict, dataset_id: str = "kb1") -> dict:
    return {
        "id": cid,
        "document_id": f"doc_{cid}",
        "document_keyword": f"Doc {cid}",
        "dataset_id": dataset_id,
        "similarity": sim,
        "positions": [[3, 0, 0, 0, 0]],
        "content": f"content {cid}",
        "metadata": meta,
    }


# Seeded corpus spanning two tenants, two workspaces, teams, owners,
# sensitivities, lifecycle states, and source owners.
CORPUS = [
    _chunk(
        "c1",
        0.90,
        {  # tenant-wide, published, internal
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
            "source_type": "knowledge_doc",
            "product_scope": "knowledge",
            "source_id": "kn-1",
            "source_url": "https://kb.conqrai.com/c1",
        },
    ),
    _chunk(
        "c2",
        0.88,
        {  # DRAFT — must be excluded by default
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "draft",
            "source_owner": "conqr_knowledge",
            "source_type": "knowledge_doc",
            "product_scope": "knowledge",
        },
    ),
    _chunk(
        "c3",
        0.80,
        {  # team=sales, confidential
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "team",
            "team": "sales",
            "sensitivity": "confidential",
            "lifecycle_state": "published",
            "source_owner": "conqr_crm",
            "source_type": "crm_account",
            "product_scope": "crm",
        },
    ),
    _chunk(
        "c4",
        0.78,
        {  # private, owner=user_alice
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "private",
            "owner": "user_alice",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
            "source_type": "manual_note",
            "product_scope": "knowledge",
        },
    ),
    _chunk(
        "c5",
        0.75,
        {  # workspace=ws_b
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_b",
            "visibility": "workspace",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
            "source_type": "knowledge_doc",
            "product_scope": "knowledge",
        },
    ),
    _chunk(
        "c6",
        0.95,
        {  # CROSS-TENANT — must never reach tenant_demo
            "tenant_id": "tenant_other",
            "workspace_id": "ws_x",
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
            "source_type": "knowledge_doc",
            "product_scope": "knowledge",
        },
    ),
    _chunk(
        "c7",
        0.70,
        {  # restricted sensitivity
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "tenant",
            "sensitivity": "restricted",
            "lifecycle_state": "published",
            "source_owner": "conqr_knowledge",
            "source_type": "knowledge_doc",
            "product_scope": "knowledge",
        },
    ),
    _chunk(
        "c8",
        0.65,
        {  # external source (confluence)
            "tenant_id": "tenant_demo",
            "workspace_id": "ws_main",
            "visibility": "tenant",
            "sensitivity": "internal",
            "lifecycle_state": "published",
            "source_owner": "confluence",
            "source_type": "confluence_page",
            "product_scope": "shared",
        },
    ),
]


class FakeRagflowClient:
    """In-memory stand-in applying metadata_condition like RAGFlow does."""

    def __init__(self, corpus: list[dict] | None = None):
        self.corpus = corpus if corpus is not None else CORPUS
        self.set_metadata_calls: list[dict] = []

    @staticmethod
    def _match(meta: dict, cond: dict) -> bool:
        actual = meta.get(cond["name"])
        op, val = cond["comparison_operator"], cond["value"]
        if op == "=":
            return actual is not None and str(actual) == str(val)
        if op == "in":
            values = {str(v) for v in val}
            if isinstance(actual, list):
                return bool({str(a) for a in actual} & values)
            return actual is not None and str(actual) in values
        raise ValueError(f"fake does not support operator {op!r}")  # pragma: no cover

    def retrieve(self, target: RagflowTarget, body: dict) -> dict:
        mc = body.get("metadata_condition") or {"conditions": []}
        conds = mc.get("conditions", [])
        chunks = [
            c
            for c in self.corpus
            if c["dataset_id"] in target.dataset_ids and all(self._match(c["metadata"], cond) for cond in conds)
        ]
        return {"code": 0, "message": "", "data": {"total": len(chunks), "chunks": chunks, "doc_aggs": []}}

    def set_doc_metadata(self, target, dataset_id, doc_id, meta_fields) -> dict:
        self.set_metadata_calls.append({"dataset_id": dataset_id, "doc_id": doc_id, "meta_fields": meta_fields})
        return {"code": 0, "data": {"document_id": doc_id}}


@pytest.fixture
def client() -> FakeRagflowClient:
    return FakeRagflowClient()


@pytest.fixture
def target() -> RagflowTarget:
    return RagflowTarget(base_url="http://ragflow.test", api_token="t-demo", dataset_ids=["kb1"])


@pytest.fixture
def alice() -> Principal:
    # sales team, ws_main, confidential clearance
    return Principal(
        tenant_id="tenant_demo",
        user_id="user_alice",
        role="contributor",
        team="sales",
        workspace_id="ws_main",
        clearance=Sensitivity.confidential,
    )


@pytest.fixture
def bob() -> Principal:
    # marketing team, ws_main, internal clearance
    return Principal(
        tenant_id="tenant_demo",
        user_id="user_bob",
        role="viewer",
        team="marketing",
        workspace_id="ws_main",
        clearance=Sensitivity.internal,
    )


@pytest.fixture
def carol() -> Principal:
    # ws_b member
    return Principal(
        tenant_id="tenant_demo",
        user_id="user_carol",
        role="viewer",
        team="ops",
        workspace_id="ws_b",
        clearance=Sensitivity.internal,
    )


@pytest.fixture
def outsider() -> Principal:
    return Principal(tenant_id="tenant_other", user_id="user_x", clearance=Sensitivity.internal)


@pytest.fixture
def registry(target) -> TenantRegistry:
    return TenantRegistry(
        {
            "tenant_demo": target,
            "tenant_other": RagflowTarget(base_url="http://ragflow.test", api_token="t-other", dataset_ids=["kb1"]),
        }
    )


@pytest.fixture
def resolver(alice, bob, carol, outsider) -> StaticPrincipalResolver:
    return StaticPrincipalResolver(
        {
            "tok-alice": alice,
            "tok-bob": bob,
            "tok-carol": carol,
            "tok-outsider": outsider,
        }
    )
