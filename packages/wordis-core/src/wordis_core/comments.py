"""Inline Comments — threaded comments on text selections (Word/Docs style).

Comments are anchored to character ranges in a document. Each comment belongs
to a thread; replies extend the thread. Comments can be resolved (marked as
done) or deleted.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class Comment:
    """A single comment in a comment thread."""

    id: str
    document_id: str
    thread_id: str
    author: str
    timestamp: str
    char_start: int
    char_end: int
    text: str
    resolved: bool = False
    parent_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "thread_id": self.thread_id,
            "author": self.author,
            "timestamp": self.timestamp,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "text": self.text,
            "resolved": self.resolved,
            "parent_id": self.parent_id,
        }

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Comment:
        return cls(
            id=row["id"],
            document_id=row["document_id"],
            thread_id=row["thread_id"],
            author=row["author"],
            timestamp=row["timestamp"],
            char_start=row["char_start"],
            char_end=row["char_end"],
            text=row["text"],
            resolved=bool(row["resolved"]),
            parent_id=row["parent_id"],
        )


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _new_id() -> str:
    import uuid

    return uuid.uuid4().hex[:16]


class CommentStore:
    """SQLite-backed store for inline comments."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._init_table()

    def _init_table(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                thread_id TEXT NOT NULL,
                author TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                char_start INTEGER NOT NULL,
                char_end INTEGER NOT NULL,
                text TEXT NOT NULL,
                resolved INTEGER NOT NULL DEFAULT 0,
                parent_id TEXT
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_comments_doc ON comments(document_id)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_comments_thread ON comments(thread_id)"
        )
        self.conn.commit()

    def add_comment(
        self,
        document_id: str,
        author: str,
        char_start: int,
        char_end: int,
        text: str,
        parent_id: str | None = None,
        thread_id: str | None = None,
    ) -> Comment:
        """Add a new comment. Creates a new thread if no thread_id given."""
        tid = thread_id or _new_id()
        comment = Comment(
            id=_new_id(),
            document_id=document_id,
            thread_id=tid,
            author=author,
            timestamp=_utcnow(),
            char_start=char_start,
            char_end=char_end,
            text=text,
            resolved=False,
            parent_id=parent_id,
        )
        self.conn.execute(
            """
            INSERT INTO comments
                (id, document_id, thread_id, author, timestamp,
                 char_start, char_end, text, resolved, parent_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                comment.id,
                comment.document_id,
                comment.thread_id,
                comment.author,
                comment.timestamp,
                comment.char_start,
                comment.char_end,
                comment.text,
                0,
                comment.parent_id,
            ),
        )
        self.conn.commit()
        return comment

    def reply_to_thread(
        self,
        thread_id: str,
        author: str,
        text: str,
    ) -> Comment | None:
        """Reply to an existing thread. Inherits document_id and range from parent."""
        parent = self.get_thread(thread_id)
        if not parent:
            return None
        first = parent[0]
        return self.add_comment(
            document_id=first.document_id,
            author=author,
            char_start=first.char_start,
            char_end=first.char_end,
            text=text,
            parent_id=first.id,
            thread_id=thread_id,
        )

    def get_comments(self, document_id: str) -> list[Comment]:
        """Get all comments for a document, ordered by position."""
        rows = self.conn.execute(
            "SELECT * FROM comments WHERE document_id = ? ORDER BY char_start, timestamp",
            (document_id,),
        ).fetchall()
        return [Comment.from_row(r) for r in rows]

    def get_thread(self, thread_id: str) -> list[Comment]:
        """Get all comments in a thread, ordered by time."""
        rows = self.conn.execute(
            "SELECT * FROM comments WHERE thread_id = ? ORDER BY timestamp",
            (thread_id,),
        ).fetchall()
        return [Comment.from_row(r) for r in rows]

    def resolve_thread(self, thread_id: str) -> int:
        """Mark all comments in a thread as resolved."""
        cursor = self.conn.execute(
            "UPDATE comments SET resolved = 1 WHERE thread_id = ?",
            (thread_id,),
        )
        self.conn.commit()
        return cursor.rowcount

    def unresolve_thread(self, thread_id: str) -> int:
        """Mark all comments in a thread as unresolved."""
        cursor = self.conn.execute(
            "UPDATE comments SET resolved = 0 WHERE thread_id = ?",
            (thread_id,),
        )
        self.conn.commit()
        return cursor.rowcount

    def delete_comment(self, comment_id: str) -> bool:
        """Delete a single comment."""
        cursor = self.conn.execute(
            "DELETE FROM comments WHERE id = ?", (comment_id,)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def delete_thread(self, thread_id: str) -> int:
        """Delete an entire thread."""
        cursor = self.conn.execute(
            "DELETE FROM comments WHERE thread_id = ?", (thread_id,)
        )
        self.conn.commit()
        return cursor.rowcount

    def get_threads(self, document_id: str) -> list[dict[str, Any]]:
        """Get threads grouped with their comments for a document."""
        comments = self.get_comments(document_id)
        threads: dict[str, list[Comment]] = {}
        for c in comments:
            threads.setdefault(c.thread_id, []).append(c)
        return [
            {
                "thread_id": tid,
                "comments": [c.to_dict() for c in sorted(comments, key=lambda x: x.timestamp)],
                "char_start": comments[0].char_start,
                "char_end": comments[0].char_end,
                "resolved": all(c.resolved for c in comments),
                "author": comments[0].author,
            }
            for tid, comments in sorted(threads.items(), key=lambda x: x[1][0].char_start)
        ]
