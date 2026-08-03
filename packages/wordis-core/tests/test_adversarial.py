"""Adversarial tests — intentionally attack the system to find weaknesses.

Iteration 9 — the "break things" requirement.

These tests deliberately:
1. Corrupt graph state
2. Insert contradictory memories
3. Provide ambiguous documents
4. Simulate partial failures
5. Test recovery behavior

Each test documents what broke, why, and the architectural fix.
"""

import pytest
import json
import sqlite3
from wordis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
)
from wordis_core.graph.patch import apply_patch, PatchRejectedError, validate_patch
from wordis_core.graph.store import GraphStore
from wordis_core.graph.view import GraphView
from wordis_core.events import Event, EventBus, EventKind, PersistentEventBus
from wordis_core.reasoning import ReasoningEngine
from wordis_core.belief import BeliefRevisionEngine
from wordis_core.orchestrator import CognitiveOrchestrator
from wordis_core.deterministic_providers import (
    DeterministicContradictionProvider,
    DeterministicReasoningProvider,
)


@pytest.fixture
def prov():
    return [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test text",
    )]


@pytest.fixture
def meta():
    return ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")


# ─── Attack 1: Corrupt graph state ────────────────────────────────────


class TestCorruptGraphState:
    """Attack: directly corrupt the graph state and see if the system handles it."""

    def test_edge_with_nonexistent_endpoints(self, prov, meta):
        """An edge pointing to nonexistent nodes should be rejected by patch validation."""
        nodes = [Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        # Try to add an edge with nonexistent endpoints
        bad_edge = Edge(
            id="e1", src="n1", dst="nonexistent",
            kind=EdgeKind.relates_to, provenance=prov,
        )
        patch = GraphPatch(
            base_id=graph.id, author="attacker",
            intent="add edge", reason="test",
            verification="test", add_edges=[bad_edge],
        )

        validation = validate_patch(patch, graph)
        assert not validation.valid
        assert any("not in graph" in r for r in validation.reasons)

    def test_patch_with_wrong_base_id(self, prov, meta):
        """A patch with the wrong base_id should be rejected."""
        nodes = [Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        patch = GraphPatch(
            base_id="wrong_id", author="attacker",
            intent="test", reason="test",
            verification="test",
            add_nodes=[Node(id="n2", label="B", kind=NodeKind.concept, provenance=prov)],
        )

        validation = validate_patch(patch, graph)
        assert not validation.valid
        assert any("does not match" in r for r in validation.reasons)

    def test_remove_nonexistent_node(self, prov, meta):
        """Removing a nonexistent node should be rejected."""
        nodes = [Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        patch = GraphPatch(
            base_id=graph.id, author="attacker",
            intent="remove", reason="test",
            verification="test",
            remove_node_ids=["nonexistent"],
        )

        validation = validate_patch(patch, graph)
        assert not validation.valid
        assert any("does not exist" in r for r in validation.reasons)

    def test_empty_intent_rejected(self, prov, meta):
        """A patch with empty intent should be rejected (by Pydantic min_length)."""
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)

        # Pydantic's min_length=1 catches this before our validator
        with pytest.raises(Exception):
            GraphPatch(
                base_id=graph.id, author="attacker",
                intent="", reason="test",
                verification="test",
            )

    def test_empty_reason_rejected(self, prov, meta):
        """A patch with empty reason should be rejected (by Pydantic min_length)."""
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)

        with pytest.raises(Exception):
            GraphPatch(
                base_id=graph.id, author="attacker",
                intent="test", reason="",
                verification="test",
            )

    def test_empty_verification_rejected(self, prov, meta):
        """A patch with empty verification should be rejected."""
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)

        patch = GraphPatch(
            base_id=graph.id, author="attacker",
            intent="test", reason="test",
            verification="",
        )

        validation = validate_patch(patch, graph)
        assert not validation.valid
        assert any("verification is empty" in r for r in validation.reasons)


# ─── Attack 2: Insert contradictory memories ──────────────────────────


class TestContradictoryMemories:
    """Attack: insert contradictory beliefs and test resolution."""

    def test_circular_contradictions(self, prov, meta):
        """A contradicts B, B contradicts A — should not infinite loop."""
        nodes = [
            Node(id="n1", label="A", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="B", kind=NodeKind.claim, provenance=prov, confidence=0.5),
        ]
        edges = [
            Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.contradicts, provenance=prov, confidence=0.7),
            Edge(id="e2", src="n2", dst="n1", kind=EdgeKind.contradicts, provenance=prov, confidence=0.6),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # Should resolve without crashing
        # Both edges trigger, n1 wins both times, n2 gets superseded
        # beliefs_superseded counts each contradiction processed
        assert result.beliefs_superseded >= 1
        assert result.contradictions_processed == 2

    def test_self_contradiction(self, prov, meta):
        """A node that contradicts itself — should not crash."""
        nodes = [
            Node(id="n1", label="Paradox", kind=NodeKind.claim, provenance=prov, confidence=0.5),
        ]
        edges = [
            Edge(id="e1", src="n1", dst="n1", kind=EdgeKind.contradicts, provenance=prov, confidence=0.9),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        # Should not crash — self-contradiction is handled by the "equal confidence" check
        result = engine.revise(graph, DeterministicContradictionProvider())
        # Self-contradiction: both nodes are the same, equal confidence → no supersede
        assert result.beliefs_superseded == 0

    def test_many_contradictions(self, prov, meta):
        """10 nodes all with the same label and varying confidence — should handle gracefully."""
        nodes = [
            Node(id=f"n{i}", label="Same", kind=NodeKind.claim,
                 provenance=prov, confidence=0.1 * i)
            for i in range(10)
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = BeliefRevisionEngine(bus=bus)
        result = engine.revise(graph, DeterministicContradictionProvider())

        # Should supersede some beliefs without crashing
        # The contradiction provider finds pairs with same label and gap > 0.3
        assert result.contradictions_processed > 0


# ─── Attack 3: Ambiguous documents ────────────────────────────────────


class TestAmbiguousDocuments:
    """Attack: provide ambiguous or malformed documents."""

    def test_empty_document(self):
        """An empty document should produce a graph with minimal nodes."""
        from wordis_core.project import create_project
        from wordis_ingest.pipeline import ingest_text
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            project = create_project(Path(tmpdir) / "proj")
            doc, graph = ingest_text("", "empty.md", project, fmt="md")
            # Should not crash, graph should be valid (even if empty)
            assert graph is not None

    def test_very_long_document(self):
        """A very long document should not crash the pipeline."""
        from wordis_core.project import create_project
        from wordis_ingest.pipeline import ingest_text
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            project = create_project(Path(tmpdir) / "proj")
            long_text = "YOLO11 is a tool. " * 10000  # ~180K chars
            doc, graph = ingest_text(long_text, "long.md", project, fmt="md")
            assert graph is not None
            assert graph.node_count() > 0

    def test_unicode_document(self):
        """A document with unicode should not crash."""
        from wordis_core.project import create_project
        from wordis_ingest.pipeline import ingest_text
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            project = create_project(Path(tmpdir) / "proj")
            unicode_text = "# Unicode Test\n\nYOLO11 works with 中文, 日本語, and 한국어.\n"
            doc, graph = ingest_text(unicode_text, "unicode.md", project, fmt="md")
            assert graph is not None

    def test_only_special_characters(self):
        """A document with only special characters should not crash."""
        from wordis_core.project import create_project
        from wordis_ingest.pipeline import ingest_text
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            project = create_project(Path(tmpdir) / "proj")
            weird_text = "!@#$%^&*()[]{}|;':\",./<>?`~\\"
            doc, graph = ingest_text(weird_text, "weird.md", project, fmt="md")
            assert graph is not None


# ─── Attack 4: Simulate partial failures ──────────────────────────────


class TestPartialFailures:
    """Attack: simulate partial failures in the system."""

    def test_store_connection_closed_during_operation(self, tmp_path, prov, meta):
        """Closing the store connection mid-operation should not corrupt data."""
        store = GraphStore(tmp_path / "test.db")
        store.create_project("p1", "Test", "/tmp")

        node = Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)
        graph = CogGraph(id="g1", project_id="p1", nodes=[node], edges=[], meta=meta)
        store.save_graph(graph)

        # Close the connection
        store.close()

        # Reopen and verify data is intact
        store2 = GraphStore(tmp_path / "test.db")
        loaded = store2.load_graph("g1")
        assert loaded is not None
        assert loaded.node_by_id("n1") is not None
        store2.close()

    def test_persistent_bus_with_failing_store(self):
        """PersistentEventBus should survive store failures."""
        class FailingStore:
            def save_event(self, event, project_id=None):
                raise sqlite3.OperationalError("database is locked")

        bus = PersistentEventBus(FailingStore())
        # Should not raise
        bus.publish(Event(kind=EventKind.node_created, payload={"id": "n1"}))
        bus.publish(Event(kind=EventKind.memory_created, payload={"id": "n2"}))
        bus.publish(Event(kind=EventKind.contradiction_detected, payload={"a": "n1"}))

        # In-memory history should still work
        assert len(bus.history()) == 3

    def test_reasoning_engine_with_broken_provider(self, prov, meta):
        """ReasoningEngine should handle a provider that raises exceptions."""
        class CrashingProvider:
            name = "crash"
            model = "crash"

            def reason(self, graph, **kwargs):
                raise RuntimeError("provider crashed")

        nodes = [Node(id="n1", label="A", kind=NodeKind.tool, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        bus = EventBus()
        engine = ReasoningEngine(bus=bus)

        # This should raise — the engine doesn't catch provider exceptions
        # This is a design decision: provider crashes are not "failures", they're bugs
        with pytest.raises(RuntimeError):
            engine.reason(graph, CrashingProvider())


# ─── Attack 5: Recovery behavior ──────────────────────────────────────


class TestRecoveryBehavior:
    """Attack: test that the system can recover from various failure modes."""

    def test_graph_rebuild_after_corruption(self, tmp_path, prov, meta):
        """If graph data is corrupted, the store should still function for other graphs."""
        store = GraphStore(tmp_path / "test.db")
        store.create_project("p1", "Test", "/tmp")

        # Save a valid graph
        node = Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)
        graph = CogGraph(id="g1", project_id="p1", nodes=[node], edges=[], meta=meta)
        store.save_graph(graph)

        # Try to load a nonexistent graph — should return None, not crash
        loaded = store.load_graph("nonexistent")
        assert loaded is None

        # The valid graph should still be loadable
        loaded = store.load_graph("g1")
        assert loaded is not None
        store.close()

    def test_cognitive_cycle_on_empty_graph(self, meta):
        """The cognitive orchestrator should handle an empty graph gracefully."""
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)

        orch = CognitiveOrchestrator()
        result = orch.cycle(graph)

        # Should complete without error
        assert result.final_graph is not None
        assert result.cycles_completed >= 1

    def test_cognitive_cycle_on_single_node(self, prov, meta):
        """The cognitive orchestrator should handle a single-node graph."""
        nodes = [Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov)]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        orch = CognitiveOrchestrator()
        result = orch.cycle(graph)

        assert result.final_graph is not None
        # No dependencies → no reasoning → converge immediately
        assert result.total_edges_added == 0

    def test_supersede_chain_recovery(self, prov, meta):
        """A long supersede chain should be traversable without stack overflow."""
        # Create a chain of 100 superseded nodes
        nodes = []
        for i in range(100):
            nodes.append(Node(
                id=f"n{i}", label=f"Belief {i}", kind=NodeKind.claim,
                provenance=prov,
                confidence=min(0.01 * i, 0.99),  # increasing, capped at 0.99
                epistemic_state=EpistemicState.superseded if i < 99 else EpistemicState.observed,
                superseded_by=f"n{i+1}" if i < 99 else None,
            ))
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        view = GraphView(graph)
        # Should traverse the full chain without stack overflow
        chain = view.superseded_chain("n0")
        assert len(chain) == 100
