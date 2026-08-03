"""Tests for temporal intelligence — time-aware reasoning.

Iteration 12 — temporal indexing, time-travel queries, and timeline generation.
"""

import pytest
from jarvis_core.graph.models import (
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
from jarvis_core.graph.patch import apply_patch
from jarvis_core.temporal import (
    DiffResult,
    GraphVersion,
    TemporalIndex,
    TemporalQuery,
    TimelineEntry,
    diff_graphs_temporal,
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


@pytest.fixture
def base_graph(prov, meta):
    """A base graph with 2 nodes."""
    nodes = [
        Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov, confidence=0.9),
        Node(id="n2", label="B", kind=NodeKind.concept, provenance=prov, confidence=0.8),
    ]
    return CogGraph(id="g1", project_id="p1", nodes=nodes, edges=[], meta=meta)


class TestTemporalIndex:
    def test_add_version(self, base_graph):
        index = TemporalIndex()
        version = index.add_version(base_graph, author="test", intent="base")

        assert version.graph_id == "g1"
        assert version.node_count == 2
        assert version.author == "test"
        assert len(index.versions) == 1

    def test_versions_before(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Add a second version later
        patch = GraphPatch(
            base_id=base_graph.id, author="test",
            intent="add node", reason="test", verification="test",
            add_nodes=[Node(id="n3", label="C", kind=NodeKind.concept, provenance=[Provenance(
                document_id="d", chunk_id="c", char_start=0, char_end=5, snippet="C"
            )])],
        )
        new_graph, _ = apply_patch(base_graph, patch)
        index.add_version(new_graph)

        # Query versions before the second graph's timestamp
        versions = index.versions_before(new_graph.created_at)
        assert len(versions) >= 1

    def test_version_at(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Query at the base graph's timestamp
        version = index.version_at(base_graph.created_at)
        assert version is not None
        assert version.graph_id == "g1"

    def test_version_at_future_time(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Query at a future timestamp
        version = index.version_at("2099-01-01T00:00:00+00:00")
        assert version is not None  # returns the most recent before that time
        assert version.graph_id == "g1"

    def test_version_at_past_time(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Query before any version exists
        version = index.version_at("2000-01-01T00:00:00+00:00")
        assert version is None

    def test_version_chain(self, base_graph, prov):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Create a child graph
        patch = GraphPatch(
            base_id=base_graph.id, author="test",
            intent="add", reason="test", verification="test",
            add_nodes=[Node(id="n3", label="C", kind=NodeKind.concept, provenance=prov)],
        )
        child, _ = apply_patch(base_graph, patch)
        index.add_version(child)

        graphs = {base_graph.id: base_graph, child.id: child}
        chain = index.version_chain(child.id, graphs)

        assert len(chain) == 2
        assert chain[0].graph_id == base_graph.id
        assert chain[1].graph_id == child.id


class TestTemporalQuery:
    def test_state_at(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)
        graphs = {base_graph.id: base_graph}

        query = TemporalQuery(index, graphs)
        state = query.state_at(base_graph.created_at)

        assert state is not None
        assert state.id == base_graph.id

    def test_state_at_nonexistent_time(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)
        graphs = {base_graph.id: base_graph}

        query = TemporalQuery(index, graphs)
        state = query.state_at("2000-01-01T00:00:00+00:00")

        assert state is None

    def test_diff(self, base_graph, prov):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Create a child graph with an added node
        patch = GraphPatch(
            base_id=base_graph.id, author="test",
            intent="add node", reason="test", verification="test",
            add_nodes=[Node(id="n3", label="C", kind=NodeKind.concept, provenance=prov)],
        )
        child, _ = apply_patch(base_graph, patch)
        index.add_version(child)

        graphs = {base_graph.id: base_graph, child.id: child}
        query = TemporalQuery(index, graphs)

        diff = query.diff(base_graph.created_at, child.created_at)

        assert diff.from_graph_id == base_graph.id
        assert diff.to_graph_id == child.id
        assert len(diff.nodes_added) == 1
        assert diff.nodes_added[0].label == "C"

    def test_timeline(self, base_graph):
        index = TemporalIndex()
        index.add_version(base_graph)
        graphs = {base_graph.id: base_graph}

        query = TemporalQuery(index, graphs)
        timeline = query.timeline()

        assert len(timeline) >= 1
        assert timeline[0].event_type == "graph_version"

    def test_timeline_with_epistemic_changes(self, base_graph, prov):
        index = TemporalIndex()
        index.add_version(base_graph)

        # Create a child with a superseded node
        superseded = base_graph.nodes[0].model_copy()
        superseded.epistemic_state = EpistemicState.superseded
        superseded.superseded_by = "n2"

        patch = GraphPatch(
            base_id=base_graph.id, author="test",
            intent="supersede", reason="test", verification="test",
            update_nodes=[superseded],
        )
        child, _ = apply_patch(base_graph, patch)
        index.add_version(child)

        graphs = {base_graph.id: base_graph, child.id: child}
        query = TemporalQuery(index, graphs)
        timeline = query.timeline()

        # Should have graph_version entries and epistemic change entries
        epistemic_entries = [e for e in timeline if e.event_type == "node_superseded"]
        assert len(epistemic_entries) >= 1


class TestDiffGraphsTemporal:
    def test_identical_graphs(self, base_graph):
        diff = diff_graphs_temporal(base_graph, base_graph)
        assert not diff.has_changes

    def test_node_added(self, base_graph, prov):
        new_graph = CogGraph(
            id="g2", project_id="p1",
            nodes=base_graph.nodes + [Node(id="n3", label="C", kind=NodeKind.concept, provenance=prov)],
            edges=[], meta=base_graph.meta,
        )
        diff = diff_graphs_temporal(base_graph, new_graph)
        assert len(diff.nodes_added) == 1
        assert not diff.nodes_removed

    def test_node_removed(self, base_graph):
        new_graph = CogGraph(
            id="g2", project_id="p1",
            nodes=[base_graph.nodes[0]],  # only first node
            edges=[], meta=base_graph.meta,
        )
        diff = diff_graphs_temporal(base_graph, new_graph)
        assert len(diff.nodes_removed) == 1
        assert not diff.nodes_added

    def test_epistemic_change(self, base_graph):
        superseded = base_graph.nodes[0].model_copy()
        superseded.epistemic_state = EpistemicState.superseded

        new_graph = CogGraph(
            id="g2", project_id="p1",
            nodes=[superseded, base_graph.nodes[1]],
            edges=[], meta=base_graph.meta,
        )
        diff = diff_graphs_temporal(base_graph, new_graph)
        assert len(diff.epistemic_changes) == 1
        _, from_state, to_state = diff.epistemic_changes[0]
        assert from_state == EpistemicState.observed
        assert to_state == EpistemicState.superseded

    def test_diff_summary(self, base_graph, prov):
        new_graph = CogGraph(
            id="g2", project_id="p1",
            nodes=base_graph.nodes + [Node(id="n3", label="C", kind=NodeKind.concept, provenance=prov)],
            edges=base_graph.edges + [Edge(id="e1", src="n1", dst="n3", kind=EdgeKind.relates_to, provenance=prov)],
            meta=base_graph.meta,
        )
        diff = diff_graphs_temporal(base_graph, new_graph)
        summary = diff.summary()
        assert summary["nodes_added"] == 1
        assert summary["edges_added"] == 1

    def test_edge_added(self, base_graph, prov):
        new_graph = CogGraph(
            id="g2", project_id="p1",
            nodes=base_graph.nodes,
            edges=[Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.relates_to, provenance=prov)],
            meta=base_graph.meta,
        )
        diff = diff_graphs_temporal(base_graph, new_graph)
        assert len(diff.edges_added) == 1
        assert not diff.edges_removed
