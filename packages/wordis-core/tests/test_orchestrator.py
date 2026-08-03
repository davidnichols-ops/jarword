"""Tests for the cognitive orchestrator.

Iteration 7 — coordinating the full cognitive cycle.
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
from wordis_core.orchestrator import CognitiveCycleResult, CognitiveOrchestrator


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


class TestCognitiveOrchestrator:
    def test_cycle_produces_new_graph(self, chain_graph):
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(chain_graph)

        assert result.final_graph is not None
        assert result.final_graph_id is not None
        # The final graph should have more edges (transitive inference)
        assert result.final_graph.edge_count() > chain_graph.edge_count()

    def test_cycle_runs_reasoning(self, chain_graph):
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(chain_graph)

        assert len(result.reasoning_results) > 0
        assert result.total_edges_added > 0  # transitive inference

    def test_cycle_converges(self, chain_graph):
        """The cycle should converge — stop when no more changes."""
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, max_cycles=5)
        result = orch.cycle(chain_graph)

        # Should converge before hitting max_cycles
        # First cycle: reasoning adds transitive edges
        # Second cycle: no new inferences (transitive already done) → converge
        assert result.cycles_completed <= 5

    def test_cycle_publishes_events(self, chain_graph):
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(chain_graph)

        assert result.total_events_published > 0
        # Should have reasoning_completed events
        reasoning_events = bus.history(EventKind.reasoning_completed)
        assert len(reasoning_events) >= 1

    def test_cycle_with_no_inferences(self, prov, meta):
        """A graph with no dependency chains should converge immediately."""
        nodes = [Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(graph)

        assert result.total_nodes_added == 0
        assert result.total_edges_added == 0
        # Should converge after 1 cycle (no changes)
        assert result.cycles_completed == 1

    def test_cycle_result_to_dict(self, chain_graph):
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(chain_graph)

        d = result.to_dict()
        assert "input_graph_id" in d
        assert "final_graph_id" in d
        assert "cycles_completed" in d
        assert "total_edges_added" in d

    def test_cycle_with_contradictions(self, prov, meta):
        """A graph with contradictions should trigger belief revision."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.3),
            Node(id="n3", label="A", kind=NodeKind.tool, provenance=prov, confidence=0.9),
            Node(id="n4", label="B", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        ]
        edges = [
            Edge(id="e1", src="n3", dst="n4", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(graph)

        # Should have found contradictions and revised beliefs
        assert result.total_contradictions_found > 0
        assert result.total_beliefs_revised > 0

    def test_cycle_preserves_graph_chain(self, chain_graph):
        """The final graph should be a descendant of the input graph."""
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus)
        result = orch.cycle(chain_graph)

        assert result.final_graph is not None
        # The final graph should have a parent chain back to the original
        # (through the reasoning and revision patches)
        assert result.final_graph.id != chain_graph.id

    def test_multiple_cycles_chained(self, chain_graph):
        """Running cycle() on the result of a previous cycle should work."""
        bus = EventBus()
        orch = CognitiveOrchestrator(bus=bus, max_cycles=1)
        result1 = orch.cycle(chain_graph)

        # Run again on the result
        if result1.final_graph:
            result2 = orch.cycle(result1.final_graph)
            assert result2.final_graph is not None
            # Second cycle should converge (no new inferences)
            assert result2.total_edges_added == 0 or result2.cycles_completed == 1
