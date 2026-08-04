"""Tests for graph operations — merge, split, extract."""

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph_operations import (
    GraphOperationError,
    extract_subgraph,
    merge_nodes,
    split_node,
)


def _prov(snippet="source text", start=0, end=11):
    return Provenance(
        document_id="doc_1", chunk_id="c_1", char_start=start, char_end=end, snippet=snippet
    )


def _make_graph(nodes=None, edges=None, project_id="p1"):
    return CogGraph(
        project_id=project_id,
        nodes=nodes or [],
        edges=edges or [],
    )


def _node(label="A", kind=NodeKind.concept, provenance=None, **kw):
    return Node(
        label=label,
        kind=kind,
        provenance=provenance or [_prov()],
        **kw,
    )


# ─── Merge ────────────────────────────────────────────────────────────────


class TestMergeNodes:
    def test_merge_two_nodes(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B text", 11, 17)])
        g = _make_graph(nodes=[n1, n2])
        new_g = merge_nodes(g, [n1.id, n2.id])
        # Two old nodes removed, one merged node added
        assert new_g.node_count() == 1
        merged = new_g.nodes[0]
        assert "A" in merged.label and "B" in merged.label
        assert "+" in merged.label
        # Provenance unioned
        assert len(merged.provenance) == 2
        # Version chain preserved
        assert new_g.parent_id == g.id

    def test_merge_preserves_external_edges(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B text", 11, 17)])
        n3 = _node("C", provenance=[_prov("C text", 17, 23)])
        e1 = Edge(src=n1.id, dst=n3.id, kind=EdgeKind.depends_on, provenance=[_prov()])
        e2 = Edge(src=n3.id, dst=n2.id, kind=EdgeKind.supports, provenance=[_prov()])
        g = _make_graph(nodes=[n1, n2, n3], edges=[e1, e2])
        new_g = merge_nodes(g, [n1.id, n2.id])
        assert new_g.node_count() == 2  # merged + C
        merged = next(n for n in new_g.nodes if "A" in n.label)
        # Both edges rewired to merged node
        assert new_g.edge_count() == 2
        for e in new_g.edges:
            assert merged.id in (e.src, e.dst)

    def test_merge_drops_internal_edges(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B text", 11, 17)])
        e_internal = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.relates_to, provenance=[_prov()])
        g = _make_graph(nodes=[n1, n2], edges=[e_internal])
        new_g = merge_nodes(g, [n1.id, n2.id])
        assert new_g.node_count() == 1
        assert new_g.edge_count() == 0  # internal edge dropped (no self-loop)

    def test_merge_confidence_averaged(self):
        n1 = _node("A", confidence=0.8)
        n2 = _node("B", confidence=0.4, provenance=[_prov("B", 11, 12)])
        g = _make_graph(nodes=[n1, n2])
        new_g = merge_nodes(g, [n1.id, n2.id])
        merged = new_g.nodes[0]
        assert merged.confidence == pytest.approx(0.6)

    def test_merge_requires_two_nodes(self):
        n1 = _node("A")
        g = _make_graph(nodes=[n1])
        with pytest.raises(GraphOperationError):
            merge_nodes(g, [n1.id])

    def test_merge_nonexistent_node(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 11, 12)])
        g = _make_graph(nodes=[n1, n2])
        with pytest.raises(GraphOperationError):
            merge_nodes(g, [n1.id, "nonexistent"])

    def test_merge_base_not_mutated(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 11, 12)])
        g = _make_graph(nodes=[n1, n2])
        merge_nodes(g, [n1.id, n2.id])
        assert g.node_count() == 2

    def test_merge_three_nodes(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 11, 12)])
        n3 = _node("C", provenance=[_prov("C", 12, 13)])
        g = _make_graph(nodes=[n1, n2, n3])
        new_g = merge_nodes(g, [n1.id, n2.id, n3.id])
        assert new_g.node_count() == 1
        merged = new_g.nodes[0]
        assert len(merged.provenance) == 3


# ─── Split ────────────────────────────────────────────────────────────────


class TestSplitNode:
    def test_split_into_two(self):
        n = _node("Foo")
        g = _make_graph(nodes=[n])
        new_g = split_node(g, n.id, count=2)
        assert new_g.node_count() == 2
        labels = [node.label for node in new_g.nodes]
        assert "Foo (1)" in labels
        assert "Foo (2)" in labels

    def test_split_distributes_edges(self):
        n = _node("Foo")
        a = _node("A", provenance=[_prov("A", 1, 2)])
        b = _node("B", provenance=[_prov("B", 2, 3)])
        e1 = Edge(src=n.id, dst=a.id, kind=EdgeKind.depends_on, provenance=[_prov()])
        e2 = Edge(src=n.id, dst=b.id, kind=EdgeKind.supports, provenance=[_prov()])
        e3 = Edge(src=a.id, dst=n.id, kind=EdgeKind.relates_to, provenance=[_prov()])
        g = _make_graph(nodes=[n, a, b], edges=[e1, e2, e3])
        new_g = split_node(g, n.id, count=2)
        # Original node removed, 2 new added, a and b remain
        assert new_g.node_count() == 4
        # Edges: 3 rewired + 1 relates_to link = 4
        assert new_g.edge_count() == 4

    def test_split_links_new_nodes(self):
        n = _node("Foo")
        g = _make_graph(nodes=[n])
        new_g = split_node(g, n.id, count=3)
        # 3 nodes, 2 relates_to links (chain)
        assert new_g.node_count() == 3
        link_edges = [e for e in new_g.edges if e.kind == EdgeKind.relates_to]
        assert len(link_edges) == 2

    def test_split_preserves_provenance(self):
        n = _node("Foo", provenance=[_prov("foo text", 0, 8)])
        g = _make_graph(nodes=[n])
        new_g = split_node(g, n.id, count=2)
        for node in new_g.nodes:
            assert len(node.provenance) == 1
            assert node.provenance[0].snippet == "foo text"

    def test_split_requires_count_ge_2(self):
        n = _node("Foo")
        g = _make_graph(nodes=[n])
        with pytest.raises(GraphOperationError):
            split_node(g, n.id, count=1)

    def test_split_nonexistent_node(self):
        g = _make_graph()
        with pytest.raises(GraphOperationError):
            split_node(g, "nonexistent", count=2)

    def test_split_base_not_mutated(self):
        n = _node("Foo")
        g = _make_graph(nodes=[n])
        split_node(g, n.id, count=2)
        assert g.node_count() == 1

    def test_split_version_chain(self):
        n = _node("Foo")
        g = _make_graph(nodes=[n])
        new_g = split_node(g, n.id, count=2)
        assert new_g.parent_id == g.id


# ─── Extract ──────────────────────────────────────────────────────────────


class TestExtractSubgraph:
    def test_extract_subset(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 1, 2)])
        n3 = _node("C", provenance=[_prov("C", 2, 3)])
        e12 = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, provenance=[_prov()])
        e23 = Edge(src=n2.id, dst=n3.id, kind=EdgeKind.supports, provenance=[_prov()])
        g = _make_graph(nodes=[n1, n2, n3], edges=[e12, e23])
        sub = extract_subgraph(g, [n1.id, n2.id])
        assert sub.node_count() == 2
        # Only the edge between selected nodes is included
        assert sub.edge_count() == 1
        assert sub.edges[0].src == n1.id
        assert sub.edges[0].dst == n2.id

    def test_extract_preserves_parent_id(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 1, 2)])
        g = _make_graph(nodes=[n1, n2])
        sub = extract_subgraph(g, [n1.id])
        assert sub.parent_id == g.id
        assert sub.id != g.id

    def test_extract_single_node(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 1, 2)])
        g = _make_graph(nodes=[n1, n2])
        sub = extract_subgraph(g, [n1.id])
        assert sub.node_count() == 1
        assert sub.edge_count() == 0

    def test_extract_requires_at_least_one_node(self):
        g = _make_graph()
        with pytest.raises(GraphOperationError):
            extract_subgraph(g, [])

    def test_extract_nonexistent_node(self):
        n1 = _node("A")
        g = _make_graph(nodes=[n1])
        with pytest.raises(GraphOperationError):
            extract_subgraph(g, [n1.id, "nonexistent"])

    def test_extract_base_not_mutated(self):
        n1 = _node("A")
        n2 = _node("B", provenance=[_prov("B", 1, 2)])
        g = _make_graph(nodes=[n1, n2])
        extract_subgraph(g, [n1.id])
        assert g.node_count() == 2

    def test_extract_copies_nodes(self):
        n1 = _node("A")
        g = _make_graph(nodes=[n1])
        sub = extract_subgraph(g, [n1.id])
        sub.nodes[0].label = "Changed"
        # Original graph node unchanged
        assert g.node_by_id(n1.id).label == "A"
