"""S2-3 unit tests — citation normalization."""

from conqr_knowledge.gateway.citations import normalize_citations


def test_source_fields_normalized():
    chunks = [
        {
            "id": "c1",
            "document_id": "doc_c1",
            "document_keyword": "Holiday Policy",
            "similarity": 0.9,
            "positions": [[3, 1, 2, 3, 4]],
            "metadata": {
                "source_owner": "confluence",
                "source_type": "confluence_page",
                "source_id": "kn-1",
                "source_url": "https://kb.conqrai.com/c1",
            },
        }
    ]
    (cit,) = normalize_citations(chunks)
    assert cit.chunk_id == "c1"
    assert cit.document_id == "doc_c1"
    assert cit.document_name == "Holiday Policy"
    assert cit.source_owner == "confluence"
    assert cit.source_type == "confluence_page"
    assert cit.source_id == "kn-1"
    assert cit.source_url == "https://kb.conqrai.com/c1"
    assert cit.page == 3
    assert cit.position == [3, 1, 2, 3, 4]
    assert cit.similarity == 0.9


def test_source_url_optional():
    chunks = [{"id": "c2", "document_id": "d2", "metadata": {"source_owner": "conqr_knowledge"}}]
    (cit,) = normalize_citations(chunks)
    assert cit.source_url is None
    assert cit.source_owner == "conqr_knowledge"
    assert cit.page is None


def test_missing_metadata_is_safe():
    (cit,) = normalize_citations([{"id": "c3", "document_id": "d3"}])
    assert cit.source_owner is None
    assert cit.position is None


def test_empty_input():
    assert normalize_citations([]) == []
