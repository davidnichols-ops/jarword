"""Tests for the version history module."""

from __future__ import annotations

import sqlite3

from jarword_core.version_history import VersionHistoryStore


def _make_store() -> VersionHistoryStore:
    conn = sqlite3.connect(":memory:")
    return VersionHistoryStore(conn)


def test_create_snapshot():
    store = _make_store()
    snap = store.create_snapshot("doc1", "Hello World", title="Test", author="alice")
    assert snap.document_id == "doc1"
    assert snap.content == "Hello World"
    assert snap.title == "Test"
    assert snap.author == "alice"
    assert snap.version == 1


def test_auto_increment_version():
    store = _make_store()
    s1 = store.create_snapshot("doc1", "v1")
    s2 = store.create_snapshot("doc1", "v2")
    s3 = store.create_snapshot("doc1", "v3")
    assert s1.version == 1
    assert s2.version == 2
    assert s3.version == 3


def test_get_versions():
    store = _make_store()
    store.create_snapshot("doc1", "v1")
    store.create_snapshot("doc1", "v2")
    store.create_snapshot("doc1", "v3")

    versions = store.get_versions("doc1")
    assert len(versions) == 3
    assert versions[0].version == 3  # descending
    assert versions[1].version == 2
    assert versions[2].version == 1


def test_get_snapshot_by_id():
    store = _make_store()
    snap = store.create_snapshot("doc1", "content")
    fetched = store.get_snapshot(snap.id)
    assert fetched is not None
    assert fetched.id == snap.id
    assert store.get_snapshot("nonexistent") is None


def test_get_by_version():
    store = _make_store()
    store.create_snapshot("doc1", "v1")
    store.create_snapshot("doc1", "v2")

    snap = store.get_by_version("doc1", 2)
    assert snap is not None
    assert snap.content == "v2"
    assert store.get_by_version("doc1", 99) is None


def test_get_latest():
    store = _make_store()
    store.create_snapshot("doc1", "v1")
    store.create_snapshot("doc1", "v2")
    store.create_snapshot("doc1", "v3")

    latest = store.get_latest("doc1")
    assert latest is not None
    assert latest.version == 3
    assert latest.content == "v3"


def test_get_latest_empty():
    store = _make_store()
    assert store.get_latest("doc1") is None


def test_delete_snapshot():
    store = _make_store()
    snap = store.create_snapshot("doc1", "content")
    assert store.delete_snapshot(snap.id) is True
    assert store.get_snapshot(snap.id) is None
    assert store.delete_snapshot("nonexistent") is False


def test_delete_all_snapshots():
    store = _make_store()
    store.create_snapshot("doc1", "v1")
    store.create_snapshot("doc1", "v2")
    store.create_snapshot("doc2", "other")
    count = store.delete_all_snapshots("doc1")
    assert count == 2
    assert len(store.get_versions("doc1")) == 0
    assert len(store.get_versions("doc2")) == 1


def test_count_snapshots():
    store = _make_store()
    store.create_snapshot("doc1", "v1")
    store.create_snapshot("doc1", "v2")
    assert store.count_snapshots("doc1") == 2
    assert store.count_snapshots("doc2") == 0


def test_to_dict():
    store = _make_store()
    snap = store.create_snapshot("doc1", "content", title="Title", graph_id="graph1", author="bob")
    d = snap.to_dict()
    assert d["id"] == snap.id
    assert d["document_id"] == "doc1"
    assert d["version"] == 1
    assert d["content"] == "content"
    assert d["title"] == "Title"
    assert d["graph_id"] == "graph1"
    assert d["author"] == "bob"


def test_independent_version_sequences():
    store = _make_store()
    s1 = store.create_snapshot("doc1", "a")
    s2 = store.create_snapshot("doc2", "b")
    s3 = store.create_snapshot("doc1", "c")
    assert s1.version == 1
    assert s2.version == 1
    assert s3.version == 2
