"""Tests for the LLM extraction endpoints.

Covers:
- GET  /projects/{project_id}/llm-providers
- POST /projects/{project_id}/documents/{doc_id}/extract-llm
"""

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
    p = str(tmp_path / "llm-proj")
    resp = client.post("/projects", json={"path": p, "name": "LLM Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference.",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id, resp.json()


# ─── GET /llm-providers ─────────────────────────────────────────────────


class TestLLMProviders:
    def test_list_providers_returns_three_providers(self, client, project_with_doc):
        project_id, _ = project_with_doc
        resp = client.get(f"/projects/{project_id}/llm-providers")
        assert resp.status_code == 200
        body = resp.json()
        names = [p["name"] for p in body["providers"]]
        assert "ollama" in names
        assert "mlx" in names
        assert "openai" in names
        assert len(body["providers"]) == 3

    def test_providers_have_availability_flag(self, client, project_with_doc):
        project_id, _ = project_with_doc
        resp = client.get(f"/projects/{project_id}/llm-providers")
        body = resp.json()
        for p in body["providers"]:
            assert "available" in p
            assert isinstance(p["available"], bool)
            assert "models" in p
            assert isinstance(p["models"], list)

    def test_providers_have_labels(self, client, project_with_doc):
        project_id, _ = project_with_doc
        resp = client.get(f"/projects/{project_id}/llm-providers")
        body = resp.json()
        for p in body["providers"]:
            assert "label" in p
            assert len(p["label"]) > 0

    def test_list_providers_nonexistent_project(self, client):
        resp = client.get("/projects/nonexistent/llm-providers")
        assert resp.status_code == 404


# ─── POST /extract-llm ──────────────────────────────────────────────────


class TestExtractLLM:
    def test_extract_llm_returns_nodes_and_edges(self, client, project_with_doc):
        """With no LLM running, extraction falls back to deterministic mode."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "nodes" in body
        assert "edges" in body
        assert "confidence_scores" in body
        assert "duration_ms" in body
        assert isinstance(body["duration_ms"], int)
        assert body["duration_ms"] >= 0
        assert body["node_count"] == len(body["nodes"])
        assert body["edge_count"] == len(body["edges"])

    def test_extract_llm_falls_back_to_deterministic(self, client, project_with_doc):
        """When the provider is unavailable, used_fallback should be True."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        body = resp.json()
        assert body["used_fallback"] is True
        assert len(body["nodes"]) > 0

    def test_extract_llm_confidence_scores_keyed_by_node_id(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        body = resp.json()
        node_ids = {n["id"] for n in body["nodes"]}
        score_ids = set(body["confidence_scores"].keys())
        assert score_ids == node_ids

    def test_extract_llm_with_confidence_threshold(self, client, project_with_doc):
        """Nodes below the threshold should be filtered out."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={
                "provider": "ollama",
                "model": "llama3.1:8b",
                "options": {"confidence_threshold": 0.5},
            },
        )
        body = resp.json()
        for node in body["nodes"]:
            assert node["confidence"] >= 0.5

    def test_extract_llm_with_max_nodes(self, client, project_with_doc):
        """The result should be capped at max_nodes."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={
                "provider": "ollama",
                "model": "llama3.1:8b",
                "options": {"max_nodes": 2},
            },
        )
        body = resp.json()
        assert len(body["nodes"]) <= 2

    def test_extract_llm_edges_filtered_by_surviving_nodes(self, client, project_with_doc):
        """Edges whose endpoints were filtered out should not appear."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={
                "provider": "ollama",
                "model": "llama3.1:8b",
                "options": {"max_nodes": 1},
            },
        )
        body = resp.json()
        kept_ids = {n["id"] for n in body["nodes"]}
        for edge in body["edges"]:
            assert edge["src"] in kept_ids
            assert edge["dst"] in kept_ids

    def test_extract_llm_nonexistent_document(self, client, project_with_doc):
        project_id, _ = project_with_doc
        resp = client.post(
            f"/projects/{project_id}/documents/nonexistent/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        assert resp.status_code == 404
        assert "Document not found" in resp.json()["detail"]

    def test_extract_llm_nonexistent_project(self, client):
        resp = client.post(
            "/projects/nonexistent/documents/doc1/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        assert resp.status_code == 404

    def test_extract_llm_unknown_provider(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "unknown_provider", "model": "test"},
        )
        assert resp.status_code == 400
        assert "Unknown provider" in resp.json()["detail"]

    def test_extract_llm_mlx_provider_falls_back(self, client, project_with_doc):
        """MLX provider should also fall back to deterministic when unavailable."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "mlx", "model": "qwen2.5-7b"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "mlx"
        assert body["used_fallback"] is True
        assert len(body["nodes"]) > 0

    def test_extract_llm_response_has_provider_and_model(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        body = resp.json()
        assert body["provider"] == "ollama"
        assert body["model"] == "llama3.1:8b"

    def test_extract_llm_nodes_have_provenance(self, client, project_with_doc):
        """Every extracted node should carry provenance (non-negotiable per TD-11)."""
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/extract-llm",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        body = resp.json()
        for node in body["nodes"]:
            assert "provenance" in node
            assert isinstance(node["provenance"], list)
            assert len(node["provenance"]) > 0
