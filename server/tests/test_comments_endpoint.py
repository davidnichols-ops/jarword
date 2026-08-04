"""Tests for inline comments endpoints."""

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
    p = str(tmp_path / "comments-proj")
    resp = client.post("/projects", json={"path": p, "name": "Comments Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={"content": "Hello World", "title": "Test Doc"},
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_create_and_list_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={
            "author": "alice",
            "char_start": 0,
            "char_end": 5,
            "text": "This looks wrong",
        },
    )
    assert resp.status_code == 200
    comment = resp.json()
    assert comment["author"] == "alice"
    assert comment["text"] == "This looks wrong"
    assert comment["resolved"] is False
    thread_id = comment["thread_id"]

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/comments")
    assert resp.status_code == 200
    threads = resp.json()["threads"]
    assert len(threads) == 1
    assert threads[0]["thread_id"] == thread_id
    assert len(threads[0]["comments"]) == 1


def test_reply_to_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={"author": "alice", "char_start": 0, "char_end": 5, "text": "Original"},
    )
    thread_id = resp.json()["thread_id"]

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/reply",
        json={"author": "bob", "text": "I agree"},
    )
    assert resp.status_code == 200
    reply = resp.json()
    assert reply["author"] == "bob"
    assert reply["parent_id"] is not None
    assert reply["thread_id"] == thread_id

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/comments")
    threads = resp.json()["threads"]
    assert len(threads[0]["comments"]) == 2


def test_resolve_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={"author": "alice", "char_start": 0, "char_end": 5, "text": "Fix this"},
    )
    thread_id = resp.json()["thread_id"]

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/resolve"
    )
    assert resp.status_code == 200
    assert resp.json()["resolved"] == 1

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/comments")
    assert resp.json()["threads"][0]["resolved"] is True


def test_unresolve_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={"author": "alice", "char_start": 0, "char_end": 5, "text": "Fix"},
    )
    thread_id = resp.json()["thread_id"]
    client.post(f"/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/resolve")
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/unresolve"
    )
    assert resp.status_code == 200
    assert resp.json()["unresolved"] == 1


def test_delete_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={"author": "alice", "char_start": 0, "char_end": 5, "text": "Delete me"},
    )
    comment_id = resp.json()["id"]

    resp = client.delete(
        f"/projects/{project_id}/documents/{doc_id}/comments/{comment_id}"
    )
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True

    resp = client.get(f"/projects/{project_id}/documents/{doc_id}/comments")
    assert len(resp.json()["threads"]) == 0


def test_delete_nonexistent_comment(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.delete(
        f"/projects/{project_id}/documents/{doc_id}/comments/nonexistent"
    )
    assert resp.status_code == 404


def test_reply_to_nonexistent_thread(client, project_with_doc):
    project_id, doc_id = project_with_doc
    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments/nonexistent/reply",
        json={"author": "bob", "text": "reply"},
    )
    assert resp.status_code == 404


def test_delete_thread(client, project_with_doc):
    project_id, doc_id = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments",
        json={"author": "alice", "char_start": 0, "char_end": 5, "text": "Thread start"},
    )
    thread_id = resp.json()["thread_id"]
    client.post(
        f"/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/reply",
        json={"author": "bob", "text": "Reply"},
    )

    resp = client.delete(
        f"/projects/{project_id}/documents/{doc_id}/comments/threads/{thread_id}"
    )
    assert resp.status_code == 200
    assert resp.json()["deleted"] == 2
