"""Tests for the inline comments module."""

from __future__ import annotations

import sqlite3

from jarword_core.comments import CommentStore


def _make_store() -> CommentStore:
    conn = sqlite3.connect(":memory:")
    return CommentStore(conn)


def test_add_and_get_comment():
    store = _make_store()
    comment = store.add_comment("doc1", "alice", 0, 10, "This is wrong")
    assert comment.document_id == "doc1"
    assert comment.author == "alice"
    assert comment.text == "This is wrong"
    assert comment.char_start == 0
    assert comment.char_end == 10
    assert comment.resolved is False
    assert comment.parent_id is None

    comments = store.get_comments("doc1")
    assert len(comments) == 1
    assert comments[0].id == comment.id


def test_reply_to_thread():
    store = _make_store()
    c1 = store.add_comment("doc1", "alice", 0, 10, "Original comment")
    reply = store.reply_to_thread(c1.thread_id, "bob", "I agree")
    assert reply is not None
    assert reply.thread_id == c1.thread_id
    assert reply.parent_id == c1.id
    assert reply.author == "bob"
    assert reply.text == "I agree"

    thread = store.get_thread(c1.thread_id)
    assert len(thread) == 2
    assert thread[0].id == c1.id
    assert thread[1].id == reply.id


def test_reply_to_nonexistent_thread():
    store = _make_store()
    reply = store.reply_to_thread("nonexistent", "bob", "text")
    assert reply is None


def test_resolve_thread():
    store = _make_store()
    c1 = store.add_comment("doc1", "alice", 0, 10, "Comment 1")
    store.reply_to_thread(c1.thread_id, "bob", "Reply 1")

    count = store.resolve_thread(c1.thread_id)
    assert count == 2

    thread = store.get_thread(c1.thread_id)
    assert all(c.resolved for c in thread)


def test_unresolve_thread():
    store = _make_store()
    c1 = store.add_comment("doc1", "alice", 0, 10, "Comment")
    store.resolve_thread(c1.thread_id)
    store.unresolve_thread(c1.thread_id)

    thread = store.get_thread(c1.thread_id)
    assert not thread[0].resolved


def test_delete_comment():
    store = _make_store()
    c = store.add_comment("doc1", "alice", 0, 10, "To delete")
    assert store.delete_comment(c.id) is True
    assert len(store.get_comments("doc1")) == 0
    assert store.delete_comment("nonexistent") is False


def test_delete_thread():
    store = _make_store()
    c1 = store.add_comment("doc1", "alice", 0, 10, "First")
    store.reply_to_thread(c1.thread_id, "bob", "Reply")
    count = store.delete_thread(c1.thread_id)
    assert count == 2
    assert len(store.get_comments("doc1")) == 0


def test_get_threads():
    store = _make_store()
    c1 = store.add_comment("doc1", "alice", 5, 15, "Thread 1 comment")
    store.reply_to_thread(c1.thread_id, "bob", "Thread 1 reply")
    store.add_comment("doc1", "charlie", 0, 5, "Thread 2 comment")

    threads = store.get_threads("doc1")
    assert len(threads) == 2
    # Threads ordered by char_start
    assert threads[0]["char_start"] == 0
    assert threads[1]["char_start"] == 5
    assert len(threads[0]["comments"]) == 1
    assert len(threads[1]["comments"]) == 2
    assert threads[0]["author"] == "charlie"
    assert threads[1]["author"] == "alice"


def test_to_dict():
    store = _make_store()
    c = store.add_comment("doc1", "alice", 0, 10, "Test")
    d = c.to_dict()
    assert d["id"] == c.id
    assert d["document_id"] == "doc1"
    assert d["author"] == "alice"
    assert d["text"] == "Test"
    assert d["resolved"] is False
    assert d["parent_id"] is None


def test_multiple_documents():
    store = _make_store()
    store.add_comment("doc1", "alice", 0, 10, "Doc1 comment")
    store.add_comment("doc2", "bob", 0, 10, "Doc2 comment")

    assert len(store.get_comments("doc1")) == 1
    assert len(store.get_comments("doc2")) == 1
