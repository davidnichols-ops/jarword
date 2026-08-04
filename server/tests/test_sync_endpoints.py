"""Tests for the doc↔graph sync endpoints."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, _sync_status, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    _sync_status.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, ingest_data)."""
    p = str(tmp_path / "sync-proj")
    resp = client.post("/projects", json={"path": p, "name": "Sync Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(f"/projects/{project_id}/documents/text", json={
        "content": "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference.",
        "filename": "test.md",
        "format": "md",
    })
    assert resp.status_code == 200
    return project_id, resp.json()


# ─── sync-to-graph ──────────────────────────────────────────────────────


class TestSyncToGraph:
    def test_sync_to_graph_returns_synced(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(f"/projects/{project_id}/documents/{doc_id}/sync-to-graph")
        assert resp.status_code == 200
        body = resp.json()
        assert body["synced"] is True
        assert body["document_id"] == doc_id
        assert "graph_id" in body
        assert "patches" in body
        assert "doc_changes" in body
        assert "conflicts" in body
        assert "summary" in body
        assert "sync_status" in body

    def test_sync_to_graph_with_explicit_texts(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        old = "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference."
        new = "# Test Document\n\nThe system uses YOLO12 for detection and CoreML for inference."
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/sync-to-graph",
            json={"old_text": old, "new_text": new},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["synced"] is True

    def test_sync_to_graph_nonexistent_document(self, client, tmp_path):
        p = str(tmp_path / "no-doc-proj")
        resp = client.post("/projects", json={"path": p})
        project_id = resp.json()["id"]

        resp = client.post(f"/projects/{project_id}/documents/nonexistent/sync-to-graph")
        assert resp.status_code == 404
        assert "Document not found" in resp.json()["detail"]

    def test_sync_to_graph_nonexistent_project(self, client):
        resp = client.post("/projects/nonexistent/documents/doc1/sync-to-graph")
        assert resp.status_code == 404


# ─── sync-to-doc ────────────────────────────────────────────────────────


class TestSyncToDoc:
    def test_sync_to_doc_returns_synced(self, client, project_with_doc):
        project_id, data = project_with_doc
        graph_id = data["graph"]["id"]

        resp = client.post(f"/projects/{project_id}/graphs/{graph_id}/sync-to-doc")
        assert resp.status_code == 200
        body = resp.json()
        assert body["synced"] is True
        assert body["graph_id"] == graph_id
        assert "document_id" in body
        assert "doc_changes" in body
        assert "new_content" in body
        assert "summary" in body
        assert "sync_status" in body

    def test_sync_to_doc_nonexistent_graph(self, client, tmp_path):
        p = str(tmp_path / "no-graph-proj")
        resp = client.post("/projects", json={"path": p})
        project_id = resp.json()["id"]

        resp = client.post(f"/projects/{project_id}/graphs/nonexistent/sync-to-doc")
        assert resp.status_code == 404
        assert "Graph not found" in resp.json()["detail"]

    def test_sync_to_doc_nonexistent_project(self, client):
        resp = client.post("/projects/nonexistent/graphs/g1/sync-to-doc")
        assert resp.status_code == 404


# ─── sync-status ────────────────────────────────────────────────────────


class TestSyncStatus:
    def test_sync_status_before_sync(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.get(f"/projects/{project_id}/documents/{doc_id}/sync-status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["last_synced"] is None
        assert body["has_conflicts"] is False
        assert body["conflict_count"] == 0
        assert body["conflicts"] == []

    def test_sync_status_after_sync_to_graph(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        # Perform a sync first
        client.post(f"/projects/{project_id}/documents/{doc_id}/sync-to-graph")

        resp = client.get(f"/projects/{project_id}/documents/{doc_id}/sync-status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["last_synced"] is not None
        assert "has_conflicts" in body
        assert "conflict_count" in body

    def test_sync_status_nonexistent_document(self, client, tmp_path):
        p = str(tmp_path / "status-proj")
        resp = client.post("/projects", json={"path": p})
        project_id = resp.json()["id"]

        resp = client.get(f"/projects/{project_id}/documents/nonexistent/sync-status")
        assert resp.status_code == 404
        assert "Document not found" in resp.json()["detail"]

    def test_sync_status_nonexistent_project(self, client):
        resp = client.get("/projects/nonexistent/documents/doc1/sync-status")
        assert resp.status_code == 404


# ─── conflict resolution ────────────────────────────────────────────────


class TestConflictResolution:
    def test_conflicts_detected_when_label_removed(self, client, project_with_doc):
        """When a node's label no longer appears in edited text, a conflict is reported."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        # Find a node label from the extracted graph
        nodes = data["graph"]["nodes"]
        assert len(nodes) > 0
        label = nodes[0]["label"]

        # Edit the text to remove the label
        old_text = "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference."
        new_text = old_text.replace(label, "SomethingCompletelyDifferent")

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/sync-to-graph",
            json={"old_text": old_text, "new_text": new_text},
        )
        assert resp.status_code == 200
        body = resp.json()
        # The sync should detect at least one conflict (the removed label)
        assert body["sync_status"]["conflict_count"] >= 1
        assert body["sync_status"]["has_conflicts"] is True
        assert len(body["sync_status"]["conflicts"]) >= 1

    def test_no_conflicts_when_text_unchanged(self, client, project_with_doc):
        """When old_text == new_text, no conflicts should be reported."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        text = "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference."
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/sync-to-graph",
            json={"old_text": text, "new_text": text},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["sync_status"]["conflict_count"] == 0
        assert body["sync_status"]["has_conflicts"] is False

    def test_conflict_structure(self, client, project_with_doc):
        """Conflicts returned by the API have the expected fields."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]
        nodes = data["graph"]["nodes"]
        label = nodes[0]["label"]

        old_text = "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference."
        new_text = old_text.replace(label, "ReplacedLabel")

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/sync-to-graph",
            json={"old_text": old_text, "new_text": new_text},
        )
        body = resp.json()
        conflicts = body["conflicts"]
        if conflicts:
            c = conflicts[0]
            assert "node_id" in c
            assert "doc_text" in c
            assert "graph_label" in c
            assert "description" in c
