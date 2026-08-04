"""Tests for the semantic search + build-embeddings endpoints."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _embedding_indexes, _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    _embedding_indexes.clear()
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


class TestSemanticSearchEndpoint:
    def test_returns_results_for_a_query(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "detection model"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "indexed" in data
        assert isinstance(data["results"], list)
        # The graph has nodes, so we expect at least one result.
        assert len(data["results"]) > 0

    def test_each_result_has_required_fields(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "inference"},
        )
        assert resp.status_code == 200
        for r in resp.json()["results"]:
            assert "node_id" in r
            assert "label" in r
            assert "kind" in r
            assert "score" in r
            assert "preview" in r

    def test_results_are_sorted_by_score_descending(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model", "top_k": 10},
        )
        assert resp.status_code == 200
        scores = [r["score"] for r in resp.json()["results"]]
        assert scores == sorted(scores, reverse=True)

    def test_top_k_limits_result_count(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        node_count = len(ingest_data["graph"]["nodes"])

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model", "top_k": 1},
        )
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) <= 1
        # If the graph has at least one node we should get exactly one.
        if node_count >= 1:
            assert len(results) == 1

    def test_node_kinds_filter(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        nodes = ingest_data["graph"]["nodes"]
        kinds = {n["kind"] for n in nodes}
        assert len(kinds) >= 1
        target_kind = next(iter(kinds))

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model", "node_kinds": [target_kind], "top_k": 20},
        )
        assert resp.status_code == 200
        for r in resp.json()["results"]:
            assert r["kind"] == target_kind

    def test_min_score_filter(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        # First get all results with no threshold.
        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model", "min_score": 0.0, "top_k": 50},
        )
        assert resp.status_code == 200
        all_scores = [r["score"] for r in resp.json()["results"]]
        assert len(all_scores) > 0

        # Now apply a threshold above the minimum score.
        threshold = min(all_scores) + 0.01
        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model", "min_score": threshold, "top_k": 50},
        )
        assert resp.status_code == 200
        for r in resp.json()["results"]:
            assert r["score"] >= threshold

    def test_empty_query_returns_no_results(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "   "},
        )
        assert resp.status_code == 200
        assert resp.json()["results"] == []

    def test_indexed_flag_false_before_build(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model"},
        )
        assert resp.status_code == 200
        # No build has been called yet → indexed should be False.
        assert resp.json()["indexed"] is False

    def test_nonexistent_graph_returns_404(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(
            f"/projects/{pid}/graphs/nonexistent/semantic-search",
            json={"query": "model"},
        )
        assert resp.status_code == 404

    def test_nonexistent_project_returns_404(self):
        client = TestClient(app)
        resp = client.post(
            "/projects/nonexistent/graphs/g1/semantic-search",
            json={"query": "model"},
        )
        assert resp.status_code == 404


class TestBuildEmbeddingsEndpoint:
    def test_build_returns_indexed_node_count(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]
        node_count = len(ingest_data["graph"]["nodes"])

        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/build-embeddings",
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["built"] is True
        assert data["graph_id"] == graph_id
        assert data["indexed_nodes"] == node_count
        assert "provider" in data
        assert "model" in data

    def test_build_caches_index_for_subsequent_search(self, project_with_doc):
        pid, ingest_data = project_with_doc
        client = TestClient(app)
        graph_id = ingest_data["graph"]["id"]

        # Build the index first.
        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/build-embeddings",
        )
        assert resp.status_code == 200

        # Now a search should report indexed=True.
        resp = client.post(
            f"/projects/{pid}/graphs/{graph_id}/semantic-search",
            json={"query": "model"},
        )
        assert resp.status_code == 200
        assert resp.json()["indexed"] is True

    def test_build_nonexistent_graph_returns_404(self, project_with_doc):
        pid, _ = project_with_doc
        client = TestClient(app)
        resp = client.post(
            f"/projects/{pid}/graphs/nonexistent/build-embeddings",
        )
        assert resp.status_code == 404

    def test_build_nonexistent_project_returns_404(self):
        client = TestClient(app)
        resp = client.post(
            "/projects/nonexistent/graphs/g1/build-embeddings",
        )
        assert resp.status_code == 404
