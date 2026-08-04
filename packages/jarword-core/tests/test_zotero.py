"""Tests for Zotero API integration."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from jarword_core.graph.models import CogGraph, ExtractionMeta, NodeKind
from jarword_core.zotero import (
    ZoteroClient,
    ZoteroItem,
    export_zotero_to_bibtex,
    import_zotero_to_graph,
    zotero_items_to_nodes,
)


@pytest.fixture
def sample_items() -> list[ZoteroItem]:
    return [
        ZoteroItem(
            key="ABC123",
            item_type="journalArticle",
            title="Neural Networks for Vision",
            creators=[
                {"firstName": "Alice", "lastName": "Smith", "creatorType": "author"},
                {"firstName": "Bob", "lastName": "Jones", "creatorType": "author"},
            ],
            date="2023-05-15",
            publication="Nature",
            volume="10",
            issue="2",
            pages="100-115",
            doi="10.1234/test",
            url="https://example.com/paper",
            abstract="A groundbreaking paper on neural networks.",
            tags=["AI", "vision"],
        ),
        ZoteroItem(
            key="DEF456",
            item_type="book",
            title="Deep Learning Fundamentals",
            creators=[{"firstName": "Carol", "lastName": "White", "creatorType": "author"}],
            date="2022",
            publication="MIT Press",
            doi="10.5678/book",
        ),
    ]


class TestZoteroItem:
    def test_authors_formatted(self, sample_items):
        authors = sample_items[0].authors
        assert "Smith, Alice" in authors
        assert "Jones, Bob" in authors

    def test_year_extracted(self, sample_items):
        assert sample_items[0].year == "2023"
        assert sample_items[1].year == "2022"

    def test_empty_date(self):
        item = ZoteroItem(key="X", item_type="article", title="Test", date="")
        assert item.year == ""

    def test_single_name_creator(self):
        item = ZoteroItem(
            key="X", item_type="article", title="Test",
            creators=[{"name": "Organization Name", "creatorType": "author"}],
        )
        assert "Organization Name" in item.authors


class TestZoteroClient:
    def test_is_local_default(self):
        client = ZoteroClient()
        assert client.is_local

    def test_is_not_local_web_api(self):
        client = ZoteroClient(base_url="https://api.zotero.org", api_key="key", library_id="12345")
        assert not client.is_local

    def test_is_available_local_false_on_error(self):
        client = ZoteroClient(base_url="http://localhost:99999")
        assert client.is_available() is False

    def test_get_items_returns_empty_on_error(self):
        client = ZoteroClient(base_url="http://localhost:99999")
        items = client.get_items()
        assert items == []

    def test_search_items_returns_empty_on_error(self):
        client = ZoteroClient(base_url="http://localhost:99999")
        items = client.search_items("test")
        assert items == []

    def test_get_items_parses_response(self):
        """Should parse Zotero API response correctly."""
        mock_response = [
            {
                "key": "ITEM1",
                "data": {
                    "itemType": "journalArticle",
                    "title": "Test Paper",
                    "creators": [{"firstName": "A", "lastName": "B", "creatorType": "author"}],
                    "date": "2024",
                    "DOI": "10.1/test",
                    "abstractNote": "Abstract here",
                    "tags": [{"tag": "AI"}],
                },
            },
        ]

        client = ZoteroClient()
        with patch.object(client, "_get", return_value=mock_response):
            items = client.get_items()

        assert len(items) == 1
        assert items[0].title == "Test Paper"
        assert items[0].doi == "10.1/test"
        assert items[0].year == "2024"

    def test_get_items_skips_attachments_and_notes(self):
        """Should skip attachment and note items."""
        mock_response = [
            {"key": "A", "data": {"itemType": "attachment", "title": "file.pdf"}},
            {"key": "B", "data": {"itemType": "note", "title": "My note"}},
            {"key": "C", "data": {"itemType": "journalArticle", "title": "Real paper"}},
        ]

        client = ZoteroClient()
        with patch.object(client, "_get", return_value=mock_response):
            items = client.get_items()

        assert len(items) == 1
        assert items[0].title == "Real paper"


class TestGraphIntegration:
    def test_zotero_items_to_nodes(self, sample_items):
        """Should convert Zotero items to graph nodes."""
        nodes, edges = zotero_items_to_nodes(sample_items)
        assert len(nodes) == 2
        assert all(n.kind == NodeKind.evidence for n in nodes)
        assert all(len(n.provenance) > 0 for n in nodes)

    def test_node_has_zotero_key_attribute(self, sample_items):
        """Nodes should have the Zotero key in attributes."""
        nodes, _ = zotero_items_to_nodes(sample_items)
        assert nodes[0].attributes["zotero_key"] == "ABC123"

    def test_node_has_doi_attribute(self, sample_items):
        """Nodes should have DOI in attributes."""
        nodes, _ = zotero_items_to_nodes(sample_items)
        assert nodes[0].attributes["doi"] == "10.1234/test"

    def test_skips_items_without_title(self):
        """Should skip items without a title."""
        items = [
            ZoteroItem(key="A", item_type="article", title="Has Title"),
            ZoteroItem(key="B", item_type="article", title=""),
        ]
        nodes, _ = zotero_items_to_nodes(items)
        assert len(nodes) == 1

    def test_import_zotero_to_graph(self, sample_items):
        """Should import items into graph via client."""
        graph = CogGraph(
            project_id="p", document_ids=[], nodes=[], edges=[], meta=ExtractionMeta(),
        )
        client = ZoteroClient()
        with patch.object(client, "get_items", return_value=sample_items):
            nodes, edges = import_zotero_to_graph(graph, client)
        assert len(nodes) == 2


class TestBibTeXExport:
    def test_export_bibtex_basic(self, sample_items):
        """Should export items as BibTeX."""
        bibtex = export_zotero_to_bibtex(sample_items)
        assert "@article{" in bibtex
        assert "Neural Networks for Vision" in bibtex
        assert "Smith, Alice and Jones, Bob" in bibtex

    def test_export_bibtex_book_type(self, sample_items):
        """Book items should use @book type."""
        bibtex = export_zotero_to_bibtex(sample_items)
        assert "@book{" in bibtex

    def test_export_bibtex_has_doi(self, sample_items):
        """BibTeX should include DOI."""
        bibtex = export_zotero_to_bibtex(sample_items)
        assert "10.1234/test" in bibtex

    def test_export_bibtex_empty_list(self):
        """Should handle empty item list."""
        bibtex = export_zotero_to_bibtex([])
        assert bibtex == ""

    def test_export_bibtex_skips_empty_titles(self):
        """Should skip items without titles."""
        items = [ZoteroItem(key="A", item_type="article", title="")]
        bibtex = export_zotero_to_bibtex(items)
        assert bibtex == ""
