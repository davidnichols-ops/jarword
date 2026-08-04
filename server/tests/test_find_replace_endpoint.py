"""Tests for find & replace endpoint."""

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
    p = str(tmp_path / "find-replace-proj")
    resp = client.post("/projects", json={"path": p, "name": "Find Replace Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={"content": "Hello World, Hello Universe", "title": "Test"},
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_find_only(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "Hello"},
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["count"] == 2
    assert result["replaced"] == 0
    assert len(result["matches"]) == 2
    assert result["matches"][0]["text"] == "Hello"


def test_replace_first(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "Hello", "replacement": "Hi", "apply": True},
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["replaced"] == 1
    assert result["content"] == "Hi World, Hello Universe"


def test_replace_all(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "Hello", "replacement": "Hi", "replace_all": True, "apply": True},
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["replaced"] == 2
    assert result["content"] == "Hi World, Hi Universe"


def test_find_case_sensitive(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "hello", "case_sensitive": True},
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 0


def test_find_regex(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": r"\w+", "regex": True},
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["count"] >= 4  # Hello, World, Hello, Universe


def test_find_whole_word(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "Hello", "whole_word": True},
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 2


def test_find_no_matches(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "xyz"},
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 0


def test_apply_persists_content(client, project_with_doc):
    project_id, doc_id = project_with_doc

    # Replace and apply
    client.post(
        f"/projects/{project_id}/documents/{doc_id}/find-replace",
        json={"query": "Hello", "replacement": "Hi", "replace_all": True, "apply": True},
    )

    # Verify content was persisted
    resp = client.get(f"/projects/{project_id}/documents/{doc_id}")
    assert "Hi World" in resp.json()["content"]


def test_find_nonexistent_document(client, project_with_doc):
    project_id, _ = project_with_doc
    resp = client.post(
        f"/projects/{project_id}/documents/nonexistent/find-replace",
        json={"query": "test"},
    )
    assert resp.status_code == 404
