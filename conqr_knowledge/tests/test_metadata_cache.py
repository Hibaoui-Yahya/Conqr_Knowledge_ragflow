"""Sprint 2.8 — per-run document-metadata cache (latency optimisation).

The Gateway enriches chunk provenance from the document record when RAGFlow
returns null per-chunk metadata. Doing that per query is the dominant cost of the
multi-scope merge; a shared cache fetches each dataset's documents once per run.
"""

from conqr_knowledge.gateway.models import Principal, RagflowTarget, RetrieveRequest
from conqr_knowledge.gateway.retrieval import retrieve
from conqr_knowledge.metadata.enums import Sensitivity


class _NoMetaCountingClient:
    """Returns chunks WITHOUT metadata; counts list_documents_meta calls."""

    def __init__(self):
        self.meta_calls = 0

    def retrieve(self, target, body):
        return {
            "data": {
                "total": 1,
                "chunks": [{"id": "x1", "document_id": "docX", "dataset_id": "kb1", "similarity": 0.9, "positions": []}],
            }
        }

    def list_documents_meta(self, target, dataset_id):
        self.meta_calls += 1
        return {
            "docX": {
                "tenant_id": "tenant_demo",
                "visibility": "tenant",
                "sensitivity": "internal",
                "lifecycle_state": "published",
                "source_owner": "confluence",
            }
        }


def _p():
    return Principal(tenant_id="tenant_demo", user_id="u", clearance=Sensitivity.internal)


def _t():
    return RagflowTarget(base_url="http://x", api_token="t", dataset_ids=["kb1"])


def test_cache_enriches_once_across_many_queries():
    client, target, principal = _NoMetaCountingClient(), _t(), _p()
    cache: dict = {}
    for _ in range(5):
        resp = retrieve(principal, RetrieveRequest(question="x"), client=client, target=target, doc_meta_cache=cache)
        assert resp.chunks[0]["metadata"]["source_owner"] == "confluence"
    # 5 queries, but the dataset's documents were listed exactly once
    assert client.meta_calls == 1
    assert "kb1" in cache


def test_without_cache_lists_every_query():
    client, target, principal = _NoMetaCountingClient(), _t(), _p()
    for _ in range(3):
        retrieve(principal, RetrieveRequest(question="x"), client=client, target=target)
    assert client.meta_calls == 3  # no cache -> one listing per query (the old behaviour)
