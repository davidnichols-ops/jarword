"""Tests for the GraphPatch system (TD-11)."""

import pytest
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
    VerificationStatus,
)
from jarvis_core.graph.patch import (
    PatchRejectedError,
    apply_patch,
    diff_graphs,
    validate_patch,
)


def _prov(snippet="source text", start=0, end=11):
    return Provenance(document_id="doc_1", chunk_id="c_1", char_start=start, char_end=end, snippet=snippet)


def _make_graph(nodes=None, edges=None, project_id="p1"):
    return CogGraph(
        project_id=project_id,
        nodes=nodes or [],
        edges=edges or [],
    )


class TestPatchValidation:
    def test_valid_patch(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch(
            base_id=g.id, author="user", intent="add node", reason="need A",
            verification="traced to source", add_nodes=[n],
        )
        v = validate_patch(p, g)
        assert v.valid
        assert v.reasons == []

    def test_empty_intent_rejected_by_pydantic(self):
        """Pydantic min_length=1 catches empty intent at construction."""
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        with pytest.raises(Exception):
            GraphPatch(base_id=g.id, author="user", intent="", reason="r", verification="v", add_nodes=[n])

    def test_empty_intent_rejected_by_runtime(self):
        """validate_patch also catches empty intent when bypassing Pydantic."""
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch.model_construct(base_id=g.id, author="user", intent="", reason="r", verification="v", add_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("intent" in r for r in v.reasons)

    def test_empty_reason_rejected_by_pydantic(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        with pytest.raises(Exception):
            GraphPatch(base_id=g.id, author="user", intent="i", reason="", verification="v", add_nodes=[n])

    def test_empty_reason_rejected_by_runtime(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch.model_construct(base_id=g.id, author="user", intent="i", reason="", verification="v", add_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("reason" in r for r in v.reasons)

    def test_empty_verification_rejected(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="", add_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("verification" in r for r in v.reasons)

    def test_node_without_provenance_rejected(self):
        g = _make_graph()
        n = Node(label="A")  # no provenance
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="v", add_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("provenance" in r for r in v.reasons)

    def test_edge_without_provenance_rejected(self):
        g = _make_graph()
        n1 = Node(label="A")
        n2 = Node(label="B")
        g2 = _make_graph(nodes=[n1, n2])
        e = Edge(src=n1.id, dst=n2.id)  # no provenance
        p = GraphPatch(base_id=g2.id, author="user", intent="i", reason="r", verification="v", add_edges=[e])
        v = validate_patch(p, g2)
        assert not v.valid
        assert any("provenance" in r for r in v.reasons)

    def test_edge_to_nonexistent_node_rejected(self):
        g = _make_graph()
        e = Edge(src="n_1", dst="n_2", kind=EdgeKind.depends_on, provenance=[_prov()])
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="v", add_edges=[e])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("src" in r or "dst" in r for r in v.reasons)

    def test_wrong_base_id_rejected(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch(base_id="wrong_id", author="user", intent="i", reason="r", verification="v", add_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("base_id" in r for r in v.reasons)

    def test_update_nonexistent_node_rejected(self):
        g = _make_graph()
        n = Node(label="A")  # doesn't exist in base
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="v", update_nodes=[n])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("update" in r.lower() for r in v.reasons)

    def test_remove_nonexistent_node_rejected(self):
        g = _make_graph()
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="v", remove_node_ids=["nonexistent"])
        v = validate_patch(p, g)
        assert not v.valid
        assert any("remove" in r.lower() for r in v.reasons)


class TestPatchApply:
    def test_add_node(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch(base_id=g.id, author="user", intent="add", reason="need A", verification="ok", add_nodes=[n])
        new_g, record = apply_patch(g, p)
        assert new_g.node_count() == 1
        assert new_g.parent_id == g.id
        assert record.accepted
        assert p.verification_status == VerificationStatus.auto

    def test_add_edge(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov(snippet="B text", start=11, end=17)])
        g = _make_graph(nodes=[n1, n2])
        e = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, provenance=[_prov()])
        p = GraphPatch(base_id=g.id, author="user", intent="connect", reason="A depends on B", verification="ok", add_edges=[e])
        new_g, record = apply_patch(g, p)
        assert new_g.edge_count() == 1
        assert record.accepted

    def test_remove_node(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov()])
        e = Edge(src=n1.id, dst=n2.id, kind=EdgeKind.depends_on, provenance=[_prov()])
        g = _make_graph(nodes=[n1, n2], edges=[e])
        p = GraphPatch(base_id=g.id, author="user", intent="remove", reason="A is wrong", verification="checked", remove_node_ids=[n1.id])
        new_g, _ = apply_patch(g, p)
        assert new_g.node_count() == 1
        assert new_g.edge_count() == 0  # edge orphaned by node removal

    def test_remove_edge(self):
        n1 = Node(label="A", provenance=[_prov()])
        n2 = Node(label="B", provenance=[_prov()])
        e = Edge(src=n1.id, dst=n2.id, provenance=[_prov()])
        g = _make_graph(nodes=[n1, n2], edges=[e])
        p = GraphPatch(base_id=g.id, author="user", intent="remove edge", reason="wrong", verification="ok", remove_edge_ids=[e.id])
        new_g, _ = apply_patch(g, p)
        assert new_g.edge_count() == 0
        assert new_g.node_count() == 2

    def test_update_node(self):
        n = Node(label="A", kind=NodeKind.concept, provenance=[_prov()])
        g = _make_graph(nodes=[n])
        updated = n.model_copy(update={"label": "A_renamed", "kind": NodeKind.tool})
        p = GraphPatch(base_id=g.id, author="user", intent="rename", reason="better label", verification="ok", update_nodes=[updated])
        new_g, _ = apply_patch(g, p)
        assert new_g.node_by_id(n.id).label == "A_renamed"
        assert new_g.node_by_id(n.id).kind == NodeKind.tool

    def test_base_not_mutated(self):
        g = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        p = GraphPatch(base_id=g.id, author="user", intent="add", reason="r", verification="v", add_nodes=[n])
        apply_patch(g, p)
        assert g.node_count() == 0  # base unchanged

    def test_version_chain(self):
        g = _make_graph()
        n1 = Node(label="A", provenance=[_prov()])
        p1 = GraphPatch(base_id=g.id, author="user", intent="add A", reason="r", verification="v", add_nodes=[n1])
        g2, _ = apply_patch(g, p1)
        assert g2.parent_id == g.id

        n2 = Node(label="B", provenance=[_prov()])
        p2 = GraphPatch(base_id=g2.id, author="user", intent="add B", reason="r", verification="v", add_nodes=[n2])
        g3, _ = apply_patch(g2, p2)
        assert g3.parent_id == g2.id
        assert g3.node_count() == 2

    def test_rejected_patch_raises(self):
        g = _make_graph()
        n = Node(label="A")  # no provenance
        p = GraphPatch(base_id=g.id, author="user", intent="i", reason="r", verification="v", add_nodes=[n])
        with pytest.raises(PatchRejectedError) as exc_info:
            apply_patch(g, p)
        assert "provenance" in str(exc_info.value).lower()


class TestDiffGraphs:
    def test_diff_added_node(self):
        g1 = _make_graph()
        n = Node(label="A", provenance=[_prov()])
        g2 = _make_graph(nodes=[n])
        d = diff_graphs(g1, g2)
        assert len(d["added_nodes"]) == 1
        assert len(d["removed_nodes"]) == 0

    def test_diff_removed_node(self):
        n = Node(label="A", provenance=[_prov()])
        g1 = _make_graph(nodes=[n])
        g2 = _make_graph()
        d = diff_graphs(g1, g2)
        assert len(d["removed_nodes"]) == 1
        assert len(d["added_nodes"]) == 0

    def test_diff_updated_node(self):
        n = Node(label="A", provenance=[_prov()])
        g1 = _make_graph(nodes=[n])
        n2 = n.model_copy(update={"label": "A2"})
        g2 = _make_graph(nodes=[n2])
        d = diff_graphs(g1, g2)
        assert len(d["updated_nodes"]) == 1
