"""Tests for the Jupyter kernel endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _jupyter_executor, _jupyter_kernel_manager, _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    # Reset the shared kernel manager so kernels from prior tests don't leak.
    _jupyter_kernel_manager._kernels.clear()  # noqa: SLF001
    _jupyter_kernel_manager._clients.clear()  # noqa: SLF001
    _jupyter_executor._execution_counts.clear()  # noqa: SLF001
    return TestClient(app)


@pytest.fixture
def project_id(client, tmp_path):
    """Create a project and return its id."""
    p = str(tmp_path / "jupyter-proj")
    resp = client.post("/projects", json={"path": p, "name": "Jupyter Test"})
    assert resp.status_code == 200
    return resp.json()["id"]


def test_get_jupyter_status(client, project_id):
    resp = client.get(f"/projects/{project_id}/jupyter/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "available" in data
    assert isinstance(data["available"], bool)
    assert "kernels" in data
    assert isinstance(data["kernels"], list)


def test_start_kernel(client, project_id):
    resp = client.post(f"/projects/{project_id}/jupyter/kernels", json={"kernel_name": "python3"})
    assert resp.status_code == 200
    data = resp.json()
    assert "kernel_id" in data
    assert isinstance(data["kernel_id"], str)
    assert len(data["kernel_id"]) > 0


def test_list_kernels(client, project_id):
    # Start a kernel first.
    start = client.post(f"/projects/{project_id}/jupyter/kernels", json={"kernel_name": "python3"})
    kernel_id = start.json()["kernel_id"]

    resp = client.get(f"/projects/{project_id}/jupyter/kernels")
    assert resp.status_code == 200
    kernels = resp.json()["kernels"]
    assert any(k["kernel_id"] == kernel_id for k in kernels)
    assert all(k["status"] == "running" for k in kernels)


def test_execute_code(client, project_id):
    start = client.post(f"/projects/{project_id}/jupyter/kernels", json={"kernel_name": "python3"})
    kernel_id = start.json()["kernel_id"]

    resp = client.post(
        f"/projects/{project_id}/jupyter/kernels/{kernel_id}/execute",
        json={"code": "print('hello world')"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "hello world" in data["stdout"]
    assert data["execution_count"] >= 1


def test_restart_kernel(client, project_id):
    start = client.post(f"/projects/{project_id}/jupyter/kernels", json={"kernel_name": "python3"})
    kernel_id = start.json()["kernel_id"]

    resp = client.post(f"/projects/{project_id}/jupyter/kernels/{kernel_id}/restart")
    assert resp.status_code == 200
    assert resp.json()["restarted"] is True


def test_stop_kernel(client, project_id):
    start = client.post(f"/projects/{project_id}/jupyter/kernels", json={"kernel_name": "python3"})
    kernel_id = start.json()["kernel_id"]

    resp = client.delete(f"/projects/{project_id}/jupyter/kernels/{kernel_id}")
    assert resp.status_code == 200
    assert resp.json()["stopped"] is True

    # Stopping again should 404 (kernel is no longer running).
    resp = client.delete(f"/projects/{project_id}/jupyter/kernels/{kernel_id}")
    assert resp.status_code == 404


def test_execute_on_missing_kernel_404(client, project_id):
    resp = client.post(
        f"/projects/{project_id}/jupyter/kernels/no-such-kernel/execute",
        json={"code": "1 + 1"},
    )
    assert resp.status_code == 404


def test_status_unknown_project_404(client):
    resp = client.get("/projects/no-such-project/jupyter/status")
    assert resp.status_code == 404
