"""Lesson application loop — uses recorded lessons to guide future reasoning.

The system records lessons (iteration 6, 15) but never consults them.
This module closes the application loop:

    Before reasoning → query relevant lessons → adjust strategy
    After reasoning → record outcome → update lesson effectiveness

A LessonAdvisor:
1. Queries the lesson store for lessons matching the current context
2. Returns recommendations (adjust confidence, skip certain patterns, etc.)
3. Tracks whether the recommendations helped

This is the "wisdom" layer — the system doesn't just learn from failures,
it actively applies that learning to future cycles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarword_core.lessons import ImprovementTracker, Lesson, LessonStore


@dataclass
class Recommendation:
    """A recommendation derived from lessons."""
    lesson_slug: str
    action: str  # "adjust_confidence" | "skip_pattern" | "verify_extra" | "increase_confidence"
    description: str
    confidence_delta: float = 0.0  # how much to adjust confidence
    pattern: str | None = None  # pattern to skip or look for
    priority: float = 0.0  # higher = more important


@dataclass
class AdvisoryResult:
    """The result of querying the lesson advisor."""
    recommendations: list[Recommendation] = field(default_factory=list)
    context: str = ""
    lessons_consulted: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "recommendations": [
                {"lesson_slug": rec.lesson_slug, "action": rec.action,
                 "description": rec.description, "confidence_delta": rec.confidence_delta,
                 "priority": rec.priority}
                for rec in self.recommendations
            ],
            "context": self.context,
            "lessons_consulted": self.lessons_consulted,
        }


class LessonAdvisor:
    """Advises the reasoning engine based on recorded lessons.

    Usage:
        advisor = LessonAdvisor(lesson_store)
        advisory = advisor.advise(context="reasoning", keywords=["inference", "provenance"])
        # advisory.recommendations contains actionable advice
    """

    def __init__(self, store: LessonStore) -> None:
        self._store = store
        self._tracker = ImprovementTracker(store)

    def advise(
        self,
        context: str = "general",
        keywords: list[str] | None = None,
        max_recommendations: int = 5,
    ) -> AdvisoryResult:
        """Query lessons and produce recommendations for the current context.

        Args:
            context: The current operation context ("reasoning", "extraction", etc.)
            keywords: Keywords to match against lesson keywords
            max_recommendations: Maximum number of recommendations to return

        Returns:
            AdvisoryResult with recommendations sorted by priority.
        """
        result = AdvisoryResult(context=context)

        # Get lessons for this context
        lessons = self._store.list_lessons(category=context)
        if not lessons:
            # Try general lessons
            lessons = self._store.list_lessons()

        # Filter by keywords if provided
        if keywords:
            keyword_set = {k.lower() for k in keywords}
            scored: list[tuple[float, Lesson]] = []
            for lesson in lessons:
                lesson_keywords = set(k.strip().lower() for k in lesson.keywords.split(",") if k.strip())
                overlap = len(keyword_set & lesson_keywords)
                score = lesson.confidence + (overlap * 0.1)
                scored.append((score, lesson))
            scored.sort(key=lambda x: x[0], reverse=True)
            lessons = [lesson for _, lesson in scored[:max_recommendations * 2]]
        else:
            lessons = lessons[:max_recommendations * 2]

        result.lessons_consulted = len(lessons)

        # Generate recommendations from lessons
        for lesson in lessons:
            rec = self._lesson_to_recommendation(lesson)
            if rec:
                result.recommendations.append(rec)

        # Sort by priority and limit
        result.recommendations.sort(key=lambda r: r.priority, reverse=True)
        result.recommendations = result.recommendations[:max_recommendations]

        return result

    def _lesson_to_recommendation(self, lesson: Lesson) -> Recommendation | None:
        """Convert a lesson into an actionable recommendation."""
        # Determine action based on lesson content
        text_lower = lesson.text.lower()

        # High effectiveness lessons get higher priority
        effectiveness = self._tracker.lesson_effectiveness(lesson.slug)
        priority = lesson.confidence
        if effectiveness is not None:
            priority = (lesson.confidence + effectiveness) / 2

        if "rejected" in text_lower or "no provenance" in text_lower:
            return Recommendation(
                lesson_slug=lesson.slug,
                action="verify_extra",
                description=f"Verify before applying: {lesson.text}",
                confidence_delta=-0.1,
                priority=priority,
            )
        elif "contradiction" in text_lower or "conflict" in text_lower:
            return Recommendation(
                lesson_slug=lesson.slug,
                action="verify_extra",
                description=f"Check for contradictions: {lesson.text}",
                confidence_delta=-0.05,
                priority=priority,
            )
        elif "consistent" in text_lower or "successful" in text_lower:
            return Recommendation(
                lesson_slug=lesson.slug,
                action="increase_confidence",
                description=f"Past success: {lesson.text}",
                confidence_delta=0.05,
                priority=priority,
            )
        elif "always" in text_lower or "must" in text_lower:
            return Recommendation(
                lesson_slug=lesson.slug,
                action="skip_pattern",
                description=f"Rule: {lesson.text}",
                priority=priority,
            )
        else:
            # Generic recommendation
            return Recommendation(
                lesson_slug=lesson.slug,
                action="adjust_confidence",
                description=lesson.text,
                confidence_delta=0.0,
                priority=priority,
            )

    def record_outcome(self, lesson_slug: str, success: bool) -> None:
        """Record whether a lesson's recommendation was helpful."""
        self._tracker.record_application(lesson_slug, success)

    def most_relevant_lessons(self, context: str, limit: int = 5) -> list[Lesson]:
        """Get the most relevant lessons for a context, sorted by effectiveness."""
        lessons = self._store.list_lessons(category=context)
        if not lessons:
            lessons = self._store.list_lessons()

        # Sort by effectiveness (if available) then confidence
        def effectiveness_score(lesson: Lesson) -> float:
            eff = self._tracker.lesson_effectiveness(lesson.slug)
            if eff is not None:
                return (eff + lesson.confidence) / 2
            return lesson.confidence

        lessons.sort(key=effectiveness_score, reverse=True)
        return lessons[:limit]
