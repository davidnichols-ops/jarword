"""Tests for the lesson application loop — using lessons to guide reasoning.

Iteration 16 — the system doesn't just learn, it applies that learning.
"""

import pytest
from wordis_core.lessons import Lesson, LessonStore
from wordis_core.lesson_application import AdvisoryResult, LessonAdvisor, Recommendation


@pytest.fixture
def store(tmp_path):
    s = LessonStore(tmp_path / "lessons.db")
    yield s
    s.close()


@pytest.fixture
def store_with_lessons(store):
    """A lesson store with various lessons."""
    store.save_lesson(Lesson(
        slug="always_include_provenance",
        text="Inferred edges must always include provenance with document_id='inference'",
        category="reasoning",
        confidence=0.95,
        keywords="inference, provenance, edge",
    ))
    store.save_lesson(Lesson(
        slug="check_contradictions",
        text="Always check for contradictions after adding new claims",
        category="contradiction",
        confidence=0.8,
        keywords="contradiction, claim, check",
    ))
    store.save_lesson(Lesson(
        slug="successful_pattern",
        text="Transitive inference is consistent and reliable for dependency chains",
        category="reasoning",
        confidence=0.9,
        keywords="transitive, inference, consistent",
    ))
    store.save_lesson(Lesson(
        slug="avoid_empty_patches",
        text="Always verify patches have content before applying",
        category="reasoning",
        confidence=0.7,
        keywords="patch, verify",
    ))
    return store


class TestLessonAdvisor:
    def test_advise_with_no_lessons(self, store):
        advisor = LessonAdvisor(store)
        result = advisor.advise(context="reasoning")
        assert result.lessons_consulted == 0
        assert len(result.recommendations) == 0

    def test_advise_with_lessons(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning")
        assert result.lessons_consulted > 0
        assert len(result.recommendations) > 0

    def test_advise_with_keywords(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(
            context="reasoning",
            keywords=["inference", "provenance"],
        )
        # Should prioritize lessons with matching keywords
        assert result.lessons_consulted > 0
        # The provenance lesson should be in the recommendations
        slugs = [r.lesson_slug for r in result.recommendations]
        assert "always_include_provenance" in slugs

    def test_recommendation_types(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning")

        actions = [r.action for r in result.recommendations]
        # Should have various action types
        assert "verify_extra" in actions or "increase_confidence" in actions

    def test_record_outcome(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        advisor.record_outcome("always_include_provenance", success=True)
        advisor.record_outcome("always_include_provenance", success=True)

        # Check effectiveness was updated
        lessons = store_with_lessons.list_lessons()
        prov_lesson = [l for l in lessons if l.slug == "always_include_provenance"][0]
        assert prov_lesson.times_applied == 2
        assert prov_lesson.success_rate == 1.0

    def test_max_recommendations(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning", max_recommendations=2)
        assert len(result.recommendations) <= 2

    def test_priority_sorting(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning")

        # Recommendations should be sorted by priority (descending)
        priorities = [r.priority for r in result.recommendations]
        assert priorities == sorted(priorities, reverse=True)

    def test_advisory_to_dict(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning")
        d = result.to_dict()

        assert "recommendations" in d
        assert "context" in d
        assert "lessons_consulted" in d

    def test_most_relevant_lessons(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        # Record some outcomes
        advisor.record_outcome("always_include_provenance", True)
        advisor.record_outcome("always_include_provenance", True)
        advisor.record_outcome("successful_pattern", False)

        relevant = advisor.most_relevant_lessons("reasoning")
        assert len(relevant) > 0
        # The provenance lesson (2 successes) should rank higher than successful_pattern (1 failure)
        slugs = [l.slug for l in relevant]
        assert "always_include_provenance" in slugs

    def test_contradiction_lesson_recommendation(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="contradiction")

        # Should find the contradiction lesson
        slugs = [r.lesson_slug for r in result.recommendations]
        assert "check_contradictions" in slugs

    def test_confidence_delta(self, store_with_lessons):
        advisor = LessonAdvisor(store_with_lessons)
        result = advisor.advise(context="reasoning")

        # Some recommendations should have confidence deltas
        deltas = [r.confidence_delta for r in result.recommendations]
        assert any(d != 0 for d in deltas)

    def test_empty_store_advise(self, store):
        """Advising with an empty store should return empty recommendations."""
        advisor = LessonAdvisor(store)
        result = advisor.advise()
        assert len(result.recommendations) == 0
