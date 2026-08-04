"""Tests for the cognitive agent endpoints."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _agent_history, _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    _agent_history.clear()
    return TestClient(app)


@pytest.fixture
def project_with_graph(client, tmp_path):
    """Create a project with an ingested document (and thus a head graph).

    Returns the project_id. The ingested text contains claim-like content so
    that the Critic/Research agents have something to find.
    """
    p = str(tmp_path / "agent-proj")
    resp = client.post("/projects", json={"path": p, "name": "Agent Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": (
                "# Agent Test Doc\n\n"
                "The system uses YOLO11 for detection and CoreML for inference. "
                "YOLO11 is a real-time object detector."
            ),
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id


# ─── run agent ──────────────────────────────────────────────────────────


class TestRunAgent:
    def test_run_critic_returns_proposals(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/critic/run",
            json={},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent_type"] == "critic"
        assert body["status"] == "completed"
        assert "proposed_patches" in body
        assert "reasoning" in body
        assert "duration_ms" in body
        assert isinstance(body["duration_ms"], int)
        assert body["duration_ms"] >= 0

    def test_run_research_agent(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/research/run",
            json={},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent_type"] == "research"
        assert body["status"] == "completed"

    def test_run_architecture_agent(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/architecture/run",
            json={},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent_type"] == "architecture"

    def test_run_teacher_agent(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/teacher/run",
            json={},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent_type"] == "teacher"

    def test_run_with_focus_area_and_depth(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/critic/run",
            json={"focus_area": "claims", "depth": 3, "model": "gpt-4"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "completed"

    def test_run_unknown_agent_returns_404(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/agents/nonexistent/run",
            json={},
        )
        assert resp.status_code == 404
        assert "Unknown agent type" in resp.json()["detail"]

    def test_run_agent_nonexistent_project(self, client):
        resp = client.post("/projects/nonexistent/agents/critic/run", json={})
        assert resp.status_code == 404

    def test_proposed_patches_are_serialized(self, client, project_with_graph):
        """Proposed patches must contain plain dicts (not Pydantic objects)."""
        resp = client.post(
            f"/projects/{project_with_graph}/agents/critic/run",
            json={},
        )
        body = resp.json()
        for patch in body["proposed_patches"]:
            assert "intent" in patch
            assert "reason" in patch
            assert "verification" in patch
            assert "add_nodes" in patch
            assert "add_edges" in patch
            for node in patch["add_nodes"]:
                assert isinstance(node, dict)
                assert "id" in node
                assert "label" in node
            for edge in patch["add_edges"]:
                assert isinstance(edge, dict)
                assert "src" in edge
                assert "dst" in edge


# ─── agent history ──────────────────────────────────────────────────────


class TestAgentHistory:
    def test_history_empty_initially(self, client, project_with_graph):
        resp = client.get(f"/projects/{project_with_graph}/agents/history")
        assert resp.status_code == 200
        body = resp.json()
        assert body["history"] == []

    def test_history_records_run(self, client, project_with_graph):
        # Run an agent first.
        client.post(
            f"/projects/{project_with_graph}/agents/critic/run",
            json={},
        )
        resp = client.get(f"/projects/{project_with_graph}/agents/history")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["history"]) == 1
        record = body["history"][0]
        assert record["agent_type"] == "critic"
        assert record["status"] == "completed"
        assert "run_at" in record
        assert "duration_ms" in record

    def test_history_records_multiple_runs(self, client, project_with_graph):
        client.post(f"/projects/{project_with_graph}/agents/critic/run", json={})
        client.post(f"/projects/{project_with_graph}/agents/teacher/run", json={})
        resp = client.get(f"/projects/{project_with_graph}/agents/history")
        body = resp.json()
        assert len(body["history"]) == 2
        assert body["history"][0]["agent_type"] == "critic"
        assert body["history"][1]["agent_type"] == "teacher"

    def test_history_nonexistent_project(self, client):
        resp = client.get("/projects/nonexistent/agents/history")
        assert resp.status_code == 404


# ─── list agents ────────────────────────────────────────────────────────


class TestListAgents:
    def test_list_agents_returns_four(self, client, project_with_graph):
        resp = client.get(f"/projects/{project_with_graph}/agents")
        assert resp.status_code == 200
        body = resp.json()
        names = {a["agent_type"] for a in body["agents"]}
        assert names == {"critic", "research", "architecture", "teacher"}

    def test_list_agents_has_descriptions(self, client, project_with_graph):
        resp = client.get(f"/projects/{project_with_graph}/agents")
        body = resp.json()
        for agent in body["agents"]:
            assert agent["description"]
            assert agent["name"]

    def test_list_agents_nonexistent_project(self, client):
        resp = client.get("/projects/nonexistent/agents")
        assert resp.status_code == 404
