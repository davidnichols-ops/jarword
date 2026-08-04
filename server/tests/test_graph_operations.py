"""Tests for the graph operation endpoints (merge / split / extract)."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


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

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": (
                "# Test Document\n\n"
                "The system uses YOLO11 for detection and CoreML for inference. "
                "ResNet is the backbone model."
            ),
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id, resp.json()


class TestMergeEndpoint:
    def test_merge_two_nodes(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 2

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/merge",
            json={"node_ids": [nodes[0]["id"], nodes[1]["id"]]},
        )
        assert resp.status_code == 200
        data = resp.json()
        # Two nodes merged into one
        assert data["node_count"] == len(nodes) - 1
        # The merged node is the one whose label contains "+"
        merged = next(n for n in data["nodes"] if "+" in n["label"])
        assert nodes[0]["label"] in merged["label"]
        assert nodes[1]["label"] in merged["label"]

    def test_merge_requires_two_nodes(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/merge",
            json={"node_ids": [nodes[0]["id"]]},
        )
        assert resp.status_code == 400

    def test_merge_nonexistent_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/merge",
            json={"node_ids": [nodes[0]["id"], "nonexistent"]},
        )
        assert resp.status_code == 400

    def test_merge_nonexistent_graph(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(
            f"/projects/{pid}/graphs/nonexistent/merge",
            json={"node_ids": ["a", "b"]},
        )
        assert resp.status_code == 404


class TestSplitEndpoint:
    def test_split_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        node_id = nodes[0]["id"]
        original_count = len(nodes)

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/split",
            json={"node_id": node_id, "count": 2},
        )
        assert resp.status_code == 200
        data = resp.json()
        # One node removed, two added → net +1
        assert data["node_count"] == original_count + 1

    def test_split_with_count(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        node_id = nodes[0]["id"]
        original_count = len(nodes)

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/split",
            json={"node_id": node_id, "count": 3},
        )
        assert resp.status_code == 200
        data = resp.json()
        # One removed, three added → net +2
        assert data["node_count"] == original_count + 2

    def test_split_requires_count_ge_2(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/split",
            json={"node_id": nodes[0]["id"], "count": 1},
        )
        assert resp.status_code == 400

    def test_split_nonexistent_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/split",
            json={"node_id": "nonexistent", "count": 2},
        )
        assert resp.status_code == 400


class TestExtractEndpoint:
    def test_extract_subgraph(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        assert len(nodes) >= 2

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/extract",
            json={"node_ids": [nodes[0]["id"], nodes[1]["id"]]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_count"] == 2
        # parent_id should point to the source graph
        assert data["parent_id"] == graph_id

    def test_extract_single_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/extract",
            json={"node_ids": [nodes[0]["id"]]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_count"] == 1

    def test_extract_requires_nodes(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/extract",
            json={"node_ids": []},
        )
        assert resp.status_code == 400

    def test_extract_nonexistent_node(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/extract",
            json={"node_ids": [nodes[0]["id"], "nonexistent"]},
        )
        assert resp.status_code == 400
