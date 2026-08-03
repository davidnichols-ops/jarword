"""Tests for the self-improvement loop — learning from failure.

Iteration 6 — the system learns from its mistakes.
"""

import pytest
from jarvis_core.events import Event, EventBus, EventKind
from jarvis_core.lessons import (
    FailureRecorder,
    FailureRecord,
    ImprovementTracker,
    Lesson,
    LessonStore,
)


@pytest.fixture
def store(tmp_path):
    s = LessonStore(tmp_path / "lessons.db")
    yield s
    s.close()


class TestLessonStore:
    def test_save_and_get_lesson(self, store):
        lesson = Lesson(
            slug="test_lesson",
            text="Always verify before claiming success",
            category="verification",
            confidence=0.95,
        )
        store.save_lesson(lesson)

        retrieved = store.get_lesson("test_lesson")
        assert retrieved is not None
        assert retrieved.text == "Always verify before claiming success"
        assert retrieved.confidence == 0.95
        assert retrieved.category == "verification"

    def test_get_nonexistent_lesson(self, store):
        assert store.get_lesson("nonexistent") is None

    def test_list_lessons(self, store):
        store.save_lesson(Lesson(slug="a", text="A", confidence=0.5))
        store.save_lesson(Lesson(slug="b", text="B", confidence=0.9))
        store.save_lesson(Lesson(slug="c", text="C", confidence=0.7))

        lessons = store.list_lessons()
        assert len(lessons) == 3
        # Should be sorted by confidence descending
        assert lessons[0].slug == "b"  # 0.9
        assert lessons[1].slug == "c"  # 0.7
        assert lessons[2].slug == "a"  # 0.5

    def test_list_lessons_by_category(self, store):
        store.save_lesson(Lesson(slug="a", text="A", category="extraction"))
        store.save_lesson(Lesson(slug="b", text="B", category="reasoning"))
        store.save_lesson(Lesson(slug="c", text="C", category="extraction"))

        extraction_lessons = store.list_lessons(category="extraction")
        assert len(extraction_lessons) == 2
        assert all(l.category == "extraction" for l in extraction_lessons)

    def test_record_application(self, store):
        store.save_lesson(Lesson(slug="test", text="test"))
        store.record_application("test", success=True)
        store.record_application("test", success=True)
        store.record_application("test", success=False)

        lesson = store.get_lesson("test")
        assert lesson.times_applied == 3
        assert lesson.success_rate == pytest.approx(2/3, abs=0.01)

    def test_update_existing_lesson(self, store):
        store.save_lesson(Lesson(slug="test", text="original", confidence=0.5))
        store.save_lesson(Lesson(slug="test", text="updated", confidence=0.9))

        lesson = store.get_lesson("test")
        assert lesson.text == "updated"
        assert lesson.confidence == 0.9


class TestFailureRecorder:
    def test_record_failure(self, store):
        recorder = FailureRecorder(store)
        failure = recorder.record_failure(
            operation="reasoning",
            input_summary="graph with 3 nodes",
            failure_type="patch_rejected",
            details="edge without provenance",
        )
        assert failure.id is not None
        assert store.failure_count() == 1
        assert store.failure_count("patch_rejected") == 1

    def test_derive_lesson(self, store):
        recorder = FailureRecorder(store)
        lesson = recorder.derive_lesson(
            slug="always_include_provenance",
            text="Inferred edges must always have provenance",
            category="reasoning",
        )
        assert lesson.slug == "always_include_provenance"
        assert store.get_lesson("always_include_provenance") is not None

    def test_listens_to_patch_rejected_events(self, store):
        bus = EventBus()
        recorder = FailureRecorder(store, bus=bus)

        bus.publish(Event(
            kind=EventKind.patch_rejected,
            payload={"patch_id": "p1", "reasons": ["no provenance"]},
        ))

        assert store.failure_count() == 1
        failures = store.list_failures()
        assert failures[0]["failure_type"] == "patch_rejected"
        assert "no provenance" in failures[0]["details"]

    def test_listens_to_contradiction_events(self, store):
        bus = EventBus()
        recorder = FailureRecorder(store, bus=bus)

        bus.publish(Event(
            kind=EventKind.contradiction_detected,
            payload={"node_a": "n1", "node_b": "n2", "reason": "conflicting claims"},
        ))

        assert store.failure_count("contradiction") == 1

    def test_listens_to_failure_observed_events(self, store):
        bus = EventBus()
        recorder = FailureRecorder(store, bus=bus)

        bus.publish(Event(
            kind=EventKind.failure_observed,
            payload={"operation": "extraction", "type": "parse_error", "details": "bad json"},
        ))

        assert store.failure_count("parse_error") == 1


class TestImprovementTracker:
    def test_record_application_and_effectiveness(self, store):
        tracker = ImprovementTracker(store)
        store.save_lesson(Lesson(slug="test", text="test"))

        tracker.record_application("test", success=True)
        tracker.record_application("test", success=False)

        effectiveness = tracker.lesson_effectiveness("test")
        assert effectiveness == 0.5

    def test_effectiveness_no_applications(self, store):
        tracker = ImprovementTracker(store)
        store.save_lesson(Lesson(slug="test", text="test"))

        assert tracker.lesson_effectiveness("test") is None

    def test_most_effective_lessons(self, store):
        tracker = ImprovementTracker(store)

        store.save_lesson(Lesson(slug="a", text="A"))
        store.save_lesson(Lesson(slug="b", text="B"))

        # Apply 'a' 3 times (2 success, 1 failure)
        tracker.record_application("a", True)
        tracker.record_application("a", True)
        tracker.record_application("a", False)

        # Apply 'b' 1 time (1 success)
        tracker.record_application("b", True)

        effective = tracker.most_effective_lessons(min_applications=2)
        assert len(effective) == 1
        assert effective[0].slug == "a"  # only 'a' has >= 2 applications


class TestSelfImprovementLoop:
    def test_full_loop(self, store):
        """Test the full loop: failure → lesson → application → improvement."""
        bus = EventBus()
        recorder = FailureRecorder(store, bus=bus)
        tracker = ImprovementTracker(store)

        # 1. A failure occurs
        bus.publish(Event(
            kind=EventKind.patch_rejected,
            payload={"patch_id": "p1", "reasons": ["edge has no provenance"]},
        ))

        # 2. Derive a lesson
        recorder.derive_lesson(
            slug="inferred_edges_need_provenance",
            text="All inferred edges must include provenance with document_id='inference'",
            category="reasoning",
            keywords="inference, provenance, edge",
        )

        # 3. Apply the lesson (simulate successful application)
        tracker.record_application("inferred_edges_need_provenance", success=True)

        # 4. Check improvement
        lesson = store.get_lesson("inferred_edges_need_provenance")
        assert lesson.times_applied == 1
        assert lesson.success_rate == 1.0

        # 5. Verify the failure was recorded
        assert store.failure_count() == 1
