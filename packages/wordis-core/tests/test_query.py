"""Tests for the query engine — structured graph queries.

Iteration 14 — the system can answer complex questions about the graph.
"""

import pytest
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
from wordis_core.query import Query, QueryResult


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
def complex_graph(prov, meta):
    """A graph with various node kinds, edges, and epistemic states."""
    nodes = [
        Node(id="n1", label="YOLO11", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n2", label="CoreML", kind=NodeKind.tool, provenance=prov, confidence=0.85),
        Node(id="n3", label="PyTorch", kind=NodeKind.tool, provenance=prov, confidence=0.8),
        Node(id="n4", label="Detection System", kind=NodeKind.system, provenance=prov, confidence=0.7),
        Node(id="n5", label="Old Claim", kind=NodeKind.claim, provenance=prov, confidence=0.3,
             epistemic_state=EpistemicState.superseded, superseded_by="n1"),
        Node(id="n6", label="Weak Claim", kind=NodeKind.claim, provenance=prov, confidence=0.2),
    ]
    edges = [
        Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
        Edge(id="e2", src="n1", dst="n3", kind=EdgeKind.depends_on, provenance=prov, confidence=0.8),
        Edge(id="e3", src="n4", dst="n1", kind=EdgeKind.relates_to, provenance=prov, confidence=0.7),
        Edge(id="e4", src="n1", dst="n5", kind=EdgeKind.contradicts, provenance=prov, confidence=0.8),
    ]
    return CogGraph(id="g1", project_id="p1", nodes=nodes, edges=edges, meta=meta)


class TestQuery:
    def test_all_nodes(self, complex_graph):
        result = Query(complex_graph).results()
        assert result.node_count == 6

    def test_filter_by_kind(self, complex_graph):
        result = Query(complex_graph).nodes(kind=NodeKind.tool).results()
        assert result.node_count == 3
        assert all(n.kind == NodeKind.tool for n in result.nodes)

    def test_filter_by_epistemic_state(self, complex_graph):
        result = Query(complex_graph).nodes(epistemic_state=EpistemicState.superseded).results()
        assert result.node_count == 1
        assert result.nodes[0].label == "Old Claim"

    def test_filter_by_min_confidence(self, complex_graph):
        result = Query(complex_graph).nodes(min_confidence=0.8).results()
        assert result.node_count == 3  # n1 (0.9), n2 (0.85), n3 (0.8)

    def test_filter_by_max_confidence(self, complex_graph):
        result = Query(complex_graph).nodes(max_confidence=0.3).results()
        assert result.node_count == 2  # n5 (0.3), n6 (0.2)

    def test_filter_by_label_contains(self, complex_graph):
        result = Query(complex_graph).nodes(label_contains="Claim").results()
        assert result.node_count == 2  # Old Claim, Weak Claim

    def test_filter_by_label_equals(self, complex_graph):
        result = Query(complex_graph).nodes(label_equals="YOLO11").results()
        assert result.node_count == 1
        assert result.nodes[0].label == "YOLO11"

    def test_active_only(self, complex_graph):
        result = Query(complex_graph).nodes(active_only=True).results()
        assert result.node_count == 5  # all except n5 (superseded)

    def test_depends_on(self, complex_graph):
        result = Query(complex_graph).depends_on("CoreML").results()
        assert result.node_count == 1
        assert result.nodes[0].label == "YOLO11"

    def test_depended_by(self, complex_graph):
        result = Query(complex_graph).depended_by("YOLO11").results()
        assert result.node_count == 2  # CoreML, PyTorch

    def test_related_to(self, complex_graph):
        result = Query(complex_graph).related_to("YOLO11").results()
        assert result.node_count == 1  # Detection System

    def test_contradicted(self, complex_graph):
        result = Query(complex_graph).contradicted().results()
        assert result.node_count == 2  # n1 and n5 (both in contradicts edge)

    def test_superseded(self, complex_graph):
        result = Query(complex_graph).superseded().results()
        assert result.node_count == 1
        assert result.nodes[0].label == "Old Claim"

    def test_from_document(self, complex_graph):
        result = Query(complex_graph).from_document("doc1").results()
        assert result.node_count == 6  # all from doc1

    def test_from_nonexistent_document(self, complex_graph):
        result = Query(complex_graph).from_document("nonexistent").results()
        assert result.node_count == 0

    def test_chained_filters(self, complex_graph):
        result = (Query(complex_graph)
                  .nodes(kind=NodeKind.tool)
                  .nodes(min_confidence=0.85)
                  .results())
        assert result.node_count == 2  # YOLO11 (0.9), CoreML (0.85)

    def test_edge_filter(self, complex_graph):
        result = Query(complex_graph).edges(kind=EdgeKind.depends_on).results()
        assert result.edge_count == 2

    def test_empty_result(self, complex_graph):
        result = Query(complex_graph).nodes(label_equals="Nonexistent").results()
        assert result.is_empty
        assert result.node_count == 0

    def test_result_labels(self, complex_graph):
        result = Query(complex_graph).nodes(kind=NodeKind.tool).results()
        labels = result.labels()
        assert "YOLO11" in labels
        assert "CoreML" in labels
        assert "PyTorch" in labels

    def test_result_to_dict(self, complex_graph):
        result = Query(complex_graph).nodes(kind=NodeKind.tool).results()
        d = result.to_dict()
        assert "node_count" in d
        assert "nodes" in d
        assert "explanation" in d

    def test_explanation_generated(self, complex_graph):
        result = Query(complex_graph).nodes(kind=NodeKind.tool).depends_on("CoreML").results()
        assert "kind=tool" in result.explanation
        assert "depends on 'CoreML'" in result.explanation
