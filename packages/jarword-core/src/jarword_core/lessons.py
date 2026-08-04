"""Self-improvement loop — learning from failure and success.

The system needs to answer: "What did we learn from this?"

This module provides:
- Lesson: a recorded insight from a failure or success
- LessonStore: SQLite-backed persistence for lessons
- FailureRecorder: captures failures from reasoning/verification/revision
- ImprovementTracker: tracks whether lessons led to actual improvements

The self-improvement loop:
    Task → Attempt → Result → Failure/success → Analysis → Memory update → Future improvement

Lessons are NOT just logs — they are structured knowledge that can be queried
and applied to future reasoning cycles.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jarword_core.events import Event, EventBus, EventKind, get_bus


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class Lesson:
    """A recorded insight from a failure or success."""
    slug: str  # short snake_case identifier
    text: str  # the lesson — what to do or not do
    category: str = "general"  # extraction, reasoning, verification, belief, system
    confidence: float = 0.9  # how strongly to hold this (0-1)
    source: str = "observed"  # incident, observed, inferred, manual
    keywords: str = ""  # comma-separated trigger words
    created_at: str = field(default_factory=_utcnow)
    times_applied: int = 0  # how many times this lesson was used
    success_rate: float = 0.0  # when applied, how often did it help?
    id: int | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "slug": self.slug,
            "text": self.text,
            "category": self.category,
            "confidence": self.confidence,
            "source": self.source,
            "keywords": self.keywords,
            "created_at": self.created_at,
            "times_applied": self.times_applied,
            "success_rate": self.success_rate,
        }


@dataclass
class FailureRecord:
    """A recorded failure for analysis."""
    operation: str  # what was attempted (reasoning, verification, extraction)
    input_summary: str  # what was the input
    failure_type: str  # patch_rejected, contradiction, verification_failed, etc.
    details: str  # what went wrong
    timestamp: str = field(default_factory=_utcnow)
    lesson_slug: str | None = None  # lesson derived from this failure
    id: int | None = None


_LESSON_SCHEMA = """
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    text TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    confidence REAL NOT NULL DEFAULT 0.9,
    source TEXT NOT NULL DEFAULT 'observed',
    keywords TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    times_applied INTEGER NOT NULL DEFAULT 0,
    success_rate REAL NOT NULL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS failures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operation TEXT NOT NULL,
    input_summary TEXT NOT NULL,
    failure_type TEXT NOT NULL,
    details TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    lesson_slug TEXT
);

CREATE INDEX IF NOT EXISTS idx_lessons_slug ON lessons(slug);
CREATE INDEX IF NOT EXISTS idx_lessons_category ON lessons(category);
CREATE INDEX IF NOT EXISTS idx_failures_type ON failures(failure_type);
"""


class LessonStore:
    """SQLite-backed store for lessons and failures."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._connect()

    def _connect(self) -> None:
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_LESSON_SCHEMA)
        self._conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._connect()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> LessonStore:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    # ── Lessons ──────────────────────────────────────────────────────

    def save_lesson(self, lesson: Lesson) -> int:
        c = self.conn
        cursor = c.execute(
            "INSERT OR REPLACE INTO lessons (slug, text, category, confidence, source, keywords, created_at, times_applied, success_rate) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                lesson.slug, lesson.text, lesson.category,
                lesson.confidence, lesson.source, lesson.keywords,
                lesson.created_at, lesson.times_applied, lesson.success_rate,
            ),
        )
        c.commit()
        return cursor.lastrowid or 0

    def get_lesson(self, slug: str) -> Lesson | None:
        row = self.conn.execute("SELECT * FROM lessons WHERE slug = ?", (slug,)).fetchone()
        if not row:
            return None
        return self._row_to_lesson(row)

    def list_lessons(self, category: str | None = None) -> list[Lesson]:
        if category:
            rows = self.conn.execute(
                "SELECT * FROM lessons WHERE category = ? ORDER BY confidence DESC",
                (category,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM lessons ORDER BY confidence DESC"
            ).fetchall()
        return [self._row_to_lesson(r) for r in rows]

    def record_application(self, slug: str, success: bool) -> None:
        """Record that a lesson was applied and whether it helped."""
        lesson = self.get_lesson(slug)
        if not lesson:
            return
        lesson.times_applied += 1
        # Update success rate (running average)
        if lesson.times_applied == 1:
            lesson.success_rate = 1.0 if success else 0.0
        else:
            prev_total = lesson.success_rate * (lesson.times_applied - 1)
            lesson.success_rate = (prev_total + (1.0 if success else 0.0)) / lesson.times_applied
        self.save_lesson(lesson)

    def _row_to_lesson(self, row: sqlite3.Row) -> Lesson:
        return Lesson(
            id=row["id"],
            slug=row["slug"],
            text=row["text"],
            category=row["category"],
            confidence=row["confidence"],
            source=row["source"],
            keywords=row["keywords"],
            created_at=row["created_at"],
            times_applied=row["times_applied"],
            success_rate=row["success_rate"],
        )

    # ── Failures ─────────────────────────────────────────────────────

    def save_failure(self, failure: FailureRecord) -> int:
        c = self.conn
        cursor = c.execute(
            "INSERT INTO failures (operation, input_summary, failure_type, details, timestamp, lesson_slug) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                failure.operation, failure.input_summary,
                failure.failure_type, failure.details,
                failure.timestamp, failure.lesson_slug,
            ),
        )
        c.commit()
        return cursor.lastrowid or 0

    def list_failures(self, failure_type: str | None = None, limit: int = 100) -> list[dict]:
        if failure_type:
            rows = self.conn.execute(
                "SELECT * FROM failures WHERE failure_type = ? ORDER BY id DESC LIMIT ?",
                (failure_type, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM failures ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def failure_count(self, failure_type: str | None = None) -> int:
        if failure_type:
            row = self.conn.execute(
                "SELECT COUNT(*) FROM failures WHERE failure_type = ?",
                (failure_type,),
            ).fetchone()
        else:
            row = self.conn.execute("SELECT COUNT(*) FROM failures").fetchone()
        return row[0] if row else 0


class FailureRecorder:
    """Captures failures from the system and derives lessons.

    Listens to events on the bus and records failures.
    Can also be called directly.
    """

    def __init__(self, store: LessonStore, bus: EventBus | None = None) -> None:
        self._store = store
        self._bus = bus or get_bus()
        self._setup_listeners()

    def _setup_listeners(self) -> None:
        self._bus.subscribe(EventKind.patch_rejected, self._on_patch_rejected)
        self._bus.subscribe(EventKind.contradiction_detected, self._on_contradiction)
        self._bus.subscribe(EventKind.failure_observed, self._on_failure_observed)

    def record_failure(
        self,
        operation: str,
        input_summary: str,
        failure_type: str,
        details: str,
        lesson_slug: str | None = None,
    ) -> FailureRecord:
        """Record a failure and optionally derive a lesson."""
        failure = FailureRecord(
            operation=operation,
            input_summary=input_summary,
            failure_type=failure_type,
            details=details,
            lesson_slug=lesson_slug,
        )
        row_id = self._store.save_failure(failure)
        failure.id = row_id
        return failure

    def derive_lesson(
        self,
        slug: str,
        text: str,
        category: str = "general",
        source: str = "incident",
        keywords: str = "",
    ) -> Lesson:
        """Derive a lesson from observed failures."""
        lesson = Lesson(
            slug=slug,
            text=text,
            category=category,
            source=source,
            keywords=keywords,
        )
        self._store.save_lesson(lesson)
        return lesson

    def _on_patch_rejected(self, event: Event) -> None:
        """Record patch rejection failures."""
        reasons = event.payload.get("reasons", [])
        self.record_failure(
            operation="patch_apply",
            input_summary=f"patch {event.payload.get('patch_id', 'unknown')}",
            failure_type="patch_rejected",
            details="; ".join(reasons),
        )

    def _on_contradiction(self, event: Event) -> None:
        """Record contradictions as failures (they indicate knowledge conflict)."""
        self.record_failure(
            operation="knowledge_consistency",
            input_summary=f"nodes {event.payload.get('node_a')} vs {event.payload.get('node_b')}",
            failure_type="contradiction",
            details=event.payload.get("reason", "contradiction detected"),
        )

    def _on_failure_observed(self, event: Event) -> None:
        """Record explicit failure events."""
        self.record_failure(
            operation=event.payload.get("operation", "unknown"),
            input_summary=event.payload.get("input", ""),
            failure_type=event.payload.get("type", "generic"),
            details=event.payload.get("details", ""),
        )


class ImprovementTracker:
    """Tracks whether lessons lead to actual improvements.

    When a lesson is applied to a reasoning cycle, record whether the
    outcome was better. This gives us empirical data on lesson quality.
    """

    def __init__(self, store: LessonStore) -> None:
        self._store = store

    def record_application(self, slug: str, success: bool) -> None:
        """Record that a lesson was applied and whether it helped."""
        self._store.record_application(slug, success)

    def lesson_effectiveness(self, slug: str) -> float | None:
        """Get the effectiveness score of a lesson (0-1)."""
        lesson = self._store.get_lesson(slug)
        if not lesson or lesson.times_applied == 0:
            return None
        return lesson.success_rate

    def most_effective_lessons(self, min_applications: int = 2) -> list[Lesson]:
        """Get lessons that have been applied enough times to be meaningful."""
        lessons = self._store.list_lessons()
        return [
            lesson for lesson in lessons
            if lesson.times_applied >= min_applications
        ]
