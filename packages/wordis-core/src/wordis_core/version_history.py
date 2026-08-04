"""Version History — document snapshots with restore (Google Docs style).

Captures document content snapshots at save points. Each snapshot records
the content, graph ID, timestamp, and author. Snapshots can be restored,
replacing the current document content.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class DocumentSnapshot:
    """A snapshot of a document at a point in time."""

    id: str
    document_id: str
    version: int
    content: str
    title: str
    graph_id: str | None
    timestamp: str
    author: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "version": self.version,
            "content": self.content,
            "title": self.title,
            "graph_id": self.graph_id,
            "timestamp": self.timestamp,
            "author": self.author,
        }

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> DocumentSnapshot:
        return cls(
            id=row["id"],
            document_id=row["document_id"],
            version=row["version"],
            content=row["content"],
            title=row["title"],
            graph_id=row["graph_id"],
            timestamp=row["timestamp"],
            author=row["author"],
        )


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _new_id() -> str:
    import uuid

    return uuid.uuid4().hex[:16]


class VersionHistoryStore:
    """SQLite-backed store for document version snapshots."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._init_table()

    def _init_table(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS document_snapshots (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                content TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                graph_id TEXT,
                timestamp TEXT NOT NULL,
                author TEXT NOT NULL DEFAULT 'system'
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_doc ON document_snapshots(document_id, version)"
        )
        self.conn.commit()

    def create_snapshot(
        self,
        document_id: str,
        content: str,
        title: str = "",
        graph_id: str | None = None,
        author: str = "system",
    ) -> DocumentSnapshot:
        """Create a new snapshot. Auto-increments version number."""
        row = self.conn.execute(
            "SELECT MAX(version) as max_v FROM document_snapshots WHERE document_id = ?",
            (document_id,),
        ).fetchone()
        next_version = (row["max_v"] or 0) + 1

        snapshot = DocumentSnapshot(
            id=_new_id(),
            document_id=document_id,
            version=next_version,
            content=content,
            title=title,
            graph_id=graph_id,
            timestamp=_utcnow(),
            author=author,
        )
        self.conn.execute(
            """
            INSERT INTO document_snapshots
                (id, document_id, version, content, title, graph_id, timestamp, author)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot.id,
                snapshot.document_id,
                snapshot.version,
                snapshot.content,
                snapshot.title,
                snapshot.graph_id,
                snapshot.timestamp,
                snapshot.author,
            ),
        )
        self.conn.commit()
        return snapshot

    def get_versions(self, document_id: str) -> list[DocumentSnapshot]:
        """Get all snapshots for a document, ordered by version descending."""
        rows = self.conn.execute(
            "SELECT * FROM document_snapshots WHERE document_id = ? ORDER BY version DESC",
            (document_id,),
        ).fetchall()
        return [DocumentSnapshot.from_row(r) for r in rows]

    def get_snapshot(self, snapshot_id: str) -> DocumentSnapshot | None:
        """Get a single snapshot by ID."""
        row = self.conn.execute(
            "SELECT * FROM document_snapshots WHERE id = ?", (snapshot_id,)
        ).fetchone()
        return DocumentSnapshot.from_row(row) if row else None

    def get_by_version(self, document_id: str, version: int) -> DocumentSnapshot | None:
        """Get a snapshot by document ID and version number."""
        row = self.conn.execute(
            "SELECT * FROM document_snapshots WHERE document_id = ? AND version = ?",
            (document_id, version),
        ).fetchone()
        return DocumentSnapshot.from_row(row) if row else None

    def get_latest(self, document_id: str) -> DocumentSnapshot | None:
        """Get the latest snapshot for a document."""
        rows = self.conn.execute(
            "SELECT * FROM document_snapshots WHERE document_id = ? ORDER BY version DESC LIMIT 1",
            (document_id,),
        ).fetchall()
        return DocumentSnapshot.from_row(rows[0]) if rows else None

    def delete_snapshot(self, snapshot_id: str) -> bool:
        """Delete a single snapshot."""
        cursor = self.conn.execute(
            "DELETE FROM document_snapshots WHERE id = ?", (snapshot_id,)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def delete_all_snapshots(self, document_id: str) -> int:
        """Delete all snapshots for a document."""
        cursor = self.conn.execute(
            "DELETE FROM document_snapshots WHERE document_id = ?", (document_id,)
        )
        self.conn.commit()
        return cursor.rowcount

    def count_snapshots(self, document_id: str) -> int:
        """Count snapshots for a document."""
        row = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM document_snapshots WHERE document_id = ?",
            (document_id,),
        ).fetchone()
        return row["cnt"]
