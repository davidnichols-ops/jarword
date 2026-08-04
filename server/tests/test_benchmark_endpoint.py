"""Tests for the benchmark endpoint (POST /projects/{project_id}/benchmark)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_id(client, tmp_path):
    """Create a project and return its id."""
    p = str(tmp_path / "bench-proj")
    resp = client.post("/projects", json={"path": p, "name": "Bench"})
    assert resp.status_code == 200
    return resp.json()["id"]


class TestBenchmarkEndpoint:
    def test_returns_404_for_unknown_project(self, client):
        resp = client.post("/projects/nonexistent/benchmark", json={"scales": [100]})
        assert resp.status_code == 404

    def test_runs_benchmarks_with_small_scales(self, client, project_id):
        """The endpoint should run benchmarks and return structured results."""
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "benchmarks": ["all"], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert "baseline" in data
        assert "regressions" in data

    def test_results_have_required_fields(self, client, project_id):
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) > 0
        for r in results:
            assert "name" in r
            assert "scale" in r
            assert "duration_ms" in r
            assert "ops_per_sec" in r
            assert "memory_mb" in r

    def test_runs_all_benchmark_names(self, client, project_id):
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        names = {r["name"] for r in resp.json()["results"]}
        expected = {
            "graph_creation",
            "patch_application",
            "query",
            "extraction",
            "embedding",
            "semantic_search",
        }
        assert expected.issubset(names)

    def test_baseline_populated(self, client, project_id):
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        baseline = resp.json()["baseline"]
        assert "graph_creation" in baseline
        assert "100" in baseline["graph_creation"]

    def test_regressions_is_a_list(self, client, project_id):
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        assert isinstance(resp.json()["regressions"], list)

    def test_default_benchmarks_field(self, client, project_id):
        """The endpoint should accept the default benchmarks field."""
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100], "benchmarks": ["all"], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["results"]) >= 6

    def test_multiple_scales_produce_multiple_results(self, client, project_id):
        resp = client.post(
            f"/projects/{project_id}/benchmark",
            json={"scales": [100, 200], "query_count": 5, "patch_count": 5},
        )
        assert resp.status_code == 200
        results = resp.json()["results"]
        scales = {r["scale"] for r in results}
        assert 100 in scales
        assert 200 in scales
