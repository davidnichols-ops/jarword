"""Tests for the belief revision system.

Iteration 5 — automatic superseding of contradicted beliefs.
"""

import pytest
from wordis_core.events import EventBus, EventKind
from wordis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from wordis_core.belief import BeliefRevisionEngine, BeliefRevisionResult
from wordis_core.deterministic_providers import DeterministicContradictionProvider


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
def contradicted_graph(prov, meta):
    """A graph with two same-label claims at different confidence."""
    nodes = [
        Node(id="n1", label="YOLO is best", kind=NodeKind.claim,
             content="YOLO is the best", provenance=prov, confidence=0.9,
             epistemic_state=EpistemicState.observed),
        Node(id="n2", label="YOLO is best", kind=NodeKind.claim,
             content="YOLO is not the best", provenance=prov, confidence=0.3,
             epistemic_state=EpistemicState.observed),
    ]
    return CogGraph(id="g1", project_id="p1", nodes=nodes, edges=[], meta=meta)


class TestBeliefRevision:
    def test_supersede_lower_confidence(self, contradicted_graph):
        """The lower-confidence belief should be superseded."""
        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        provider = DeterministicContradictionProvider()

        result = engine.revise(contradicted_graph, provider)

        assert result.accepted
        assert result.beliefs_superseded == 1
        assert result.new_graph_id is not None
        # n2 (confidence 0.3) should be superseded by n1 (confidence 0.9)
        rev = result.revisions[0]
        assert rev["superseded"] == "n2"
        assert rev["superseded_by"] == "n1"

    def test_belief_revised_event_published(self, contradicted_graph):
        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        provider = DeterministicContradictionProvider()

        engine.revise(contradicted_graph, provider)

        revised_events = bus.history(EventKind.belief_revised)
        assert len(revised_events) == 1
        assert revised_events[0].payload["superseded_node_id"] == "n2"

        superseded_events = bus.history(EventKind.memory_superseded)
        assert len(superseded_events) == 1

    def test_no_contradictions_no_revision(self, prov, meta):
        """A graph with no contradictions should not be revised."""
        nodes = [
            Node(id="n1", label="A", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="B", kind=NodeKind.claim, provenance=prov, confidence=0.8),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        assert not result.accepted
        assert result.beliefs_superseded == 0
        assert result.contradictions_processed == 0

    def test_min_confidence_gap(self, prov, meta):
        """Beliefs with confidence gap below threshold should not be superseded."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.6),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.5),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus, min_confidence_gap=0.2)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # Gap is 0.1, below 0.2 threshold
        assert result.beliefs_superseded == 0

    def test_min_winner_confidence(self, prov, meta):
        """Winner below minimum confidence should not supersede."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.4),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.1),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus, min_winner_confidence=0.5)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # Winner confidence 0.4 < 0.5 threshold
        assert result.beliefs_superseded == 0

    def test_equal_confidence_no_supersede(self, prov, meta):
        """Equal confidence beliefs should not be superseded."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.7),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.7),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        assert result.beliefs_superseded == 0

    def test_already_superseded_not_revised(self, prov, meta):
        """Already-superseded nodes should not be revised again."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9,
                 epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.3,
                 epistemic_state=EpistemicState.superseded, superseded_by="n1"),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # n2 is already superseded, so no revision needed
        assert result.beliefs_superseded == 0

    def test_explicit_contradicts_edge(self, prov, meta):
        """Explicit contradicts edges should trigger belief revision."""
        nodes = [
            Node(id="n1", label="Claim A", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Claim B", kind=NodeKind.claim, provenance=prov, confidence=0.4),
        ]
        edges = [
            Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.contradicts, provenance=prov, confidence=0.8),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # The contradiction provider detects the explicit contradicts edge
        # n2 (0.4) should be superseded by n1 (0.9)
        assert result.beliefs_superseded == 1
        assert result.revisions[0]["superseded"] == "n2"

    def test_result_to_dict(self, contradicted_graph):
        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(contradicted_graph, DeterministicContradictionProvider())

        d = result.to_dict()
        assert "beliefs_superseded" in d
        assert "revisions" in d
        assert len(d["revisions"]) == 1

    def test_multiple_contradictions(self, prov, meta):
        """Multiple contradictions should all be processed."""
        nodes = [
            Node(id="n1", label="Claim A", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Claim A", kind=NodeKind.claim, provenance=prov, confidence=0.3),
            Node(id="n3", label="Claim B", kind=NodeKind.claim, provenance=prov, confidence=0.8),
            Node(id="n4", label="Claim B", kind=NodeKind.claim, provenance=prov, confidence=0.2),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        assert result.beliefs_superseded == 2
        assert result.contradictions_processed == 2
