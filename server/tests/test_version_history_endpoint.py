"""Tests for version history endpoints."""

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
    p = str(tmp_path / "version-proj")
    resp = client.post("/projects", json={"path": p, "name": "Version Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={"content": "Version 1 content", "title": "Test Doc"},
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_create_and_list_version(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "Snapshot 1", "title": "Test", "author": "alice"},
    )
    assert resp.status_code == 200
    snap = resp.json()
    assert snap["version"] == 1
    assert snap["content"] == "Snapshot 1"
    assert snap["author"] == "alice"

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "Snapshot 2", "author": "bob"},
    )
    assert resp.json()["version"] == 2

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/versions")
    assert resp.status_code == 200
    versions = resp.json()["versions"]
    assert len(versions) == 2
    assert versions[0]["version"] == 2  # descending


def test_get_version_by_number(client, project_with_doc):
    project_id, doc_id = project_with_doc

    client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "V1 content"},
    )
    client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "V2 content"},
    )

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/versions/2")
    assert resp.status_code == 200
    assert resp.json()["content"] == "V2 content"

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/versions/99")
    assert resp.status_code == 404


def test_restore_version(client, project_with_doc):
    project_id, doc_id = project_with_doc

    # Create snapshots
    client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "Original content"},
    )
    client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "Modified content"},
    )

    # Restore to version 1
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions/1/restore"
    )
    assert resp.status_code == 200
    assert resp.json()["restored"] is True
    assert resp.json()["version"] == 1
    assert resp.json()["content"] == "Original content"

    # Verify document content was updated
    resp = client.get(f"/projects/{project_id}/documents/{doc_id}")
    assert resp.json()["content"] == "Original content"


def test_restore_nonexistent_version(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions/99/restore"
    )
    assert resp.status_code == 404


def test_delete_version(client, project_with_doc):
    project_id, doc_id = project_with_doc

    client.post(
        f"/projects/{project_id}/documents/{doc_id}/versions",
        json={"content": "V1"},
    )

    resp = client.delete(
        f"/projects/{project_id}/documents/{doc_id}/versions/1"
    )
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/versions")
    assert len(resp.json()["versions"]) == 0


def test_delete_nonexistent_version(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.delete(
        f"/projects/{project_id}/documents/{doc_id}/versions/99"
    )
    assert resp.status_code == 404
