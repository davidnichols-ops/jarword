"""Tests for the Track Changes module."""

from __future__ import annotations

import sqlite3

from jarword_core.track_changes import (
    ChangeStatus,
    ChangeType,
    TrackChangesStore,
    apply_accepted_changes,
    revert_rejected_changes,
)


def _make_store() -> TrackChangesStore:
    conn = sqlite3.connect(":memory:")
    return TrackChangesStore(conn)


def test_record_and_get_change():
    store = _make_store()
    change = store.record_change(
        document_id="doc1",
        author="alice",
        change_type=ChangeType.INSERT,
        char_start=10,
        char_end=10,
        new_text="hello",
    )
    assert change.document_id == "doc1"
    assert change.author == "alice"
    assert change.change_type == ChangeType.INSERT
    assert change.status == ChangeStatus.PENDING
    assert change.new_text == "hello"

    changes = store.get_changes("doc1")
    assert len(changes) == 1
    assert changes[0].id == change.id


def test_accept_change():
    store = _make_store()
    change = store.record_change(
        document_id="doc1",
        author="alice",
        change_type=ChangeType.INSERT,
        char_start=5,
        char_end=5,
        new_text="world",
    )
    accepted = store.accept_change(change.id)
    assert accepted is not None
    assert accepted.status == ChangeStatus.ACCEPTED

    pending = store.get_changes("doc1", status=ChangeStatus.PENDING)
    assert len(pending) == 0
    accepted_list = store.get_changes("doc1", status=ChangeStatus.ACCEPTED)
    assert len(accepted_list) == 1


def test_reject_change():
    store = _make_store()
    change = store.record_change(
        document_id="doc1",
        author="bob",
        change_type=ChangeType.DELETE,
        char_start=0,
        char_end=5,
        old_text="hello",
    )
    rejected = store.reject_change(change.id)
    assert rejected is not None
    assert rejected.status == ChangeStatus.REJECTED


def test_accept_all():
    store = _make_store()
    for i in range(5):
        store.record_change(
            document_id="doc1",
            author="alice",
            change_type=ChangeType.INSERT,
            char_start=i,
            char_end=i,
            new_text=f"v{i}",
        )
    count = store.accept_all("doc1")
    assert count == 5
    pending = store.get_changes("doc1", status=ChangeStatus.PENDING)
    assert len(pending) == 0


def test_reject_all():
    store = _make_store()
    for i in range(3):
        store.record_change(
            document_id="doc1",
            author="alice",
            change_type=ChangeType.INSERT,
            char_start=i,
            char_end=i,
            new_text=f"x{i}",
        )
    count = store.reject_all("doc1")
    assert count == 3


def test_filter_by_status():
    store = _make_store()
    c1 = store.record_change("doc1", "a", ChangeType.INSERT, 0, 0, new_text="a")
    c2 = store.record_change("doc1", "b", ChangeType.DELETE, 1, 2, old_text="b")
    store.accept_change(c1.id)
    store.reject_change(c2.id)

    all_changes = store.get_changes("doc1")
    assert len(all_changes) == 2

    accepted = store.get_changes("doc1", status=ChangeStatus.ACCEPTED)
    assert len(accepted) == 1
    assert accepted[0].id == c1.id

    rejected = store.get_changes("doc1", status=ChangeStatus.REJECTED)
    assert len(rejected) == 1
    assert rejected[0].id == c2.id


def test_delete_changes():
    store = _make_store()
    store.record_change("doc1", "a", ChangeType.INSERT, 0, 0, new_text="x")
    store.record_change("doc1", "b", ChangeType.DELETE, 1, 2, old_text="y")
    count = store.delete_changes("doc1")
    assert count == 2
    assert len(store.get_changes("doc1")) == 0


def test_get_change_by_id():
    store = _make_store()
    change = store.record_change("doc1", "a", ChangeType.INSERT, 0, 0, new_text="x")
    fetched = store.get_change(change.id)
    assert fetched is not None
    assert fetched.id == change.id
    assert store.get_change("nonexistent") is None


def test_apply_accepted_changes_insert():
    store = _make_store()
    content = "Hello World"
    c = store.record_change("doc1", "a", ChangeType.INSERT, 5, 5, new_text=",")
    store.accept_change(c.id)
    changes = store.get_changes("doc1")
    result = apply_accepted_changes(content, changes)
    assert result == "Hello, World"


def test_apply_accepted_changes_delete():
    store = _make_store()
    content = "Hello, World"
    c = store.record_change("doc1", "a", ChangeType.DELETE, 5, 6, old_text=",")
    store.accept_change(c.id)
    changes = store.get_changes("doc1")
    result = apply_accepted_changes(content, changes)
    assert result == "Hello World"


def test_apply_multiple_accepted_changes():
    store = _make_store()
    content = "The quick brown fox"
    # INSERT " lazy" at position 3
    c1 = store.record_change("doc1", "a", ChangeType.INSERT, 3, 3, new_text=" lazy")
    # DELETE "quick " at positions 4-10 (6 chars: q,u,i,c,k,space)
    c2 = store.record_change("doc1", "b", ChangeType.DELETE, 4, 10, old_text="quick ")
    store.accept_change(c1.id)
    store.accept_change(c2.id)
    changes = store.get_changes("doc1")
    result = apply_accepted_changes(content, changes)
    assert result == "The lazy brown fox"


def test_revert_rejected_insert():
    content = "Hello world"
    from jarword_core.track_changes import ChangeRecord

    change = ChangeRecord(
        id="x",
        document_id="doc1",
        author="a",
        timestamp="2024-01-01T00:00:00Z",
        change_type=ChangeType.INSERT,
        char_start=5,
        char_end=11,
        old_text="",
        new_text=" world",
        status=ChangeStatus.REJECTED,
    )
    result = revert_rejected_changes(content, [change])
    assert result == "Hello"


def test_to_dict():
    store = _make_store()
    change = store.record_change(
        document_id="doc1",
        author="alice",
        change_type=ChangeType.INSERT,
        char_start=0,
        char_end=0,
        new_text="hello",
        note="test note",
    )
    d = change.to_dict()
    assert d["id"] == change.id
    assert d["document_id"] == "doc1"
    assert d["author"] == "alice"
    assert d["change_type"] == "insert"
    assert d["status"] == "pending"
    assert d["note"] == "test note"
    assert d["new_text"] == "hello"


def test_changes_ordered_by_position():
    store = _make_store()
    store.record_change("doc1", "a", ChangeType.INSERT, 20, 20, new_text="c")
    store.record_change("doc1", "b", ChangeType.INSERT, 5, 5, new_text="a")
    store.record_change("doc1", "c", ChangeType.INSERT, 10, 10, new_text="b")
    changes = store.get_changes("doc1")
    assert changes[0].char_start == 5
    assert changes[1].char_start == 10
    assert changes[2].char_start == 20
