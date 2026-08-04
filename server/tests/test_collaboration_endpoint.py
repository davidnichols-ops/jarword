"""Tests for the collaboration endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _collab_manager, _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    # Reset the in-memory collaboration manager between tests.
    _collab_manager._sessions.clear()
    return TestClient(app)


@pytest.fixture
def project_id(client, tmp_path):
    """Create a project and return its id."""
    p = str(tmp_path / "collab-proj")
    resp = client.post("/projects", json={"path": p, "name": "Collab Test"})
    assert resp.status_code == 200
    return resp.json()["id"]


def test_create_session(client, project_id):
    resp = client.post(f"/projects/{project_id}/collaboration/sessions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"]
    assert data["project_id"] == project_id
    assert data["participants"] == []
    assert data["created_at"]


def test_list_sessions(client, project_id):
    # Initially empty.
    resp = client.get(f"/projects/{project_id}/collaboration/sessions")
    assert resp.status_code == 200
    assert resp.json()["sessions"] == []

    # Create one.
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]

    resp = client.get(f"/projects/{project_id}/collaboration/sessions")
    assert resp.status_code == 200
    sessions = resp.json()["sessions"]
    assert len(sessions) == 1
    assert sessions[0]["session_id"] == session_id


def test_get_session(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]

    resp = client.get(f"/projects/{project_id}/collaboration/sessions/{session_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] == session_id
    assert data["project_id"] == project_id
    assert data["closed"] is False


def test_get_session_not_found(client, project_id):
    resp = client.get(f"/projects/{project_id}/collaboration/sessions/missing")
    assert resp.status_code == 404


def test_add_participant(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]

    resp = client.post(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants",
        json={"participant_id": "alice"},
    )
    assert resp.status_code == 200
    assert resp.json()["participants"] == ["alice"]

    # Adding the same participant is idempotent.
    resp = client.post(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants",
        json={"participant_id": "alice"},
    )
    assert resp.status_code == 200
    assert resp.json()["participants"] == ["alice"]

    # Add a second participant.
    resp = client.post(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants",
        json={"participant_id": "bob"},
    )
    assert resp.status_code == 200
    assert resp.json()["participants"] == ["alice", "bob"]


def test_remove_participant(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]
    client.post(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants",
        json={"participant_id": "alice"},
    )

    resp = client.delete(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants/alice"
    )
    assert resp.status_code == 200
    assert resp.json()["participants"] == []


def test_remove_participant_not_found(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]

    resp = client.delete(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants/ghost"
    )
    assert resp.status_code == 404


def test_close_session(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]

    resp = client.post(f"/projects/{project_id}/collaboration/sessions/{session_id}/close")
    assert resp.status_code == 200
    assert resp.json()["closed"] is True

    # Closed sessions are excluded from the list.
    resp = client.get(f"/projects/{project_id}/collaboration/sessions")
    assert resp.json()["sessions"] == []

    # Closing again fails.
    resp = client.post(f"/projects/{project_id}/collaboration/sessions/{session_id}/close")
    assert resp.status_code == 400


def test_add_participant_to_closed_session(client, project_id):
    create = client.post(f"/projects/{project_id}/collaboration/sessions")
    session_id = create.json()["session_id"]
    client.post(f"/projects/{project_id}/collaboration/sessions/{session_id}/close")

    resp = client.post(
        f"/projects/{project_id}/collaboration/sessions/{session_id}/participants",
        json={"participant_id": "alice"},
    )
    assert resp.status_code == 400
