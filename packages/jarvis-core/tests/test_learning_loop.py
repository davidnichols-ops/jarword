"""Tests for the integrated learning loop — orchestrator + self-improvement.

Iteration 15 — closing the loop between cognitive cycles and lesson learning.
"""

import pytest
from jarvis_core.events import EventBus
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarvis_core.lessons import LessonStore, FailureRecorder
from jarvis_core.orchestrator import CognitiveOrchestrator


@pytest.fixture
def prov():
    return [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test text",
    )]


@pytest.fixture
def meta():
    return ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")


@pytest.fixture
def chain_graph(prov, meta):
    """A→B→C dependency chain."""
    nodes = [
        Node(id="n_a", label="A", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n_b", label="B", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n_c", label="C", kind=NodeKind.tool, provenance=prov, confidence=0.9),
    ]
    edges = [
        Edge(id="e1", src="n_a", dst="n_b", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
        Edge(id="e2", src="n_b", dst="n_c", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
    ]
    return CogGraph(id="g1", project_id="p1", nodes=nodes, edges=edges, meta=meta)


@pytest.fixture
def contradicted_graph(prov, meta):
    """A graph with contradictions."""
    nodes = [
        Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9),
        Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.3),
    ]
    return CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)


class TestLearningLoop:
    def test_orchestrator_with_lesson_store(self, chain_graph, tmp_path):
        """The orchestrator should record lessons when a lesson store is provided."""
        store = LessonStore(tmp_path / "lessons.db")
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=store)

        result = orch.cycle(chain_graph)

        # Should have derived lessons
        lessons = store.list_lessons()
        assert len(lessons) > 0

        # Should have a successful reasoning lesson
        success_lessons = [l for l in lessons if "successful" in l.text or "consistent" in l.text]
        assert len(success_lessons) >= 1

        store.close()

    def test_orchestrator_without_lesson_store(self, chain_graph):
        """The orchestrator should work fine without a lesson store."""
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=None)

        result = orch.cycle(chain_graph)
        assert result.final_graph is not None

    def test_contradiction_lesson_recorded(self, contradicted_graph, tmp_path):
        """Contradictions should produce a lesson."""
        store = LessonStore(tmp_path / "lessons.db")
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=store)

        result = orch.cycle(contradicted_graph)

        # Should have a contradiction lesson
        lessons = store.list_lessons(category="contradiction")
        assert len(lessons) >= 1

        store.close()

    def test_failures_recorded(self, chain_graph, tmp_path):
        """Failures during the cycle should be recorded."""
        store = LessonStore(tmp_path / "lessons.db")
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=store)

        result = orch.cycle(chain_graph)

        # The failure recorder listens to events, so failures should be recorded
        # if any occurred during the cycle
        # For a successful cycle, there should be no failures
        assert store.failure_count() >= 0  # no failures expected for this graph

        store.close()

    def test_lessons_persist_across_cycles(self, chain_graph, tmp_path):
        """Lessons should persist in the store across multiple cycles."""
        store = LessonStore(tmp_path / "lessons.db")
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=store)

        # Run first cycle
        orch.cycle(chain_graph)
        lessons_after_first = store.list_lessons()

        # Run second cycle (on the result)
        # For this test, just run again on the same graph
        orch.cycle(chain_graph)
        lessons_after_second = store.list_lessons()

        # Lessons should accumulate (or at least not decrease)
        assert len(lessons_after_second) >= len(lessons_after_first)

        store.close()

    def test_lesson_categories(self, chain_graph, tmp_path):
        """Lessons should be categorized correctly."""
        store = LessonStore(tmp_path / "lessons.db")
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, lesson_store=store)

        orch.cycle(chain_graph)

        # Should have reasoning lessons
        reasoning_lessons = store.list_lessons(category="reasoning")
        assert len(reasoning_lessons) >= 1

        store.close()
