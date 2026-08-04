"""Tests for CogGraph IR models."""

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
    VerificationStatus,
)


def _prov(doc_id="doc_1", chunk="c_1", start=0, end=10, snippet="hello"):
    return Provenance(document_id=doc_id, chunk_id=chunk, char_start=start, char_end=end, snippet=snippet)


class TestProvenance:
    def test_basic_creation(self):
        p = _prov()
        assert p.document_id == "doc_1"
        assert p.char_start == 0
        assert p.char_end == 10
        assert p.snippet == "hello"

    def test_end_before_start_raises(self):
        with pytest.raises(ValueError, match="char_end"):
            Provenance(document_id="d", chunk_id="c", char_start=10, char_end=5, snippet="x")

    def test_end_equal_start_ok(self):
        p = Provenance(document_id="d", chunk_id="c", char_start=5, char_end=5, snippet="")
        assert p.char_end == 5

    def test_equality(self):
        p1 = _prov()
        p2 = _prov()
        assert p1 == p2

    def test_serialization_roundtrip(self):
        p = _prov()
        j = p.model_dump_json()
        p2 = Provenance.model_validate_json(j)
        assert p == p2


class TestNode:
    def test_basic_creation(self):
        n = Node(label="YOLO11", kind=NodeKind.tool)
        assert n.label == "YOLO11"
        assert n.kind == NodeKind.tool
        assert n.confidence == 1.0
        assert n.id.startswith("n_")

    def test_auto_id(self):
        n1 = Node(label="A")
        n2 = Node(label="B")
        assert n1.id != n2.id

    def test_add_provenance(self):
        n = Node(label="A")
        p = _prov()
        n.add_provenance(p)
        assert len(n.provenance) == 1
        # Adding same provenance twice doesn't duplicate
        n.add_provenance(p)
        assert len(n.provenance) == 1

    def test_serialization_roundtrip(self):
        n = Node(label="YOLO11", kind=NodeKind.tool, content="Object detection model", confidence=0.9)
        n.add_provenance(_prov(snippet="uses YOLO11"))
        j = n.model_dump_json()
        n2 = Node.model_validate_json(j)
        assert n2.label == "YOLO11"
        assert n2.kind == NodeKind.tool
        assert n2.confidence == 0.9
        assert len(n2.provenance) == 1

    def test_confidence_bounds(self):
        with pytest.raises(ValueError):
            Node(label="A", confidence=-0.1)
        with pytest.raises(ValueError):
            Node(label="A", confidence=1.5)


class TestEdge:
    def test_basic_creation(self):
        e = Edge(src="n_1", dst="n_2", kind=EdgeKind.depends_on)
        assert e.src == "n_1"
        assert e.dst == "n_2"
        assert e.kind == EdgeKind.depends_on
        assert e.id.startswith("e_")

    def test_serialization_roundtrip(self):
        e = Edge(src="n_1", dst="n_2", kind=EdgeKind.implements, confidence=0.8)
        e.add_provenance(_prov(snippet="implements X"))
        j = e.model_dump_json()
        e2 = Edge.model_validate_json(j)
        assert e2.src == "n_1"
        assert e2.kind == EdgeKind.implements
        assert e2.confidence == 0.8
        assert len(e2.provenance) == 1


class TestCogGraph:
    def test_empty_graph(self):
        g = CogGraph(project_id="proj_1")
        assert g.node_count() == 0
        assert g.edge_count() == 0
        assert g.parent_id is None
        assert g.id.startswith("g_")

    def test_node_edge_lookup(self):
        n1 = Node(label="A")
        n2 = Node(label="B")
        e = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on)
        g = CogGraph(project_id="p", nodes=[n1, n2], edges=[e])
        assert g.node_by_id(n1.id) is n1
        assert g.edge_by_id(e.id) is e
        assert g.node_by_id("nonexistent") is None

    def test_nodes_by_label(self):
        n1 = Node(label="YOLO11")
        n2 = Node(label="yolo11")  # case insensitive
        g = CogGraph(project_id="p", nodes=[n1, n2])
        assert len(g.nodes_by_label("YOLO11")) == 2

    def test_nodes_by_kind(self):
        n1 = Node(label="A", kind=NodeKind.concept)
        n2 = Node(label="B", kind=NodeKind.tool)
        g = CogGraph(project_id="p", nodes=[n1, n2])
        assert len(g.nodes_by_kind(NodeKind.tool)) == 1
        assert g.nodes_by_kind(NodeKind.tool)[0].label == "B"

    def test_edges_from_to(self):
        n1 = Node(label="A")
        n2 = Node(label="B")
        n3 = Node(label="C")
        e1 = Edge(src=n1.id, dst=n2.id)
        e2 = Edge(src=n2.id, dst=n3.id)
        g = CogGraph(project_id="p", nodes=[n1, n2, n3], edges=[e1, e2])
        assert len(g.edges_from(n1.id)) == 1
        assert len(g.edges_to(n2.id)) == 1
        assert len(g.edges_from(n3.id)) == 0

    def test_neighbors(self):
        n1 = Node(label="A")
        n2 = Node(label="B")
        n3 = Node(label="C")
        e1 = Edge(src=n1.id, dst=n2.id)
        e2 = Edge(src=n3.id, dst=n1.id)
        g = CogGraph(project_id="p", nodes=[n1, n2, n3], edges=[e1, e2])
        neighbors = g.neighbors(n1.id)
        labels = {n.label for n in neighbors}
        assert labels == {"B", "C"}

    def test_serialization_roundtrip(self):
        n1 = Node(label="A", kind=NodeKind.concept)
        n2 = Node(label="B", kind=NodeKind.tool)
        e = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, confidence=0.85)
        g = CogGraph(project_id="p", nodes=[n1, n2], edges=[e], document_ids=["doc_1"])
        j = g.model_dump_json()
        g2 = CogGraph.model_validate_json(j)
        assert g2.node_count() == 2
        assert g2.edge_count() == 1
        assert g2.edges[0].confidence == 0.85
        assert g2.document_ids == ["doc_1"]


class TestGraphPatch:
    def test_empty_patch(self):
        p = GraphPatch(base_id="g_1", author="user", intent="test", reason="testing")
        assert p.is_empty()
        assert p.verification_status == VerificationStatus.pending

    def test_non_empty_patch(self):
        n = Node(label="A")
        p = GraphPatch(
            base_id="g_1", author="user", intent="add", reason="need A",
            add_nodes=[n],
        )
        assert not p.is_empty()

    def test_patch_summary(self):
        n = Node(label="A")
        p = GraphPatch(base_id="g_1", author="user", intent="add", reason="r", add_nodes=[n])
        s = p.summary()
        assert "+1N" in s
        assert "user" in s

    def test_serialization_roundtrip(self):
        n = Node(label="A")
        p = GraphPatch(
            base_id="g_1", author="agent_1", intent="extend", reason="related work",
            verification="checked source span", add_nodes=[n],
        )
        j = p.model_dump_json()
        p2 = GraphPatch.model_validate_json(j)
        assert p2.author == "agent_1"
        assert len(p2.add_nodes) == 1


class TestExtractionMeta:
    def test_defaults(self):
        m = ExtractionMeta()
        assert m.model == "deterministic"
        assert m.provider == "deterministic"
        assert m.method == "manual"

    def test_custom(self):
        m = ExtractionMeta(model="ollama:llama3.1:8b", provider="ollama", method="llm")
        assert m.model == "ollama:llama3.1:8b"
