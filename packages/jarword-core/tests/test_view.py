"""Tests for the NetworkX GraphView."""

from jarword_core.graph.models import CogGraph, Edge, EdgeKind, Node, NodeKind, Provenance
from jarword_core.graph.view import GraphView


def _prov(s="text", start=0, end=4):
    return Provenance(document_id="d", chunk_id="c", char_start=start, char_end=end, snippet=s)


def _make_graph():
    n1 = Node(label="A", kind=NodeKind.concept, provenance=[_prov()])
    n2 = Node(label="B", kind=NodeKind.tool, provenance=[_prov()])
    n3 = Node(label="C", kind=NodeKind.tool, provenance=[_prov()])
    n4 = Node(label="D", kind=NodeKind.concept, provenance=[_prov()])
    e1 = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, provenance=[_prov()])
    e2 = Edge(src=n2.id, dst=n3.id, kind=EdgeKind.depends_on, provenance=[_prov()])
    e3 = Edge(src=n1.id, dst=n4.id, kind=EdgeKind.relates_to, provenance=[_prov()])
    return CogGraph(project_id="p", nodes=[n1, n2, n3, n4], edges=[e1, e2, e3]), n1, n2, n3, n4


class TestGraphViewBasic:
    def test_build(self):
        g, *_ = _make_graph()
        view = GraphView(g)
        assert view.nx.number_of_nodes() == 4
        assert view.nx.number_of_edges() == 3

    def test_node_lookup(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        node = view.node(n1.id)
        assert node is not None
        assert node.label == "A"

    def test_nonexistent_node(self):
        g, *_ = _make_graph()
        view = GraphView(g)
        assert view.node("nonexistent") is None

    def test_successors(self):
        g, n1, n2, n4, *_ = _make_graph()
        view = GraphView(g)
        succ = view.successors(n1.id)
        labels = {n.label for n in succ}
        assert labels == {"B", "D"}

    def test_predecessors(self):
        g, n1, n2, *_ = _make_graph()
        view = GraphView(g)
        pred = view.predecessors(n2.id)
        assert len(pred) == 1
        assert pred[0].label == "A"


class TestGraphViewQueries:
    def test_neighbors(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        neighbors = view.neighbors(n1.id)
        labels = {n.label for n in neighbors}
        assert labels == {"B", "D"}

    def test_descendants(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        desc = view.descendants(n1.id)
        labels = {n.label for n in desc}
        assert labels == {"B", "C", "D"}

    def test_ancestors(self):
        g, _, _, n3, _ = _make_graph()
        view = GraphView(g)
        anc = view.ancestors(n3.id)
        labels = {n.label for n in anc}
        assert labels == {"A", "B"}

    def test_depends_on(self):
        g, n1, n2, *_ = _make_graph()
        view = GraphView(g)
        deps = view.depends_on(n1.id)
        assert len(deps) == 1
        assert deps[0].label == "B"

    def test_what_depends_on(self):
        g, _, n2, *_ = _make_graph()
        view = GraphView(g)
        dependents = view.what_depends_on(n2.id)
        assert len(dependents) == 1
        assert dependents[0].label == "A"

    def test_neighborhood(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        sub = view.neighborhood(n1.id, radius=1)
        assert sub.number_of_nodes() == 3  # A, B, D

    def test_neighborhood_radius_2(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        sub = view.neighborhood(n1.id, radius=2)
        assert sub.number_of_nodes() == 4  # A, B, C, D


class TestGraphViewAlgorithms:
    def test_shortest_path(self):
        g, n1, _, n3, _ = _make_graph()
        view = GraphView(g)
        path = view.shortest_path(n1.id, n3.id)
        assert path is not None
        assert path[0] == n1.id
        assert path[-1] == n3.id
        assert len(path) == 3  # A -> B -> C

    def test_no_path(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov()])
        g = CogGraph(project_id="p", nodes=[n1, n2])  # no edges
        view = GraphView(g)
        assert view.shortest_path(n1.id, n2.id) is None

    def test_is_dag(self):
        g, *_ = _make_graph()
        view = GraphView(g)
        assert view.is_dag()

    def test_not_dag(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov()])
        e1 = Edge(src=n1.id, dst=n2.id, provenance=[_prov()])
        e2 = Edge(src=n2.id, dst=n1.id, provenance=[_prov()])  # cycle
        g = CogGraph(project_id="p", nodes=[n1, n2], edges=[e1, e2])
        view = GraphView(g)
        assert not view.is_dag()

    def test_topological_sort(self):
        g, n1, n2, n3, n4 = _make_graph()
        view = GraphView(g)
        order = view.topological_sort()
        assert order[0] == n1.id  # A has no dependencies

    def test_connected_components(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov()])
        n3 = Node(label="C", provenance=[_prov()])
        n4 = Node(label="D", provenance=[_prov()])
        e1 = Edge(src=n1.id, dst=n2.id, provenance=[_prov()])
        e2 = Edge(src=n3.id, dst=n4.id, provenance=[_prov()])
        g = CogGraph(project_id="p", nodes=[n1, n2, n3, n4], edges=[e1, e2])
        view = GraphView(g)
        comps = view.connected_components()
        assert len(comps) == 2

    def test_centrality(self):
        g, n1, *_ = _make_graph()
        view = GraphView(g)
        cent = view.centrality()
        assert n1.id in cent
        assert cent[n1.id] > 0  # A has edges

    def test_stats(self):
        g, *_ = _make_graph()
        view = GraphView(g)
        stats = view.stats()
        assert stats["node_count"] == 4
        assert stats["edge_count"] == 3
        assert stats["is_dag"] is True
        assert stats["components"] == 1
