"""Tests for the table of contents module."""

from __future__ import annotations

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.table_of_contents import (
    filter_toc_by_kind,
    generate_toc,
    generate_toc_flat,
    toc_to_dict,
)


def _make_node(
    label: str,
    kind: NodeKind = NodeKind.concept,
    char_start: int = 0,
    doc_id: str = "doc1",
) -> Node:
    prov = Provenance(
        document_id=doc_id,
        chunk_id="c1",
        char_start=char_start,
        char_end=char_start + 10,
        snippet=label,
    )
    return Node(label=label, kind=kind, provenance=[prov])


def _make_part_of(src: str, dst: str) -> Edge:
    return Edge(src=src, dst=dst, kind=EdgeKind.part_of)


def _make_graph(nodes=None, edges=None) -> CogGraph:
    """Create a CogGraph with required project_id."""
    return CogGraph(project_id="proj1", nodes=nodes or [], edges=edges or [])


def test_generate_toc_empty_graph():
    graph = _make_graph()
    entries = generate_toc(graph)
    assert entries == []


def test_generate_toc_single_root():
    n1 = _make_node("Root", NodeKind.topic, 0)
    graph = _make_graph(nodes=[n1])
    entries = generate_toc(graph)
    assert len(entries) == 1
    assert entries[0].label == "Root"
    assert entries[0].level == 0
    assert entries[0].kind == "topic"


def test_generate_toc_hierarchy():
    n1 = _make_node("Root", NodeKind.topic, 0)
    n2 = _make_node("Child A", NodeKind.concept, 10)
    n3 = _make_node("Child B", NodeKind.concept, 20)
    e1 = _make_part_of(n2.id, n1.id)
    e2 = _make_part_of(n3.id, n1.id)
    graph = _make_graph(nodes=[n1, n2, n3], edges=[e1, e2])

    entries = generate_toc(graph)
    assert len(entries) == 1
    assert entries[0].label == "Root"
    assert len(entries[0].children) == 2
    assert entries[0].children[0].label == "Child A"
    assert entries[0].children[0].level == 1
    assert entries[0].children[1].label == "Child B"


def test_generate_toc_multiple_roots():
    n1 = _make_node("Root A", NodeKind.topic, 0)
    n2 = _make_node("Root B", NodeKind.topic, 50)
    graph = _make_graph(nodes=[n1, n2])
    entries = generate_toc(graph)
    assert len(entries) == 2
    assert entries[0].label == "Root A"
    assert entries[1].label == "Root B"


def test_generate_toc_deep_nesting():
    n1 = _make_node("L0", NodeKind.topic, 0)
    n2 = _make_node("L1", NodeKind.topic, 10)
    n3 = _make_node("L2", NodeKind.concept, 20)
    e1 = _make_part_of(n2.id, n1.id)
    e2 = _make_part_of(n3.id, n2.id)
    graph = _make_graph(nodes=[n1, n2, n3], edges=[e1, e2])

    entries = generate_toc(graph)
    assert len(entries) == 1
    assert entries[0].level == 0
    assert entries[0].children[0].level == 1
    assert entries[0].children[0].children[0].level == 2


def test_generate_toc_with_provenance():
    n1 = _make_node("Node", NodeKind.topic, 42)
    graph = _make_graph(nodes=[n1])
    entries = generate_toc(graph)
    assert entries[0].char_start == 42
    assert entries[0].char_end == 52
    assert entries[0].document_id == "doc1"


def test_generate_toc_no_provenance():
    n1 = Node(label="No Prov", kind=NodeKind.topic)
    graph = _make_graph(nodes=[n1])
    entries = generate_toc(graph)
    assert entries[0].char_start is None
    assert entries[0].char_end is None
    assert entries[0].document_id is None


def test_generate_toc_flat():
    n1 = _make_node("B", NodeKind.topic, 20)
    n2 = _make_node("A", NodeKind.topic, 0)
    n3 = _make_node("C", NodeKind.topic, 40)
    graph = _make_graph(nodes=[n1, n2, n3])

    entries = generate_toc_flat(graph)
    assert len(entries) == 3
    assert entries[0].label == "A"
    assert entries[1].label == "B"
    assert entries[2].label == "C"


def test_toc_to_dict():
    n1 = _make_node("Root", NodeKind.topic, 0)
    n2 = _make_node("Child", NodeKind.concept, 10)
    e1 = _make_part_of(n2.id, n1.id)
    graph = _make_graph(nodes=[n1, n2], edges=[e1])

    entries = generate_toc(graph)
    d = toc_to_dict(entries)
    assert "entries" in d
    assert len(d["entries"]) == 1
    assert d["entries"][0]["label"] == "Root"
    assert len(d["entries"][0]["children"]) == 1
    assert d["entries"][0]["children"][0]["label"] == "Child"


def test_filter_toc_by_kind():
    n1 = _make_node("Topic", NodeKind.topic, 0)
    n2 = _make_node("Concept", NodeKind.concept, 10)
    n3 = _make_node("Claim", NodeKind.claim, 20)
    e1 = _make_part_of(n2.id, n1.id)
    e2 = _make_part_of(n3.id, n1.id)
    graph = _make_graph(nodes=[n1, n2, n3], edges=[e1, e2])

    entries = generate_toc(graph)
    filtered = filter_toc_by_kind(entries, {"topic"})
    assert len(filtered) == 1
    assert filtered[0].kind == "topic"
    # Children that don't match are filtered out, but the parent stays
    assert len(filtered[0].children) == 0


def test_filter_toc_preserves_children_with_matches():
    n1 = _make_node("Topic", NodeKind.topic, 0)
    n2 = _make_node("Concept", NodeKind.concept, 10)
    n3 = _make_node("Claim", NodeKind.claim, 20)
    e1 = _make_part_of(n2.id, n1.id)
    e2 = _make_part_of(n3.id, n1.id)
    graph = _make_graph(nodes=[n1, n2, n3], edges=[e1, e2])

    entries = generate_toc(graph)
    filtered = filter_toc_by_kind(entries, {"claim"})
    # Topic stays because it has a matching child
    assert len(filtered) == 1
    assert filtered[0].kind == "topic"
    assert len(filtered[0].children) == 1
    assert filtered[0].children[0].kind == "claim"


def test_toc_entry_to_dict():
    from jarword_core.table_of_contents import TOCEntry

    entry = TOCEntry(
        node_id="n1",
        label="Test",
        kind="topic",
        level=0,
        char_start=10,
        char_end=20,
        document_id="doc1",
    )
    d = entry.to_dict()
    assert d["node_id"] == "n1"
    assert d["label"] == "Test"
    assert d["kind"] == "topic"
    assert d["level"] == 0
    assert d["char_start"] == 10
    assert d["char_end"] == 20
    assert d["document_id"] == "doc1"
    assert d["children"] == []


def test_toc_circular_reference_safe():
    """Ensure circular part_of edges don't cause infinite recursion."""
    n1 = _make_node("A", NodeKind.topic, 0)
    n2 = _make_node("B", NodeKind.topic, 10)
    e1 = _make_part_of(n2.id, n1.id)
    e2 = _make_part_of(n1.id, n2.id)  # circular!
    graph = _make_graph(nodes=[n1, n2], edges=[e1, e2])

    entries = generate_toc(graph)
    # With a pure cycle, both nodes are children of each other → no roots.
    # The important thing is it doesn't hang.
    assert isinstance(entries, list)
