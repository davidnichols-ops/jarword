"""Tests for track changes endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with a document. Returns (project_id, doc_id)."""
    p = str(tmp_path / "track-changes-proj")
    resp = client.post("/projects", json={"path": p, "name": "Track Changes Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={"content": "Hello World", "title": "Test Doc"},
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_create_and_list_track_change(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes",
        json={
            "author": "alice",
            "change_type": "insert",
            "char_start": 5,
            "char_end": 5,
            "new_text": ",",
        },
    )
    assert resp.status_code == 200
    change = resp.json()
    assert change["author"] == "alice"
    assert change["change_type"] == "insert"
    assert change["status"] == "pending"
    change_id = change["id"]

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/changes")
    assert resp.status_code == 200
    changes = resp.json()["changes"]
    assert len(changes) == 1
    assert changes[0]["id"] == change_id


def test_accept_track_change(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes",
        json={
            "author": "bob",
            "change_type": "insert",
            "char_start": 0,
            "char_end": 0,
            "new_text": "X",
        },
    )
    change_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/{change_id}/accept"
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "accepted"

    resp = client.get(
        f"/projects/{project_id}/documents/{doc_id}/changes?status=pending"
    )
    assert len(resp.json()["changes"]) == 0

    resp = client.get(
        f"/projects/{project_id}/documents/{doc_id}/changes?status=accepted"
    )
    assert len(resp.json()["changes"]) == 1


def test_reject_track_change(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes",
        json={
            "author": "bob",
            "change_type": "delete",
            "char_start": 0,
            "char_end": 5,
            "old_text": "Hello",
        },
    )
    change_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/{change_id}/reject"
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"


def test_accept_nonexistent_change(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/nonexistent/accept"
    )
    assert resp.status_code == 404


def test_reject_nonexistent_change(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/nonexistent/reject"
    )
    assert resp.status_code == 404


def test_accept_all(client, project_with_doc):
    project_id, doc_id = project_with_doc

    for i in range(3):
        client.post(
            f"/projects/{project_id}/documents/{doc_id}/changes",
            json={
                "author": "alice",
                "change_type": "insert",
                "char_start": i,
                "char_end": i,
                "new_text": f"x{i}",
            },
        )

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/accept-all"
    )
    assert resp.status_code == 200
    assert resp.json()["accepted"] == 3


def test_reject_all(client, project_with_doc):
    project_id, doc_id = project_with_doc

    for i in range(2):
        client.post(
            f"/projects/{project_id}/documents/{doc_id}/changes",
            json={
                "author": "alice",
                "change_type": "insert",
                "char_start": i,
                "char_end": i,
                "new_text": f"y{i}",
            },
        )

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/changes/reject-all"
    )
    assert resp.status_code == 200
    assert resp.json()["rejected"] == 2
