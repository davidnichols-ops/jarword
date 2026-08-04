"""Tests for the citation endpoints (search, insert, list, save, delete, export)."""

import pytest
from fastapi.testclient import TestClient
from jarword_core.citations import Citation
from jarword_server.app import (
    _citation_searcher,
    _project_citations,
    _projects_by_id,
    app,
)


@pytest.fixture
def client():
    _projects_by_id.clear()
    _project_citations.clear()
    return TestClient(app)


@pytest.fixture
def project(client, tmp_path):
    """Create a bare project (no document needed for citation endpoints)."""
    resp = client.post("/projects", json={"path": str(tmp_path / "cite-proj"), "name": "Cite Test"})
    assert resp.status_code == 200
    return resp.json()["id"]


def _sample_citation(
    *,
    id_: str = "10.1000/demo",
    title: str = "Demonstration Paper",
    authors: list[str] | None = None,
    year: int = 2024,
    source: str = "Journal of Demos",
    doi: str = "10.1000/demo",
    source_db: str = "crossref",
) -> dict:
    return {
        "id": id_,
        "title": title,
        "authors": authors if authors is not None else ["Alice Author", "Bob Builder"],
        "year": year,
        "source": source,
        "doi": doi,
        "url": f"https://doi.org/{doi}",
        "abstract": "A demo abstract.",
        "relevance_score": 0.9,
        "source_db": source_db,
    }


@pytest.fixture
def mock_search(monkeypatch):
    """Replace the CitationSearcher methods with deterministic stubs."""

    def fake_crossref(query, limit=5):
        return [Citation(
            id="crossref-1",
            title=f"CrossRef: {query}",
            authors=["C. Ref"],
            year=2023,
            source="CrossRef Journal",
            doi="10.5555/cr1",
            url="https://doi.org/10.5555/cr1",
            relevance_score=0.9,
            source_db="crossref",
        )]

    def fake_arxiv(query, limit=5):
        return [Citation(
            id="arxiv-1",
            title=f"arXiv: {query}",
            authors=["A. Xiv"],
            year=2022,
            source="arXiv",
            doi=None,
            url="http://arxiv.org/abs/1234",
            relevance_score=0.8,
            source_db="arxiv",
        )]

    def fake_s2(query, limit=5):
        return [Citation(
            id="s2-1",
            title=f"Semantic Scholar: {query}",
            authors=["S. Scholar"],
            year=2021,
            source="S2 Venue",
            doi="10.6666/s2",
            url="https://doi.org/10.6666/s2",
            relevance_score=0.7,
            source_db="semantic_scholar",
        )]

    def fake_all(query, limit=5):
        return fake_crossref(query, limit) + fake_arxiv(query, limit) + fake_s2(query, limit)

    monkeypatch.setattr(_citation_searcher, "search_crossref", fake_crossref)
    monkeypatch.setattr(_citation_searcher, "search_arxiv", fake_arxiv)
    monkeypatch.setattr(_citation_searcher, "search_semantic_scholar", fake_s2)
    monkeypatch.setattr(_citation_searcher, "search_all", fake_all)


# ─── search ──────────────────────────────────────────────────────────────


class TestSearch:
    def test_search_all_returns_merged_results(self, client, project, mock_search):
        resp = client.get(f"/projects/{project}/citations/search", params={"q": "graph", "source": "all"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["query"] == "graph"
        assert body["source"] == "all"
        # fake_all returns 3 results.
        assert len(body["results"]) == 3
        titles = [r["title"] for r in body["results"]]
        assert any("CrossRef" in t for t in titles)
        assert any("arXiv" in t for t in titles)
        assert any("Semantic Scholar" in t for t in titles)

    def test_search_crossref_filters_to_crossref(self, client, project, mock_search):
        resp = client.get(f"/projects/{project}/citations/search", params={"q": "x", "source": "crossref"})
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) == 1
        assert results[0]["source_db"] == "crossref"

    def test_search_arxiv_filters_to_arxiv(self, client, project, mock_search):
        resp = client.get(f"/projects/{project}/citations/search", params={"q": "x", "source": "arxiv"})
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) == 1
        assert results[0]["source_db"] == "arxiv"

    def test_search_semantic_scholar_filters_to_s2(self, client, project, mock_search):
        resp = client.get(
            f"/projects/{project}/citations/search",
            params={"q": "x", "source": "semantic_scholar"},
        )
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) == 1
        assert results[0]["source_db"] == "semantic_scholar"

    def test_search_empty_query_returns_empty(self, client, project, mock_search):
        resp = client.get(f"/projects/{project}/citations/search", params={"q": "", "source": "all"})
        assert resp.status_code == 200
        assert resp.json()["results"] == []

    def test_search_nonexistent_project(self, client, mock_search):
        resp = client.get("/projects/nonexistent/citations/search", params={"q": "x"})
        assert resp.status_code == 404


# ─── insert ──────────────────────────────────────────────────────────────


class TestInsert:
    def test_insert_returns_formatted_text_and_saves(self, client, project):
        cite = _sample_citation()
        resp = client.post(f"/projects/{project}/citations/insert", json={"citation": cite})
        assert resp.status_code == 200
        body = resp.json()
        assert body["inserted"] is True
        assert "text" in body and body["text"]
        assert "citation" in body
        assert body["citation"]["citation_id"]

    def test_insert_with_document_id(self, client, project):
        cite = _sample_citation()
        resp = client.post(
            f"/projects/{project}/citations/insert",
            json={"citation": cite, "document_id": "doc-1"},
        )
        assert resp.status_code == 200
        assert resp.json()["document_id"] == "doc-1"

    def test_insert_invalid_citation_returns_422(self, client, project):
        # Missing required 'id' and 'title' fields.
        resp = client.post(f"/projects/{project}/citations/insert", json={"citation": {"authors": []}})
        assert resp.status_code == 422

    def test_insert_nonexistent_project(self, client):
        resp = client.post(
            "/projects/nonexistent/citations/insert",
            json={"citation": _sample_citation()},
        )
        assert resp.status_code == 404


# ─── list / save / delete ────────────────────────────────────────────────


class TestSavedCollection:
    def test_list_empty(self, client, project):
        resp = client.get(f"/projects/{project}/citations")
        assert resp.status_code == 200
        assert resp.json()["citations"] == []

    def test_save_then_list(self, client, project):
        cite = _sample_citation()
        resp = client.post(f"/projects/{project}/citations", json={"citation": cite})
        assert resp.status_code == 200
        saved = resp.json()["citation"]
        assert saved["citation_id"]

        resp = client.get(f"/projects/{project}/citations")
        assert resp.status_code == 200
        citations = resp.json()["citations"]
        assert len(citations) == 1
        assert citations[0]["id"] == cite["id"]

    def test_save_dedupes_by_id(self, client, project):
        cite = _sample_citation()
        client.post(f"/projects/{project}/citations", json={"citation": cite})
        client.post(f"/projects/{project}/citations", json={"citation": cite})
        resp = client.get(f"/projects/{project}/citations")
        assert len(resp.json()["citations"]) == 1

    def test_delete_removes_citation(self, client, project):
        cite = _sample_citation()
        resp = client.post(f"/projects/{project}/citations", json={"citation": cite})
        citation_id = resp.json()["citation"]["citation_id"]

        resp = client.delete(f"/projects/{project}/citations/{citation_id}")
        assert resp.status_code == 200
        assert resp.json()["deleted"] is True

        resp = client.get(f"/projects/{project}/citations")
        assert resp.json()["citations"] == []

    def test_delete_nonexistent_returns_404(self, client, project):
        resp = client.delete(f"/projects/{project}/citations/missing-id")
        assert resp.status_code == 404


# ─── export ──────────────────────────────────────────────────────────────


class TestExport:
    def test_export_bibtex(self, client, project):
        client.post(f"/projects/{project}/citations", json={"citation": _sample_citation()})
        resp = client.post(f"/projects/{project}/citations/export", params={"format": "bibtex"})
        assert resp.status_code == 200
        body = resp.text
        assert "@article{" in body
        assert "Demonstration Paper" in body
        assert "attachment" in resp.headers.get("content-disposition", "")

    def test_export_csl_json(self, client, project):
        client.post(f"/projects/{project}/citations", json={"citation": _sample_citation()})
        resp = client.post(f"/projects/{project}/citations/export", params={"format": "csl-json"})
        assert resp.status_code == 200
        body = resp.text
        assert '"type": "article-journal"' in body
        assert "Demonstration Paper" in body

    def test_export_formatted_apa(self, client, project):
        client.post(f"/projects/{project}/citations", json={"citation": _sample_citation()})
        resp = client.post(f"/projects/{project}/citations/export", params={"format": "formatted"})
        assert resp.status_code == 200
        body = resp.text
        assert "Demonstration Paper" in body
        assert "2024" in body

    def test_export_empty_collection(self, client, project):
        resp = client.post(f"/projects/{project}/citations/export", params={"format": "bibtex"})
        assert resp.status_code == 200
        assert resp.text == ""

    def test_export_selected_subset(self, client, project):
        c1 = client.post(f"/projects/{project}/citations", json={"citation": _sample_citation(id_="a", title="Alpha")}).json()["citation"]
        client.post(f"/projects/{project}/citations", json={"citation": _sample_citation(id_="b", title="Beta")})

        resp = client.post(
            f"/projects/{project}/citations/export",
            params={"format": "bibtex"},
            json={"citation_ids": [c1["citation_id"]]},
        )
        assert resp.status_code == 200
        body = resp.text
        assert "Alpha" in body
        assert "Beta" not in body

    def test_export_unsupported_format_returns_400(self, client, project):
        resp = client.post(f"/projects/{project}/citations/export", params={"format": "worddoc"})
        assert resp.status_code == 400

    def test_export_nonexistent_project(self, client):
        resp = client.post("/projects/nonexistent/citations/export", params={"format": "bibtex"})
        assert resp.status_code == 404
