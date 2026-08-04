"""Tests for the citation retrieval pipeline and bibliography export."""

from __future__ import annotations

import json
from unittest.mock import patch

from jarword_core.citations import (
    Citation,
    CitationSearcher,
    CitationSuggestion,
    export_bibtex,
    export_csl_json,
    export_formatted_references,
    find_unsupported_claims,
    suggest_citations,
)
from jarword_core.graph.models import CogGraph, Edge, EdgeKind, Node, NodeKind, Provenance

# ─── Fixtures ──────────────────────────────────────────────────────────────


def _prov() -> Provenance:
    return Provenance(document_id="d1", chunk_id="c1", char_start=0, char_end=10, snippet="x")


def _claim(node_id: str, content: str, label: str = "claim") -> Node:
    return Node(id=node_id, label=label, kind=NodeKind.claim, content=content, provenance=[_prov()])


def _evidence(node_id: str, content: str) -> Node:
    return Node(id=node_id, label="evidence", kind=NodeKind.evidence, content=content, provenance=[_prov()])


def _sample_citation(**overrides) -> Citation:
    base = dict(
        id="c1",
        title="Attention Is All You Need",
        authors=["Ashish Vaswani", "Noam Shazeer"],
        year=2017,
        source="NeurIPS",
        doi="10.5555/3295222.3295349",
        url="https://doi.org/10.5555/3295222.3295349",
        abstract="We propose a new architecture...",
        relevance_score=0.9,
        source_db="crossref",
    )
    base.update(overrides)
    return Citation(**base)


# ─── Citation model ────────────────────────────────────────────────────────


class TestCitationModel:
    def test_citation_creation(self):
        c = _sample_citation()
        assert c.id == "c1"
        assert c.title == "Attention Is All You Need"
        assert c.year == 2017
        assert c.source_db == "crossref"
        assert len(c.authors) == 2

    def test_citation_optional_fields_default_none(self):
        c = Citation(id="c2", title="Untitled", abstract="", source_db="arxiv")
        assert c.year is None
        assert c.doi is None
        assert c.url is None
        assert c.authors == []

    def test_relevance_score_clamped_high(self):
        c = Citation(id="c3", title="t", abstract="", source_db="arxiv", relevance_score=5.0)
        assert c.relevance_score == 1.0

    def test_relevance_score_clamped_low(self):
        c = Citation(id="c4", title="t", abstract="", source_db="arxiv", relevance_score=-1.0)
        assert c.relevance_score == 0.0

    def test_citation_suggestion_defaults(self):
        s = CitationSuggestion(claim_node_id="n1", claim_text="x", search_query="q")
        assert s.citations == []
        assert s.approved is False


# ─── CitationSearcher ──────────────────────────────────────────────────────


class TestCitationSearcher:
    def test_can_instantiate(self):
        s = CitationSearcher()
        assert s is not None
        assert hasattr(s, "search_all")

    def test_network_error_returns_empty(self):
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value=None):
            assert s.search_crossref("anything") == []
            assert s.search_arxiv("anything") == []
            assert s.search_semantic_scholar("anything") == []
            assert s.search_all("anything") == []

    def test_crossref_parses_json(self):
        payload = json.dumps({
            "message": {
                "items": [
                    {
                        "DOI": "10.1/abc",
                        "title": ["A Great Paper"],
                        "author": [{"given": "Jane", "family": "Doe"}],
                        "container-title": ["Nature"],
                        "issued": {"date-parts": [[2020]]},
                        "URL": "https://doi.org/10.1/abc",
                        "abstract": "<jats:p>Abstract here</jats:p>",
                    }
                ]
            }
        })
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value=payload):
            results = s.search_crossref("great paper")
        assert len(results) == 1
        c = results[0]
        assert c.title == "A Great Paper"
        assert c.authors == ["Jane Doe"]
        assert c.year == 2020
        assert c.doi == "10.1/abc"
        assert c.source_db == "crossref"
        assert "Abstract here" in c.abstract
        assert "<" not in c.abstract  # jats tags stripped

    def test_arxiv_parses_xml(self):
        atom_ns = "http://www.w3.org/2005/Atom"
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="{atom_ns}">
  <entry>
    <id>http://arxiv.org/abs/1234.56789v1</id>
    <title>Quantum Cats</title>
    <summary>A study of feline superposition.</summary>
    <published>2021-05-01T00:00:00Z</published>
    <author><name>Albert Cat</name></author>
  </entry>
</feed>"""
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value=xml):
            results = s.search_arxiv("quantum cats")
        assert len(results) == 1
        c = results[0]
        assert c.title == "Quantum Cats"
        assert c.authors == ["Albert Cat"]
        assert c.year == 2021
        assert c.source_db == "arxiv"
        assert c.url == "http://arxiv.org/abs/1234.56789v1"

    def test_semantic_scholar_parses_json(self):
        payload = json.dumps({
            "data": [
                {
                    "paperId": "abc123",
                    "title": "Deep Stuff",
                    "authors": [{"name": "Y. Le"}, {"name": "Z. Yang"}],
                    "year": 2019,
                    "venue": "ICML",
                    "externalIds": {"DOI": "10.2/xyz"},
                    "abstract": "Deep learning stuff.",
                }
            ]
        })
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value=payload):
            results = s.search_semantic_scholar("deep stuff")
        assert len(results) == 1
        c = results[0]
        assert c.title == "Deep Stuff"
        assert c.authors == ["Y. Le", "Z. Yang"]
        assert c.year == 2019
        assert c.source == "ICML"
        assert c.source_db == "semantic_scholar"

    def test_search_all_deduplicates_by_doi(self):
        crossref_payload = json.dumps({"message": {"items": [
            {"DOI": "10.9/DUP", "title": ["Dup Title"], "author": [], "issued": {"date-parts": [[2020]]}}
        ]}})
        s2_payload = json.dumps({"data": [
            {"paperId": "p1", "title": "Dup Title", "authors": [], "year": 2020, "externalIds": {"DOI": "10.9/DUP"}}
        ]})
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", side_effect=[crossref_payload, "", s2_payload]):
            results = s.search_all("dup")
        # Same DOI + same title -> only one kept.
        assert len(results) == 1

    def test_malformed_json_returns_empty(self):
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value="not json"):
            assert s.search_crossref("x") == []
            assert s.search_semantic_scholar("x") == []

    def test_malformed_xml_returns_empty(self):
        s = CitationSearcher()
        with patch("jarword_core.citations._http_get", return_value="not xml"):
            assert s.search_arxiv("x") == []


# ─── Graph analysis ────────────────────────────────────────────────────────


class TestUnsupportedClaims:
    def test_finds_claims_without_evidence(self):
        g = CogGraph(project_id="p1")
        g.nodes = [
            _claim("n1", "Transformers are efficient."),
            _claim("n2", "RNNs are slow."),
            _evidence("e1", "Benchmark shows RNNs slower."),
        ]
        g.edges = [
            Edge(src="e1", dst="n2", kind=EdgeKind.supports, provenance=[_prov()]),
        ]
        unsupported = find_unsupported_claims(g)
        ids = {u["node_id"] for u in unsupported}
        assert ids == {"n1"}
        assert unsupported[0]["content"] == "Transformers are efficient."

    def test_empty_for_no_claims(self):
        g = CogGraph(project_id="p1")
        g.nodes = [_evidence("e1", "just evidence")]
        assert find_unsupported_claims(g) == []

    def test_empty_for_all_supported_claims(self):
        g = CogGraph(project_id="p1")
        g.nodes = [_claim("n1", "c1"), _evidence("e1", "ev1")]
        g.edges = [Edge(src="e1", dst="n1", kind=EdgeKind.supports, provenance=[_prov()])]
        assert find_unsupported_claims(g) == []

    def test_non_evidence_edge_does_not_support(self):
        g = CogGraph(project_id="p1")
        g.nodes = [_claim("n1", "c1"), Node(id="n2", label="concept", kind=NodeKind.concept, provenance=[_prov()])]
        # A supports edge to a non-evidence node should NOT count.
        g.edges = [Edge(src="n2", dst="n1", kind=EdgeKind.supports, provenance=[_prov()])]
        unsupported = find_unsupported_claims(g)
        assert {u["node_id"] for u in unsupported} == {"n1"}


# ─── suggest_citations ─────────────────────────────────────────────────────


class TestSuggestCitations:
    def test_suggest_citations_returns_suggestions(self):
        g = CogGraph(project_id="p1")
        g.nodes = [_claim("n1", "Transformers outperform RNNs on long sequences.")]
        fake_citations = [_sample_citation(id="c1"), _sample_citation(id="c2", title="RNNs Revisited")]

        class FakeSearcher(CitationSearcher):
            def search_all(self, query, limit=3):
                return fake_citations[:limit]

        suggestions = suggest_citations(g, limit_per_claim=2, searcher=FakeSearcher())
        assert len(suggestions) == 1
        s = suggestions[0]
        assert s.claim_node_id == "n1"
        assert s.approved is False
        assert len(s.citations) == 2
        assert "Transformers" in s.search_query

    def test_suggest_citations_no_claims(self):
        g = CogGraph(project_id="p1")
        assert suggest_citations(g) == []


# ─── Bibliography export ───────────────────────────────────────────────────


class TestBibliographyExport:
    def test_bibtex_format(self):
        cites = [_sample_citation()]
        out = export_bibtex(cites)
        assert out.startswith("@article{")
        assert "title = {Attention Is All You Need}" in out
        assert "year = {2017}" in out
        assert "doi = {10.5555/3295222.3295349}" in out
        assert out.rstrip().endswith("}")

    def test_bibtex_empty(self):
        assert export_bibtex([]) == ""

    def test_bibtex_missing_fields(self):
        c = Citation(id="c1", title="No Author", abstract="", source_db="arxiv")
        out = export_bibtex([c])
        assert "@article{" in out
        assert "author" not in out
        assert "year" not in out
        assert "doi" not in out

    def test_csl_json_valid(self):
        cites = [_sample_citation(), _sample_citation(id="c2", title="Second")]
        out = export_csl_json(cites)
        data = json.loads(out)
        assert isinstance(data, list)
        assert len(data) == 2
        assert data[0]["type"] == "article-journal"
        assert data[0]["title"] == "Attention Is All You Need"
        assert data[0]["issued"] == {"date-parts": [[2017]]}
        assert data[0]["author"][0]["family"] == "Vaswani"

    def test_csl_json_empty(self):
        assert json.loads(export_csl_json([])) == []

    def test_formatted_references_include_title_and_year(self):
        cites = [_sample_citation()]
        out = export_formatted_references(cites, style="apa")
        assert "Attention Is All You Need" in out
        assert "(2017)" in out
        assert "Vaswani" in out

    def test_formatted_references_empty(self):
        assert export_formatted_references([]) == ""

    def test_formatted_references_missing_year(self):
        c = Citation(id="c1", title="Undated Work", authors=["Pat Q"], abstract="", source_db="arxiv")
        out = export_formatted_references([c])
        assert "Undated Work" in out
        assert "(n.d.)" in out

    def test_formatted_references_unknown_style_falls_back(self):
        cites = [_sample_citation()]
        out = export_formatted_references(cites, style="chicago")
        # Falls back to APA — still contains the title.
        assert "Attention Is All You Need" in out
