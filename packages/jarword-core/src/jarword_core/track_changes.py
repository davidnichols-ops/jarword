"""Track Changes — suggesting mode with accept/reject (MS Word style).

Records text insertions and deletions with author, timestamp, and status.
Changes can be accepted (applied permanently) or rejected (reverted).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class ChangeType(StrEnum):
    INSERT = "insert"
    DELETE = "delete"


class ChangeStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class ChangeRecord:
    """A single tracked change."""

    id: str
    document_id: str
    author: str
    timestamp: str
    change_type: ChangeType
    char_start: int
    char_end: int
    old_text: str
    new_text: str
    status: ChangeStatus = ChangeStatus.PENDING
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "author": self.author,
            "timestamp": self.timestamp,
            "change_type": self.change_type.value,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "old_text": self.old_text,
            "new_text": self.new_text,
            "status": self.status.value,
            "note": self.note,
        }

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> ChangeRecord:
        return cls(
            id=row["id"],
            document_id=row["document_id"],
            author=row["author"],
            timestamp=row["timestamp"],
            change_type=ChangeType(row["change_type"]),
            char_start=row["char_start"],
            char_end=row["char_end"],
            old_text=row["old_text"],
            new_text=row["new_text"],
            status=ChangeStatus(row["status"]),
            note=row["note"] or "",
        )


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _new_id() -> str:
    import uuid

    return uuid.uuid4().hex[:16]


class TrackChangesStore:
    """SQLite-backed store for tracked changes."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._init_table()

    def _init_table(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS track_changes (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                author TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                change_type TEXT NOT NULL,
                char_start INTEGER NOT NULL,
                char_end INTEGER NOT NULL,
                old_text TEXT NOT NULL DEFAULT '',
                new_text TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                note TEXT NOT NULL DEFAULT ''
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_track_changes_doc ON track_changes(document_id)"
        )
        self.conn.commit()

    def record_change(
        self,
        document_id: str,
        author: str,
        change_type: ChangeType,
        char_start: int,
        char_end: int,
        old_text: str = "",
        new_text: str = "",
        note: str = "",
    ) -> ChangeRecord:
        """Record a new tracked change."""
        record = ChangeRecord(
            id=_new_id(),
            document_id=document_id,
            author=author,
            timestamp=_utcnow(),
            change_type=change_type,
            char_start=char_start,
            char_end=char_end,
            old_text=old_text,
            new_text=new_text,
            status=ChangeStatus.PENDING,
            note=note,
        )
        self.conn.execute(
            """
            INSERT INTO track_changes
                (id, document_id, author, timestamp, change_type,
                 char_start, char_end, old_text, new_text, status, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.id,
                record.document_id,
                record.author,
                record.timestamp,
                record.change_type.value,
                record.char_start,
                record.char_end,
                record.old_text,
                record.new_text,
                record.status.value,
                record.note,
            ),
        )
        self.conn.commit()
        return record

    def get_changes(
        self, document_id: str, status: ChangeStatus | None = None
    ) -> list[ChangeRecord]:
        """Get all changes for a document, optionally filtered by status."""
        if status:
            rows = self.conn.execute(
                "SELECT * FROM track_changes WHERE document_id = ? AND status = ? ORDER BY char_start",
                (document_id, status.value),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM track_changes WHERE document_id = ? ORDER BY char_start",
                (document_id,),
            ).fetchall()
        return [ChangeRecord.from_row(r) for r in rows]

    def accept_change(self, change_id: str) -> ChangeRecord | None:
        """Accept a tracked change."""
        self.conn.execute(
            "UPDATE track_changes SET status = 'accepted' WHERE id = ?",
            (change_id,),
        )
        self.conn.commit()
        row = self.conn.execute(
            "SELECT * FROM track_changes WHERE id = ?", (change_id,)
        ).fetchone()
        return ChangeRecord.from_row(row) if row else None

    def reject_change(self, change_id: str) -> ChangeRecord | None:
        """Reject a tracked change."""
        self.conn.execute(
            "UPDATE track_changes SET status = 'rejected' WHERE id = ?",
            (change_id,),
        )
        self.conn.commit()
        row = self.conn.execute(
            "SELECT * FROM track_changes WHERE id = ?", (change_id,)
        ).fetchone()
        return ChangeRecord.from_row(row) if row else None

    def accept_all(self, document_id: str) -> int:
        """Accept all pending changes for a document. Returns count."""
        cursor = self.conn.execute(
            "UPDATE track_changes SET status = 'accepted' WHERE document_id = ? AND status = 'pending'",
            (document_id,),
        )
        self.conn.commit()
        return cursor.rowcount

    def reject_all(self, document_id: str) -> int:
        """Reject all pending changes for a document. Returns count."""
        cursor = self.conn.execute(
            "UPDATE track_changes SET status = 'rejected' WHERE document_id = ? AND status = 'pending'",
            (document_id,),
        )
        self.conn.commit()
        return cursor.rowcount

    def delete_changes(self, document_id: str) -> int:
        """Delete all changes for a document (cleanup)."""
        cursor = self.conn.execute(
            "DELETE FROM track_changes WHERE document_id = ?", (document_id,)
        )
        self.conn.commit()
        return cursor.rowcount

    def get_change(self, change_id: str) -> ChangeRecord | None:
        """Get a single change by ID."""
        row = self.conn.execute(
            "SELECT * FROM track_changes WHERE id = ?", (change_id,)
        ).fetchone()
        return ChangeRecord.from_row(row) if row else None


def apply_accepted_changes(content: str, changes: list[ChangeRecord]) -> str:
    """Apply all accepted insertions/deletions to content.

    Changes are applied in reverse order (right to left) so positions
    don't shift during application.
    """
    accepted = [c for c in changes if c.status == ChangeStatus.ACCEPTED]
    accepted.sort(key=lambda c: c.char_start, reverse=True)
    result = content
    for change in accepted:
        if change.change_type == ChangeType.INSERT:
            result = result[: change.char_start] + change.new_text + result[change.char_end :]
        elif change.change_type == ChangeType.DELETE:
            result = result[: change.char_start] + result[change.char_end :]
    return result


def revert_rejected_changes(content: str, changes: list[ChangeRecord]) -> str:
    """Revert all rejected insertions/deletions in content."""
    rejected = [c for c in changes if c.status == ChangeStatus.REJECTED]
    rejected.sort(key=lambda c: c.char_start, reverse=True)
    result = content
    for change in rejected:
        if change.change_type == ChangeType.INSERT:
            result = result[: change.char_start] + result[change.char_end :]
        elif change.change_type == ChangeType.DELETE:
            result = result[: change.char_start] + change.old_text + result[change.char_start :]
    return result
