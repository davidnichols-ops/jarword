"""Tests for epistemic state, contradiction detection, and belief revision.

Iteration 1 — the foundation of memory quality.
"""

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.store import GraphStore
from jarword_core.graph.view import GraphView


@pytest.fixture
def prov():
    return [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test",
    )]


@pytest.fixture
def meta():
    return ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")


@pytest.fixture
def graph_with_contradictions(prov, meta):
    """A graph with contradictions and superseded beliefs."""
    nodes = [
        Node(id="n1", label="YOLO is best", kind=NodeKind.claim, content="YOLO is the best detector",
             provenance=prov, confidence=0.9, epistemic_state=EpistemicState.observed),
        Node(id="n2", label="EfficientNet is better", kind=NodeKind.claim, content="EfficientNet outperforms YOLO",
             provenance=prov, confidence=0.8, epistemic_state=EpistemicState.observed),
        Node(id="n3", label="Old belief", kind=NodeKind.claim, content="We used to think X",
             provenance=prov, confidence=0.3, epistemic_state=EpistemicState.superseded,
             superseded_by="n4", valid_until="2026-01-01"),
        Node(id="n4", label="New belief", kind=NodeKind.claim, content="Now we know Y",
             provenance=prov, confidence=0.85, epistemic_state=EpistemicState.observed,
             valid_from="2026-01-01"),
        Node(id="n5", label="Hypothesis", kind=NodeKind.question, content="Maybe Z?",
             provenance=prov, confidence=0.4, epistemic_state=EpistemicState.hypothesized),
        Node(id="n6", label="Retracted claim", kind=NodeKind.claim, content="This was wrong",
             provenance=prov, confidence=0.1, epistemic_state=EpistemicState.retracted),
    ]

    edges = [
        Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.contradicts,
             provenance=prov, confidence=0.7),
        Edge(id="e2", src="n3", dst="n4", kind=EdgeKind.derives_from,
             provenance=prov, confidence=0.6),
    ]

    return CogGraph(
        id="g1", project_id="p1", parent_id=None,
        document_ids=["doc1"], nodes=nodes, edges=edges, meta=meta,
    )


class TestEpistemicState:
    def test_default_epistemic_state(self, prov):
        node = Node(label="test", provenance=prov)
        assert node.epistemic_state == EpistemicState.observed

    def test_is_active(self, prov):
        assert Node(label="a", provenance=prov, epistemic_state=EpistemicState.observed).is_active
        assert Node(label="b", provenance=prov, epistemic_state=EpistemicState.inferred).is_active
        assert Node(label="c", provenance=prov, epistemic_state=EpistemicState.hypothesized).is_active
        assert not Node(label="d", provenance=prov, epistemic_state=EpistemicState.superseded).is_active
        assert not Node(label="e", provenance=prov, epistemic_state=EpistemicState.retracted).is_active

    def test_is_certain(self, prov):
        assert Node(label="a", provenance=prov, epistemic_state=EpistemicState.observed).is_certain
        assert not Node(label="b", provenance=prov, epistemic_state=EpistemicState.inferred).is_certain
        assert not Node(label="c", provenance=prov, epistemic_state=EpistemicState.hypothesized).is_certain

    def test_epistemic_state_serialization(self, prov):
        node = Node(label="test", provenance=prov, epistemic_state=EpistemicState.inferred)
        d = node.model_dump()
        assert d["epistemic_state"] == "inferred"
        # Round-trip
        node2 = Node.model_validate(d)
        assert node2.epistemic_state == EpistemicState.inferred


class TestEpistemicQueries:
    def test_active_nodes(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        active = view.active_nodes()
        active_ids = {n.id for n in active}
        assert "n1" in active_ids  # observed
        assert "n2" in active_ids  # observed
        assert "n4" in active_ids  # observed
        assert "n5" in active_ids  # hypothesized
        assert "n3" not in active_ids  # superseded
        assert "n6" not in active_ids  # retracted

    def test_nodes_by_epistemic_state(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        observed = view.nodes_by_epistemic_state(EpistemicState.observed)
        assert len(observed) == 3  # n1, n2, n4
        superseded = view.nodes_by_epistemic_state(EpistemicState.superseded)
        assert len(superseded) == 1  # n3
        retracted = view.nodes_by_epistemic_state(EpistemicState.retracted)
        assert len(retracted) == 1  # n6

    def test_contradictions_explicit(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        contras = view.contradictions()
        assert len(contras) == 1
        src, dst, edge = contras[0]
        assert src.label == "YOLO is best"
        assert dst.label == "EfficientNet is better"
        assert edge.kind == EdgeKind.contradicts

    def test_detect_contradictions(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        detected = view.detect_contradictions()
        # Should find the explicit contradicts edge
        assert len(detected) >= 1
        # The explicit one should have score 1.0
        explicit = [d for d in detected if d[2] == 1.0]
        assert len(explicit) == 1

    def test_superseded_chain(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        chain = view.superseded_chain("n3")
        assert len(chain) == 2
        assert chain[0].id == "n3"  # old
        assert chain[1].id == "n4"  # new

    def test_belief_history(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        history = view.belief_history("n3")
        assert len(history) == 2
        assert history[0].id == "n4"  # current first
        assert history[1].id == "n3"  # old second

    def test_superseded_chain_no_chain(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        chain = view.superseded_chain("n1")
        assert len(chain) == 1  # just itself

    def test_superseded_chain_nonexistent(self, graph_with_contradictions):
        view = GraphView(graph_with_contradictions)
        chain = view.superseded_chain("nonexistent")
        assert len(chain) == 0


class TestEpistemicPersistence:
    def test_save_load_epistemic_state(self, tmp_path, prov, meta):
        store = GraphStore(tmp_path / "test.db")
        store.create_project("p1", "Test", "/tmp")

        node = Node(
            id="n1", label="Inferred claim", kind=NodeKind.claim,
            content="Inferred from evidence", provenance=prov,
            confidence=0.7, epistemic_state=EpistemicState.inferred,
            valid_from="2026-01-01", valid_until=None, superseded_by=None,
        )
        graph = CogGraph(
            id="g1", project_id="p1", parent_id=None,
            document_ids=["doc1"], nodes=[node], edges=[], meta=meta,
        )
        store.save_graph(graph)

        loaded = store.load_graph("g1")
        assert loaded is not None
        loaded_node = loaded.node_by_id("n1")
        assert loaded_node is not None
        assert loaded_node.epistemic_state == EpistemicState.inferred
        assert loaded_node.valid_from == "2026-01-01"
        assert loaded_node.valid_until is None
        assert loaded_node.superseded_by is None
        store.close()

    def test_save_load_superseded(self, tmp_path, prov, meta):
        store = GraphStore(tmp_path / "test.db")
        store.create_project("p1", "Test", "/tmp")

        old_node = Node(
            id="n_old", label="Old", kind=NodeKind.claim,
            content="Old belief", provenance=prov,
            confidence=0.3, epistemic_state=EpistemicState.superseded,
            valid_until="2026-06-01", superseded_by="n_new",
        )
        new_node = Node(
            id="n_new", label="New", kind=NodeKind.claim,
            content="New belief", provenance=prov,
            confidence=0.9, epistemic_state=EpistemicState.observed,
            valid_from="2026-06-01",
        )
        graph = CogGraph(
            id="g1", project_id="p1", parent_id=None,
            document_ids=["doc1"], nodes=[old_node, new_node], edges=[], meta=meta,
        )
        store.save_graph(graph)

        loaded = store.load_graph("g1")
        old = loaded.node_by_id("n_old")
        new = loaded.node_by_id("n_new")
        assert old.epistemic_state == EpistemicState.superseded
        assert old.superseded_by == "n_new"
        assert old.valid_until == "2026-06-01"
        assert new.epistemic_state == EpistemicState.observed
        assert new.valid_from == "2026-06-01"
        store.close()


class TestContradictionDetection:
    def test_detect_same_label_different_confidence(self, prov, meta):
        """Two claims with the same label but very different confidence."""
        nodes = [
            Node(id="n1", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.9, epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.2, epistemic_state=EpistemicState.observed),
        ]
        graph = CogGraph(id="g", project_id="p", parent_id=None,
                        document_ids=[], nodes=nodes, edges=[], meta=meta)
        view = GraphView(graph)
        detected = view.detect_contradictions()
        assert len(detected) >= 1
        # Should have a conflict score > 0.3
        assert any(d[2] > 0.3 for d in detected)

    def test_no_contradiction_different_labels(self, prov, meta):
        nodes = [
            Node(id="n1", label="Claim A", kind=NodeKind.claim,
                 provenance=prov, confidence=0.9, epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Claim B", kind=NodeKind.claim,
                 provenance=prov, confidence=0.2, epistemic_state=EpistemicState.observed),
        ]
        graph = CogGraph(id="g", project_id="p", parent_id=None,
                        document_ids=[], nodes=nodes, edges=[], meta=meta)
        view = GraphView(graph)
        detected = view.detect_contradictions()
        # No same-label pairs, no explicit contradicts edges
        assert len(detected) == 0

    def test_no_contradiction_same_confidence(self, prov, meta):
        nodes = [
            Node(id="n1", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.5, epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.5, epistemic_state=EpistemicState.observed),
        ]
        graph = CogGraph(id="g", project_id="p", parent_id=None,
                        document_ids=[], nodes=nodes, edges=[], meta=meta)
        view = GraphView(graph)
        detected = view.detect_contradictions()
        # Same confidence = no conflict
        assert len(detected) == 0

    def test_retracted_nodes_not_checked(self, prov, meta):
        """Retracted nodes should not be considered for contradiction detection."""
        nodes = [
            Node(id="n1", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.9, epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Same claim", kind=NodeKind.claim,
                 provenance=prov, confidence=0.1, epistemic_state=EpistemicState.retracted),
        ]
        graph = CogGraph(id="g", project_id="p", parent_id=None,
                        document_ids=[], nodes=nodes, edges=[], meta=meta)
        view = GraphView(graph)
        detected = view.detect_contradictions()
        # n2 is retracted, so no contradiction detected
        assert len(detected) == 0
