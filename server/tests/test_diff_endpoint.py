"""Tests for the GET /projects/{project_id}/graphs/diff endpoint.

This endpoint uses ``diff_graphs`` from the patch module (supplemented with
changed-edge detection) to compute a structural diff between two graph
versions. The tests cover added/removed/changed nodes, added/removed/changed
edges, nonexistent graphs, and the same-graph (empty diff) case.
"""

import pytest
from fastapi.testclient import TestClient
from wordis_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, ingest_data)."""
    p = str(tmp_path / "diff-proj")
    resp = client.post("/projects", json={"path": p, "name": "Diff Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(f"/projects/{project_id}/documents/text", json={
        "content": "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference.",
        "filename": "test.md",
        "format": "md",
    })
    assert resp.status_code == 200
    return project_id, resp.json()


def _make_provenance(doc_id: str) -> list[dict]:
    return [{
        "document_id": doc_id,
        "chunk_id": "c_test",
        "char_start": 0,
        "char_end": 10,
        "snippet": "test span",
    }]


def _submit_patch(client, pid, base_graph_id, patch_body):
    """Submit a patch and return the response data."""
    resp = client.post(f"/projects/{pid}/patches", json={"patch": patch_body})
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestDiffEndpoint:
    def test_same_graph_empty_diff(self, project_with_doc):
        """Diffing a graph with itself returns an empty diff."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={graph_id}&to={graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["added_nodes"] == []
        assert data["removed_nodes"] == []
        assert data["changed_nodes"] == []
        assert data["added_edges"] == []
        assert data["removed_edges"] == []
        assert data["changed_edges"] == []
        summary = data["summary"]
        assert summary["node_additions"] == 0
        assert summary["node_removals"] == 0
        assert summary["node_changes"] == 0
        assert summary["edge_additions"] == 0
        assert summary["edge_removals"] == 0
        assert summary["edge_changes"] == 0

    def test_diff_added_nodes(self, project_with_doc):
        """Diff detects nodes added in the newer version."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]

        patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "add a concept node",
            "reason": "missing concept identified",
            "verification": "traced to source span",
            "add_nodes": [{
                "id": "n_added_1",
                "label": "AddedConcept",
                "kind": "concept",
                "content": "A newly added concept",
                "provenance": _make_provenance(doc_id),
                "confidence": 0.8,
            }],
        }
        result = _submit_patch(client, pid, base_graph_id, patch)
        new_graph_id = result["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={base_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["added_nodes"]) == 1
        assert data["added_nodes"][0]["id"] == "n_added_1"
        assert data["summary"]["node_additions"] == 1

    def test_diff_removed_nodes(self, project_with_doc):
        """Diff detects nodes removed in the newer version."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 1
        node_to_remove = nodes[0]["id"]

        patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "remove a node",
            "reason": "node is no longer relevant",
            "verification": "manually reviewed",
            "remove_node_ids": [node_to_remove],
        }
        result = _submit_patch(client, pid, base_graph_id, patch)
        new_graph_id = result["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={base_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        removed_ids = [n["id"] for n in data["removed_nodes"]]
        assert node_to_remove in removed_ids
        assert data["summary"]["node_removals"] >= 1

    def test_diff_changed_nodes(self, project_with_doc):
        """Diff detects nodes whose content changed between versions."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 1
        original = nodes[0]

        updated_node = dict(original)
        updated_node["content"] = original["content"] + " [updated]"
        updated_node["confidence"] = 0.42

        patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "update node content",
            "reason": "refined the description",
            "verification": "manually verified",
            "update_nodes": [updated_node],
        }
        result = _submit_patch(client, pid, base_graph_id, patch)
        new_graph_id = result["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={base_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        changed_ids = [n["id"] for n in data["changed_nodes"]]
        assert original["id"] in changed_ids
        assert data["summary"]["node_changes"] >= 1

    def test_diff_added_edges(self, project_with_doc):
        """Diff detects edges added in the newer version."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 2
        src_id = nodes[0]["id"]
        dst_id = nodes[1]["id"]

        patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "add an edge",
            "reason": "new relationship discovered",
            "verification": "traced to source span",
            "add_edges": [{
                "id": "e_added_1",
                "src": src_id,
                "dst": dst_id,
                "kind": "relates_to",
                "provenance": _make_provenance(doc_id),
                "confidence": 0.7,
            }],
        }
        result = _submit_patch(client, pid, base_graph_id, patch)
        new_graph_id = result["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={base_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["added_edges"]) == 1
        assert data["added_edges"][0]["id"] == "e_added_1"
        assert data["summary"]["edge_additions"] == 1

    def test_diff_removed_edges(self, project_with_doc):
        """Diff detects edges removed in the newer version."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 2
        src_id = nodes[0]["id"]
        dst_id = nodes[1]["id"]

        # First add an edge so we can remove it in the next version.
        add_patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "add an edge",
            "reason": "temporary relationship",
            "verification": "traced to source span",
            "add_edges": [{
                "id": "e_temp",
                "src": src_id,
                "dst": dst_id,
                "kind": "relates_to",
                "provenance": _make_provenance(doc_id),
                "confidence": 0.7,
            }],
        }
        result1 = _submit_patch(client, pid, base_graph_id, add_patch)
        mid_graph_id = result1["new_graph_id"]

        # Now remove that edge.
        remove_patch = {
            "base_id": mid_graph_id,
            "author": "test",
            "intent": "remove the edge",
            "reason": "relationship invalidated",
            "verification": "manually reviewed",
            "remove_edge_ids": ["e_temp"],
        }
        result2 = _submit_patch(client, pid, mid_graph_id, remove_patch)
        new_graph_id = result2["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={mid_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        removed_edge_ids = [e["id"] for e in data["removed_edges"]]
        assert "e_temp" in removed_edge_ids
        assert data["summary"]["edge_removals"] >= 1

    def test_diff_nonexistent_from_graph(self, project_with_doc):
        """Diff returns 404 when the 'from' graph does not exist."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from=nonexistent&to={graph_id}")
        assert resp.status_code == 404

    def test_diff_nonexistent_to_graph(self, project_with_doc):
        """Diff returns 404 when the 'to' graph does not exist."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={graph_id}&to=nonexistent")
        assert resp.status_code == 404

    def test_diff_nonexistent_project(self, client):
        """Diff returns 404 when the project does not exist."""
        resp = client.get("/projects/nonexistent/graphs/diff?from=a&to=b")
        assert resp.status_code == 404

    def test_diff_summary_counts(self, project_with_doc):
        """The summary block aggregates all change counts correctly."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        base_graph_id = ingest_data["graph"]["id"]
        doc_id = ingest_data["document"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 2

        patch = {
            "base_id": base_graph_id,
            "author": "test",
            "intent": "add node and edge",
            "reason": "enrich the graph",
            "verification": "traced to source span",
            "add_nodes": [{
                "id": "n_summary",
                "label": "SummaryNode",
                "kind": "concept",
                "content": "for summary test",
                "provenance": _make_provenance(doc_id),
                "confidence": 0.6,
            }],
            "add_edges": [{
                "id": "e_summary",
                "src": nodes[0]["id"],
                "dst": "n_summary",
                "kind": "supports",
                "provenance": _make_provenance(doc_id),
                "confidence": 0.5,
            }],
        }
        result = _submit_patch(client, pid, base_graph_id, patch)
        new_graph_id = result["new_graph_id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={base_graph_id}&to={new_graph_id}")
        assert resp.status_code == 200
        summary = resp.json()["summary"]
        assert summary["node_additions"] == 1
        assert summary["edge_additions"] == 1
        assert summary["node_removals"] == 0
        assert summary["node_changes"] == 0
        assert summary["edge_removals"] == 0
        assert summary["edge_changes"] == 0

    def test_diff_response_shape(self, project_with_doc):
        """The response contains all required top-level keys."""
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.get(f"/projects/{pid}/graphs/diff?from={graph_id}&to={graph_id}")
        assert resp.status_code == 200
        data = resp.json()
        for key in (
            "added_nodes",
            "removed_nodes",
            "changed_nodes",
            "added_edges",
            "removed_edges",
            "changed_edges",
            "summary",
        ):
            assert key in data, f"missing key: {key}"
        for key in (
            "node_additions",
            "node_removals",
            "node_changes",
            "edge_additions",
            "edge_removals",
            "edge_changes",
        ):
            assert key in data["summary"], f"missing summary key: {key}"
