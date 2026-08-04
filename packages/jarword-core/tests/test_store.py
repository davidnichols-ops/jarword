"""Tests for SQLite GraphStore."""


import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.store import GraphStore


@pytest.fixture
def store(tmp_path):
    s = GraphStore(tmp_path / "test.sqlite")
    yield s
    s.close()


def _make_graph(project_id="proj_1"):
    n1 = Node(label="YOLO11", kind=NodeKind.tool, content="Object detection model", confidence=0.9)
    n1.add_provenance(Provenance(document_id="doc_1", chunk_id="c_1", char_start=0, char_end=10, snippet="uses YOLO11"))
    n2 = Node(label="CoreML", kind=NodeKind.tool, content="Apple inference framework", confidence=0.85)
    n2.add_provenance(Provenance(document_id="doc_1", chunk_id="c_2", char_start=20, char_end=30, snippet="exported to CoreML"))
    e = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, confidence=0.8)
    e.add_provenance(Provenance(document_id="doc_1", chunk_id="c_1", char_start=0, char_end=10, snippet="uses YOLO11"))
    return CogGraph(project_id=project_id, nodes=[n1, n2], edges=[e], document_ids=["doc_1"])


class TestStoreProjects:
    def test_create_and_get_project(self, store):
        store.create_project("proj_1", "Test Project", "/tmp/test", {"key": "val"})
        p = store.get_project("proj_1")
        assert p is not None
        assert p["name"] == "Test Project"
        assert p["path"] == "/tmp/test"

    def test_list_projects(self, store):
        store.create_project("p1", "One", "/a")
        store.create_project("p2", "Two", "/b")
        projects = store.list_projects()
        assert len(projects) == 2

    def test_get_nonexistent_project(self, store):
        assert store.get_project("nonexistent") is None


class TestStoreDocuments:
    def test_save_and_get_document(self, store):
        store.create_project("p1", "Test", "/tmp")
        store.save_document("doc_1", "p1", "test.md", "md", "Hello world", [{"id": "c1", "start": 0, "end": 5}])
        doc = store.get_document("doc_1")
        assert doc is not None
        assert doc["filename"] == "test.md"
        assert doc["content"] == "Hello world"
        assert len(doc["chunks"]) == 1

    def test_list_documents(self, store):
        store.create_project("p1", "Test", "/tmp")
        store.save_document("d1", "p1", "a.txt", "txt", "A", [])
        store.save_document("d2", "p1", "b.txt", "txt", "B", [])
        docs = store.list_documents("p1")
        assert len(docs) == 2

    def test_search_documents(self, store):
        store.create_project("p1", "Test", "/tmp")
        store.save_document("d1", "p1", "a.txt", "txt", "YOLO11 object detection", [])
        results = store.search_documents("YOLO11")
        assert len(results) >= 1
        assert results[0]["filename"] == "a.txt"


class TestStoreGraphs:
    def test_save_and_load_graph(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        loaded = store.load_graph(g.id)
        assert loaded is not None
        assert loaded.node_count() == 2
        assert loaded.edge_count() == 1
        assert loaded.nodes[0].label == "YOLO11"
        assert loaded.nodes[0].kind == NodeKind.tool
        assert loaded.nodes[0].confidence == 0.9
        assert len(loaded.nodes[0].provenance) == 1
        assert loaded.edges[0].kind == EdgeKind.depends_on

    def test_load_head_graph(self, store):
        store.create_project("p1", "Test", "/tmp")
        g1 = _make_graph("p1")
        store.save_graph(g1)
        g2 = _make_graph("p1")
        store.save_graph(g2)
        head = store.load_head_graph("p1")
        assert head is not None
        assert head.id == g2.id

    def test_load_nonexistent_graph(self, store):
        store.create_project("p1", "Test", "/tmp")
        assert store.load_graph("nonexistent") is None

    def test_list_graphs(self, store):
        store.create_project("p1", "Test", "/tmp")
        g1 = _make_graph("p1")
        store.save_graph(g1)
        g2 = _make_graph("p1")
        store.save_graph(g2)
        graphs = store.list_graphs("p1")
        assert len(graphs) == 2

    def test_graph_roundtrip_preserves_meta(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        g.meta = ExtractionMeta(model="ollama:llama3.1:8b", provider="ollama", method="llm")
        store.save_graph(g)
        loaded = store.load_graph(g.id)
        assert loaded.meta.model == "ollama:llama3.1:8b"
        assert loaded.meta.provider == "ollama"

    def test_graph_roundtrip_preserves_attributes(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        g.nodes[0].attributes = {"custom": "value", "number": 42}
        store.save_graph(g)
        loaded = store.load_graph(g.id)
        assert loaded.nodes[0].attributes["custom"] == "value"
        assert loaded.nodes[0].attributes["number"] == 42


class TestStoreQueries:
    def test_query_nodes_by_kind(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        nodes = store.query_nodes(g.id, kind="tool")
        assert len(nodes) == 2
        assert all(n.kind == NodeKind.tool for n in nodes)

    def test_query_nodes_by_label(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        nodes = store.query_nodes(g.id, label_contains="YOLO")
        assert len(nodes) == 1
        assert nodes[0].label == "YOLO11"

    def test_query_nodes_min_confidence(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        nodes = store.query_nodes(g.id, min_confidence=0.88)
        assert len(nodes) == 1
        assert nodes[0].label == "YOLO11"

    def test_search_nodes_fts(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        results = store.search_nodes("YOLO11")
        assert len(results) >= 1
        assert results[0]["label"] == "YOLO11"

    def test_search_nodes_provenance(self, store):
        store.create_project("p1", "Test", "/tmp")
        g = _make_graph("p1")
        store.save_graph(g)
        results = store.search_nodes("CoreML")
        assert len(results) >= 1
