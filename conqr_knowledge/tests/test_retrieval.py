"""S2-3/S2-4 unit tests — retrieve-and-merge against the fake RAGFlow.

These prove the multi-scope merge is leak-safe: no query crosses tenant,
sensitivity, lifecycle, or visibility boundaries.
"""

from conqr_knowledge.gateway.filters import to_metadata_condition
from conqr_knowledge.gateway.models import RetrieveRequest
from conqr_knowledge.gateway.retrieval import retrieve


def _ids(resp):
    return {c["id"] for c in resp.chunks}


def test_published_tenant_doc_returned(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="holiday"), client=client, target=target)
    assert "c1" in _ids(resp)


def test_draft_excluded_by_default(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="refund"), client=client, target=target)
    assert "c2" not in _ids(resp)  # draft


def test_cross_tenant_blocked_for_demo(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="anything"), client=client, target=target)
    assert "c6" not in _ids(resp)  # tenant_other content


def test_outsider_sees_only_own_tenant(outsider, client):
    from conqr_knowledge.gateway.models import RagflowTarget

    other_target = RagflowTarget(base_url="http://ragflow.test", api_token="t-other", dataset_ids=["kb1"])
    resp = retrieve(outsider, RetrieveRequest(question="anything"), client=client, target=other_target)
    # only the cross-tenant doc belongs to tenant_other; no tenant_demo leakage
    assert _ids(resp) == {"c6"}


def test_restricted_blocked_for_confidential_clearance(alice, client, target):
    # alice clearance = confidential < restricted
    resp = retrieve(alice, RetrieveRequest(question="msa"), client=client, target=target)
    assert "c7" not in _ids(resp)


def test_confidential_blocked_for_internal_clearance(bob, client, target):
    resp = retrieve(bob, RetrieveRequest(question="acme"), client=client, target=target)
    assert "c3" not in _ids(resp)  # confidential, and team mismatch


def test_team_doc_visible_to_same_team(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="acme"), client=client, target=target)
    assert "c3" in _ids(resp)  # alice is sales + confidential clearance


def test_team_doc_hidden_from_other_team(bob, client, target):
    resp = retrieve(bob, RetrieveRequest(question="acme"), client=client, target=target)
    assert "c3" not in _ids(resp)  # bob is marketing


def test_private_doc_visible_to_owner(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="note"), client=client, target=target)
    assert "c4" in _ids(resp)


def test_private_doc_hidden_from_non_owner(bob, client, target):
    resp = retrieve(bob, RetrieveRequest(question="note"), client=client, target=target)
    assert "c4" not in _ids(resp)


def test_workspace_doc_visible_only_in_workspace(alice, carol, client, target):
    assert "c5" not in _ids(retrieve(alice, RetrieveRequest(question="x"), client=client, target=target))  # ws_main
    assert "c5" in _ids(retrieve(carol, RetrieveRequest(question="x"), client=client, target=target))  # ws_b


def test_source_owner_narrowing(alice, client, target):
    from conqr_knowledge.metadata.enums import SourceOwner

    req = RetrieveRequest(question="x", source_owner=[SourceOwner.confluence])
    resp = retrieve(alice, req, client=client, target=target)
    assert _ids(resp) == {"c8"}  # only the confluence doc


def test_results_ranked_by_similarity(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="x", top_k=10), client=client, target=target)
    sims = [c["similarity"] for c in resp.chunks]
    assert sims == sorted(sims, reverse=True)


def test_top_k_truncates(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="x", top_k=1), client=client, target=target)
    assert resp.total == 1


def test_citations_built(alice, client, target):
    resp = retrieve(alice, RetrieveRequest(question="holiday"), client=client, target=target)
    assert len(resp.citations) == len(resp.chunks)
    assert all(c.document_id for c in resp.citations)


def test_merge_dedups_same_id_keeps_max_similarity(alice, target):
    """A client that returns the same id in every scope call -> appears once, max sim."""

    class DupClient:
        def __init__(self):
            self._sims = iter([0.4, 0.9, 0.5, 0.6])

        def retrieve(self, _target, _body):
            sim = next(self._sims, 0.1)
            chunk = {
                "id": "dup",
                "document_id": "d",
                "dataset_id": "kb1",
                "similarity": sim,
                "positions": [],
                "metadata": {},
            }
            return {"data": {"total": 1, "chunks": [chunk]}}

    resp = retrieve(alice, RetrieveRequest(question="x"), client=DupClient(), target=target)
    assert resp.total == 1
    assert resp.chunks[0]["similarity"] == 0.9


def test_metadata_enrichment_from_document_id(alice, target):
    """When the engine omits chunk.metadata, the Gateway fills it from document_id
    (RAGFlow 0.26.0 returns null per-chunk metadata; doc-level filter still works)."""

    class NoMetaClient:
        # retrieval returns a tenant-visible published chunk but WITHOUT metadata
        def retrieve(self, _t, _b):
            return {
                "data": {
                    "total": 1,
                    "chunks": [
                        {"id": "x1", "document_id": "docX", "dataset_id": "kb1", "similarity": 0.9, "positions": []}
                    ],
                }
            }

        def list_documents_meta(self, _t, _dataset_id):
            return {
                "docX": {
                    "source_owner": "confluence",
                    "source_type": "confluence_page",
                    "source_url": "https://x/y",
                    "tenant_id": "tenant_demo",
                    "lifecycle_state": "published",
                }
            }

    resp = retrieve(alice, RetrieveRequest(question="x"), client=NoMetaClient(), target=target)
    assert resp.chunks[0]["metadata"]["source_owner"] == "confluence"
    assert resp.citations[0].source_owner == "confluence"
    assert resp.citations[0].source_url == "https://x/y"


def test_leakage_guard_has_teeth(client, target):
    """Negative control: WITHOUT the tenant condition the fake DOES return
    cross-tenant content -> proving the tenant guard is what blocks the leak."""
    body = {
        "dataset_ids": target.dataset_ids,
        "question": "x",
        "metadata_condition": to_metadata_condition(
            [{"name": "lifecycle_state", "comparison_operator": "in", "value": ["published"]}]
        ),
    }
    raw = client.retrieve(target, body)
    returned = {c["id"] for c in raw["data"]["chunks"]}
    assert "c6" in returned  # the fake would leak tenant_other without the tenant guard
