"""Tests for the Zotero integration endpoints."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document so a head graph exists."""
    p = str(tmp_path / "zotero-proj")
    resp = client.post("/projects", json={"path": p, "name": "Zotero Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]
    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "# Test\n\nThe system uses YOLO11 for detection.",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id


@pytest.fixture
def project_no_graph(client, tmp_path):
    """Create a project with no ingested document (no head graph)."""
    p = str(tmp_path / "zotero-empty")
    resp = client.post("/projects", json={"path": p, "name": "Zotero Empty"})
    assert resp.status_code == 200
    return resp.json()["id"]


# Canned Zotero data shared across tests.
_MOCK_COLLECTIONS = [
    {"key": "C1", "name": "My Collection", "parent": ""},
    {"key": "C2", "name": "Sub Collection", "parent": "C1"},
]

_MOCK_ITEMS = [
    {
        "key": "I1",
        "item_type": "journalArticle",
        "title": "Paper One",
        "authors": ["Smith, Alice"],
        "year": "2023",
        "publication": "Nature",
        "doi": "10.1/a",
        "url": "https://example.com/1",
        "abstract": "Abstract one",
        "tags": ["AI"],
    },
    {
        "key": "I2",
        "item_type": "book",
        "title": "Book Two",
        "authors": ["White, Carol"],
        "year": "2022",
        "publication": "MIT Press",
        "doi": "",
        "url": "",
        "abstract": "",
        "tags": [],
    },
]


def _mock_zotero_item(key="I1", title="Paper One"):
    """Build a ZoteroItem-like object the endpoints can serialize."""
    from jarword_core.zotero import ZoteroItem

    return ZoteroItem(
        key=key,
        item_type="journalArticle",
        title=title,
        creators=[{"firstName": "Alice", "lastName": "Smith", "creatorType": "author"}],
        date="2023",
        publication="Nature",
        doi="10.1/a",
        url="https://example.com/1",
        abstract="Abstract one",
    )


# ─── Collections endpoint ─────────────────────────────────────────────────


class TestZoteroCollections:
    def test_list_collections(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_collections",
            return_value=_MOCK_COLLECTIONS,
        ):
            resp = client.get(
                f"/projects/{project_with_doc}/zotero/collections",
                params={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["collections"]) == 2
        assert data["collections"][0]["key"] == "C1"
        assert data["collections"][1]["parent"] == "C1"

    def test_collections_requires_api_key(self, client, project_with_doc):
        resp = client.get(
            f"/projects/{project_with_doc}/zotero/collections",
            params={"library_id": "123"},
        )
        assert resp.status_code == 422  # missing required query param

    def test_collections_requires_library_id(self, client, project_with_doc):
        resp = client.get(
            f"/projects/{project_with_doc}/zotero/collections",
            params={"api_key": "k"},
        )
        assert resp.status_code == 422

    def test_collections_404_for_unknown_project(self, client):
        resp = client.get(
            "/projects/nonexistent/zotero/collections",
            params={"api_key": "k", "library_id": "123"},
        )
        assert resp.status_code == 404

    def test_collections_returns_502_on_api_error(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_collections",
            side_effect=Exception("network down"),
        ):
            resp = client.get(
                f"/projects/{project_with_doc}/zotero/collections",
                params={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 502
        assert "network down" in resp.json()["detail"]


# ─── Items endpoint ──────────────────────────────────────────────────────


class TestZoteroItems:
    def test_list_items(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=[_mock_zotero_item()],
        ):
            resp = client.get(
                f"/projects/{project_with_doc}/zotero/items",
                params={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["title"] == "Paper One"
        assert data["items"][0]["key"] == "I1"

    def test_list_items_with_collection_id(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=[_mock_zotero_item()],
        ) as mock_get:
            resp = client.get(
                f"/projects/{project_with_doc}/zotero/items",
                params={"api_key": "k", "library_id": "123", "collection_id": "COLL1"},
            )
        assert resp.status_code == 200
        # Verify collection_id was forwarded.
        _, kwargs = mock_get.call_args
        assert kwargs.get("collection_id") == "COLL1"

    def test_items_returns_502_on_error(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            side_effect=Exception("timeout"),
        ):
            resp = client.get(
                f"/projects/{project_with_doc}/zotero/items",
                params={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 502


# ─── Import endpoint ─────────────────────────────────────────────────────


class TestZoteroImport:
    def test_import_creates_nodes(self, client, project_with_doc):
        items = [_mock_zotero_item("K1", "Imported Paper")]
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=items,
        ):
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["imported"] == 1
        assert len(data["nodes_created"]) == 1
        assert data["errors"] == []

    def test_import_with_collection_id(self, client, project_with_doc):
        items = [_mock_zotero_item("K1", "Paper"), _mock_zotero_item("K2", "Book")]
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=items,
        ) as mock_get:
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123", "collection_id": "C1"},
            )
        assert resp.status_code == 200
        assert resp.json()["imported"] == 2
        _, kwargs = mock_get.call_args
        assert kwargs.get("collection_id") == "C1"

    def test_import_with_specific_item_keys(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_item",
            return_value=_mock_zotero_item("K1", "Specific Paper"),
        ) as mock_get_item:
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123", "item_keys": ["K1", "K2"]},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["imported"] == 2  # both keys return the same mock item
        assert mock_get_item.call_count == 2

    def test_import_item_key_not_found_records_error(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_item",
            return_value=None,
        ):
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123", "item_keys": ["MISSING"]},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["imported"] == 0
        assert len(data["errors"]) == 1
        assert "MISSING" in data["errors"][0]

    def test_import_creates_new_graph_when_none_exists(self, client, project_no_graph):
        items = [_mock_zotero_item("K1", "First Paper")]
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=items,
        ):
            resp = client.post(
                f"/projects/{project_no_graph}/zotero/import",
                json={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 200
        assert resp.json()["imported"] == 1

    def test_import_empty_items(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            return_value=[],
        ):
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 200
        assert resp.json()["imported"] == 0
        assert resp.json()["nodes_created"] == []

    def test_import_404_for_unknown_project(self, client):
        resp = client.post(
            "/projects/nonexistent/zotero/import",
            json={"api_key": "k", "library_id": "123"},
        )
        assert resp.status_code == 404

    def test_import_502_on_api_error(self, client, project_with_doc):
        with patch(
            "jarword_server.app.ZoteroClient.get_items",
            side_effect=Exception("zotero down"),
        ):
            resp = client.post(
                f"/projects/{project_with_doc}/zotero/import",
                json={"api_key": "k", "library_id": "123"},
            )
        assert resp.status_code == 502
