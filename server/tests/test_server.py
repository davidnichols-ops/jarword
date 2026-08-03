"""Tests for the FastAPI server."""

import pytest
from fastapi.testclient import TestClient
from jarvis_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, ingest_data)."""
    p = str(tmp_path / "test-proj")
    resp = client.post("/projects", json={"path": p, "name": "Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(f"/projects/{project_id}/documents/text", json={
        "content": "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference.",
        "filename": "test.md",
        "format": "md",
    })
    assert resp.status_code == 200
    return project_id, resp.json()


class TestHealth:
    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_root(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Jarvis Word"


class TestProjects:
    def test_create_project(self, client, tmp_path):
        p = str(tmp_path / "new-proj")
        resp = client.post("/projects", json={"path": p, "name": "New Project"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "New Project"
        assert data["id"].startswith("proj_")

    def test_list_projects(self, client, tmp_path):
        client.post("/projects", json={"path": str(tmp_path / "a")})
        client.post("/projects", json={"path": str(tmp_path / "b")})
        resp = client.get("/projects")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_get_project(self, client, tmp_path):
        p = str(tmp_path / "get-proj")
        create_resp = client.post("/projects", json={"path": p})
        project_id = create_resp.json()["id"]
        resp = client.get(f"/projects/{project_id}")
        assert resp.status_code == 200
        assert resp.json()["id"] == project_id

    def test_get_nonexistent_project(self, client):
        resp = client.get("/projects/nonexistent")
        assert resp.status_code == 404


class TestDocuments:
    def test_ingest_text(self, client, tmp_path):
        p = str(tmp_path / "doc-proj")
        create_resp = client.post("/projects", json={"path": p})
        pid = create_resp.json()["id"]
        resp = client.post(f"/projects/{pid}/documents/text", json={
            "content": "# Test\n\nSome content about YOLO11.",
            "filename": "test.md",
            "format": "md",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "document" in data
        assert "graph" in data
        assert data["graph"]["node_count"] > 0

    def test_list_documents(self, client, tmp_path):
        p = str(tmp_path / "list-proj")
        create_resp = client.post("/projects", json={"path": p})
        pid = create_resp.json()["id"]
        client.post(f"/projects/{pid}/documents/text", json={
            "content": "Test content.",
            "filename": "a.txt",
            "format": "txt",
        })
        resp = client.get(f"/projects/{pid}/documents")
        assert resp.status_code == 200
        assert len(resp.json()["documents"]) == 1

    def test_get_document(self, client, tmp_path):
        p = str(tmp_path / "get-doc-proj")
        create_resp = client.post("/projects", json={"path": p})
        pid = create_resp.json()["id"]
        ingest_resp = client.post(f"/projects/{pid}/documents/text", json={
            "content": "Test content.",
            "filename": "test.txt",
            "format": "txt",
        })
        doc_id = ingest_resp.json()["document"]["id"]
        resp = client.get(f"/projects/{pid}/documents/{doc_id}")
        assert resp.status_code == 200
        assert resp.json()["filename"] == "test.txt"

    def test_search_documents(self, client, tmp_path):
        p = str(tmp_path / "search-proj")
        create_resp = client.post("/projects", json={"path": p})
        pid = create_resp.json()["id"]
        client.post(f"/projects/{pid}/documents/text", json={
            "content": "YOLO11 object detection model",
            "filename": "test.txt",
            "format": "txt",
        })
        resp = client.get(f"/projects/{pid}/documents/search?q=YOLO11")
        assert resp.status_code == 200
        assert len(resp.json()["results"]) >= 1


class TestGraphs:
    def test_get_head_graph(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.get(f"/projects/{pid}/graphs/head")
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_count"] > 0
        assert "nodes" in data
        assert "edges" in data

    def test_list_graphs(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.get(f"/projects/{pid}/graphs")
        assert resp.status_code == 200
        assert len(resp.json()["graphs"]) >= 1

    def test_graph_stats(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/stats")
        assert resp.status_code == 200
        stats = resp.json()
        assert "node_count" in stats
        assert "edge_count" in stats

    def test_get_head_graph_empty(self, client, tmp_path):
        p = str(tmp_path / "empty-proj")
        create_resp = client.post("/projects", json={"path": p})
        pid = create_resp.json()["id"]
        resp = client.get(f"/projects/{pid}/graphs/head")
        assert resp.status_code == 404


class TestNodes:
    def test_list_nodes(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes")
        assert resp.status_code == 200
        assert len(resp.json()["nodes"]) > 0

    def test_list_nodes_by_kind(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes?kind=tool")
        assert resp.status_code == 200
        for node in resp.json()["nodes"]:
            assert node["kind"] == "tool"

    def test_get_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        node_id = ingest_data["graph"]["nodes"][0]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/{node_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "node" in data
        assert "successors" in data

    def test_node_neighborhood(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        node_id = ingest_data["graph"]["nodes"][0]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/{node_id}/neighborhood?radius=1")
        assert resp.status_code == 200
        assert "nodes" in resp.json()


class TestQuery:
    def test_query_search(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(f"/projects/{pid}/query", json={"q": "search:YOLO11"})
        assert resp.status_code == 200
        assert len(resp.json()["results"]) >= 1

    def test_query_kind(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(f"/projects/{pid}/query", json={"q": "kind:tool"})
        assert resp.status_code == 200
        for r in resp.json()["results"]:
            assert r["kind"] == "tool"

    def test_query_depends_on(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(f"/projects/{pid}/query", json={"q": "depends_on:YOLO11"})
        assert resp.status_code == 200

    def test_query_default_search(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(f"/projects/{pid}/query", json={"q": "YOLO11"})
        assert resp.status_code == 200


class TestPatches:
    def test_submit_valid_patch(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        patch = {
            "base_id": graph_id,
            "author": "test_user",
            "intent": "add new concept",
            "reason": "identified missing concept in the text",
            "verification": "traced to source span in paragraph 2",
            "add_nodes": [{
                "id": "n_test_new",
                "label": "NewConcept",
                "kind": "concept",
                "content": "A new concept",
                "provenance": [{
                    "document_id": ingest_data["document"]["id"],
                    "chunk_id": "c_test",
                    "char_start": 0,
                    "char_end": 10,
                    "snippet": "new concept",
                }],
                "confidence": 0.7,
            }],
        }
        resp = client.post(f"/projects/{pid}/patches", json={"patch": patch})
        assert resp.status_code == 200
        data = resp.json()
        assert data["accepted"] is True
        assert "new_graph_id" in data

    def test_submit_invalid_patch_no_provenance(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        patch = {
            "base_id": graph_id,
            "author": "test_user",
            "intent": "add node",
            "reason": "testing",
            "verification": "verified",
            "add_nodes": [{
                "id": "n_bad",
                "label": "BadNode",
                "kind": "concept",
                "provenance": [],
                "confidence": 0.5,
            }],
        }
        resp = client.post(f"/projects/{pid}/patches", json={"patch": patch})
        assert resp.status_code == 400
        data = resp.json()
        assert data["accepted"] is False
        assert any("provenance" in r for r in data["reasons"])

    def test_submit_invalid_patch_no_reason(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        patch = {
            "base_id": graph_id,
            "author": "test_user",
            "intent": "add",
            "reason": "",
            "verification": "verified",
            "add_nodes": [],
        }
        resp = client.post(f"/projects/{pid}/patches", json={"patch": patch})
        assert resp.status_code == 422  # Pydantic validation error

    def test_list_patches(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.get(f"/projects/{pid}/patches")
        assert resp.status_code == 200
        assert "patches" in resp.json()


class TestEvents:
    def test_list_events(self, client):
        resp = client.get("/events")
        assert resp.status_code == 200
        assert "events" in resp.json()

    def test_event_kinds(self, client):
        resp = client.get("/events/kinds")
        assert resp.status_code == 200
        kinds = resp.json()["kinds"]
        assert "node.created" in kinds


class TestCognitiveEndpoints:
    """Tests for the cognitive API endpoints (iteration 17)."""

    def test_cognitive_cycle(self, project_with_doc):
        """POST /cognitive/cycle should run a cognitive cycle."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        resp = client.post(f"/projects/{pid}/cognitive/cycle")
        assert resp.status_code == 200
        data = resp.json()
        assert "input_graph_id" in data
        assert "final_graph_id" in data
        assert "cycles_completed" in data
        assert data["cycles_completed"] >= 1

    def test_cognitive_cycle_no_graph(self, client, tmp_path):
        """POST /cognitive/cycle should 404 if no graph exists."""
        p = str(tmp_path / "empty-proj")
        resp = client.post("/projects", json={"path": p, "name": "Empty"})
        pid = resp.json()["id"]
        resp = client.post(f"/projects/{pid}/cognitive/cycle")
        assert resp.status_code == 404

    def test_explain_node(self, project_with_doc):
        """GET /nodes/{node_id}/explain should return an explanation."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        if not nodes:
            pytest.skip("No nodes in graph")
        node_id = nodes[0]["id"]

        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/{node_id}/explain")
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_id"] == node_id
        assert "summary" in data
        assert "evidence" in data

    def test_explain_nonexistent_node(self, project_with_doc):
        """GET /nodes/{node_id}/explain should handle nonexistent nodes."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/nonexistent/explain")
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_label"] == "unknown"

    def test_structured_query(self, project_with_doc):
        """POST /graphs/{graph_id}/query should run a structured query."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(f"/projects/{pid}/graphs/{graph_id}/query", json={"q": "active"})
        assert resp.status_code == 200
        data = resp.json()
        assert "node_count" in data
        assert "explanation" in data

    def test_structured_query_by_kind(self, project_with_doc):
        """POST /query with kind: filter should work."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(f"/projects/{pid}/graphs/{graph_id}/query", json={"q": "kind:tool"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_count"] >= 0

    def test_timeline(self, project_with_doc):
        """GET /timeline should return graph versions."""
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.get(f"/projects/{pid}/timeline")
        assert resp.status_code == 200
        data = resp.json()
        assert "versions" in data
        assert "timeline" in data
        assert len(data["versions"]) >= 1

    def test_timeline_empty_project(self, client, tmp_path):
        """GET /timeline on empty project should return empty lists."""
        p = str(tmp_path / "empty-timeline")
        resp = client.post("/projects", json={"path": p, "name": "Empty"})
        pid = resp.json()["id"]
        resp = client.get(f"/projects/{pid}/timeline")
        assert resp.status_code == 200
        data = resp.json()
        assert data["versions"] == []
        assert data["timeline"] == []

    def test_diff_graphs(self, project_with_doc):
        """GET /graphs/{g1}/diff/{g2} should compute a temporal diff."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        # Diff the graph with itself (should be empty)
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/diff/{graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["from_graph_id"] == graph_id
        assert data["to_graph_id"] == graph_id
        assert data["summary"]["nodes_added"] == 0

    def test_diff_nonexistent_graph(self, project_with_doc):
        """GET /diff with nonexistent graph should 404."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/diff/nonexistent")
        assert resp.status_code == 404
