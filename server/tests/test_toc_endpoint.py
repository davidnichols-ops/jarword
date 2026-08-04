"""Tests for the table of contents endpoint."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, doc_id)."""
    p = str(tmp_path / "toc-proj")
    resp = client.post("/projects", json={"path": p, "name": "TOC Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "# Test Document\n\nThe system uses YOLO11 for detection.\n",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_get_toc(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/toc")
    assert resp.status_code == 200
    data = resp.json()
    assert "entries" in data
    assert isinstance(data["entries"], list)


def test_get_toc_no_graph(client, tmp_path):
    """Test that TOC returns 404 when no graph exists."""
    p = str(tmp_path / "toc-no-graph")
    resp = client.post("/projects", json={"path": p, "name": "No Graph"})
    project_id = resp.json()["id"]

    # Create a document but don't ingest (no graph)
    # We need a doc_id — use a fake one since the endpoint checks graph, not doc
    resp = client.get(f"/projects/{project_id}/documents/fake-doc/toc")
    assert resp.status_code == 404
