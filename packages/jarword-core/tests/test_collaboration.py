"""Tests for the Yjs real-time collaboration integration (task #561)."""

from __future__ import annotations

import pytest
from jarword_core.collaboration import (
    OP_EDGE_ADDED,
    OP_EDGE_REMOVED,
    OP_NODE_ADDED,
    OP_NODE_REMOVED,
    OP_NODE_UPDATED,
    CollaborationManager,
    CollaborationSession,
    GraphSyncProtocol,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
)

# ─── fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def graph() -> CogGraph:
    return CogGraph(project_id="proj_1")


@pytest.fixture
def protocol(graph: CogGraph) -> GraphSyncProtocol:
    return GraphSyncProtocol(graph)


@pytest.fixture
def manager() -> CollaborationManager:
    return CollaborationManager()


def _node_dict(**overrides) -> dict:
    base = {"label": "Concept A", "kind": "concept", "content": "a concept"}
    base.update(overrides)
    return base


def _edge_dict(src: str, dst: str, **overrides) -> dict:
    base = {"src": src, "dst": dst, "kind": "relates_to"}
    base.update(overrides)
    return base


# ─── CollaborationSession ────────────────────────────────────────────────


class TestCollaborationSession:
    def test_default_init_generates_session_id(self):
        s = CollaborationSession(project_id="p1")
        assert s.session_id.startswith("sess_")
        assert s.project_id == "p1"
        assert s.participants == []
        assert "nodes" in s.document_state
        assert s.is_closed is False

    def test_add_participant(self):
        s = CollaborationSession(project_id="p1")
        s.add_participant("alice")
        assert "alice" in s.participants

    def test_add_participant_idempotent(self):
        s = CollaborationSession(project_id="p1")
        s.add_participant("alice")
        s.add_participant("alice")
        assert s.participants.count("alice") == 1

    def test_remove_participant_present(self):
        s = CollaborationSession(project_id="p1")
        s.add_participant("alice")
        assert s.remove_participant("alice") is True
        assert s.participants == []

    def test_remove_participant_absent(self):
        s = CollaborationSession(project_id="p1")
        assert s.remove_participant("ghost") is False

    def test_apply_update_stores_bytes(self):
        s = CollaborationSession(project_id="p1")
        s.apply_update(b"\x01\x02\x03", "alice")
        assert s.update_count == 1
        assert s.get_update() == b"\x01\x02\x03"

    def test_apply_update_multiple_concatenated(self):
        s = CollaborationSession(project_id="p1")
        s.apply_update(b"\x01", "alice")
        s.apply_update(b"\x02", "bob")
        assert s.update_count == 2
        assert s.get_update() == b"\x01\x02"

    def test_apply_update_rejects_non_bytes(self):
        s = CollaborationSession(project_id="p1")
        with pytest.raises(TypeError):
            s.apply_update("not bytes", "alice")  # type: ignore[arg-type]

    def test_get_state_vector_placeholder(self):
        s = CollaborationSession(project_id="p1")
        assert s.get_state_vector() == b""

    def test_get_update_since_placeholder(self):
        s = CollaborationSession(project_id="p1")
        s.apply_update(b"\xaa", "alice")
        # placeholder ignores `since` and returns all updates
        assert s.get_update(since=b"\x00") == b"\xaa"

    def test_to_dict_serializes_state(self):
        s = CollaborationSession(
            project_id="p1", participants=["alice", "bob"],
        )
        s.apply_update(b"\x01", "alice")
        d = s.to_dict()
        assert d["session_id"] == s.session_id
        assert d["project_id"] == "p1"
        assert d["participants"] == ["alice", "bob"]
        assert d["update_count"] == 1
        assert d["closed"] is False
        assert isinstance(d["document_state"], dict)

    def test_close_marks_session_closed(self):
        s = CollaborationSession(project_id="p1")
        s.close()
        assert s.is_closed is True


# ─── CollaborationManager ────────────────────────────────────────────────


class TestCollaborationManager:
    def test_create_session(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        assert s.project_id == "proj_1"
        assert manager.get_session(s.session_id) is s

    def test_get_session_missing(self, manager: CollaborationManager):
        assert manager.get_session("nope") is None

    def test_list_sessions_filters_by_project(self, manager: CollaborationManager):
        a = manager.create_session("proj_a")
        b = manager.create_session("proj_a")
        manager.create_session("proj_b")
        ids = {s.session_id for s in manager.list_sessions("proj_a")}
        assert ids == {a.session_id, b.session_id}

    def test_list_sessions_excludes_closed(self, manager: CollaborationManager):
        s = manager.create_session("proj_a")
        manager.close_session(s.session_id)
        assert manager.list_sessions("proj_a") == []

    def test_close_session(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        assert manager.close_session(s.session_id) is True
        assert s.is_closed is True

    def test_close_session_already_closed(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        manager.close_session(s.session_id)
        assert manager.close_session(s.session_id) is False

    def test_close_session_missing(self, manager: CollaborationManager):
        assert manager.close_session("nope") is False

    def test_add_participant(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        assert manager.add_participant(s.session_id, "alice") is True
        assert "alice" in manager.get_session(s.session_id).participants

    def test_add_participant_missing_session(self, manager: CollaborationManager):
        assert manager.add_participant("nope", "alice") is False

    def test_add_participant_closed_session(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        manager.close_session(s.session_id)
        assert manager.add_participant(s.session_id, "alice") is False

    def test_remove_participant(self, manager: CollaborationManager):
        s = manager.create_session("proj_1")
        manager.add_participant(s.session_id, "alice")
        assert manager.remove_participant(s.session_id, "alice") is True
        assert manager.get_session(s.session_id).participants == []

    def test_remove_participant_missing_session(self, manager: CollaborationManager):
        assert manager.remove_participant("nope", "alice") is False


# ─── GraphSyncProtocol: doc change -> GraphPatch ─────────────────────────


class TestDocChangeToPatch:
    def test_node_added(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_NODE_ADDED,
            "author": "user",
            "intent": "add concept",
            "reason": "new idea",
            "verification": "manual",
            "node": _node_dict(),
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch is not None
        assert len(patch.add_nodes) == 1
        assert patch.add_nodes[0].label == "Concept A"
        assert patch.add_nodes[0].kind == NodeKind.concept
        assert patch.author == "user"
        assert patch.intent == "add concept"

    def test_node_removed(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_NODE_REMOVED,
            "author": "user",
            "intent": "remove",
            "reason": "duplicate",
            "node_id": "n_abc",
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch is not None
        assert patch.remove_node_ids == ["n_abc"]

    def test_node_updated(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_NODE_UPDATED,
            "author": "user",
            "intent": "update",
            "reason": "typo",
            "node": _node_dict(id="n_1", label="Updated"),
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch is not None
        assert len(patch.update_nodes) == 1
        assert patch.update_nodes[0].label == "Updated"

    def test_edge_added(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_EDGE_ADDED,
            "author": "agent",
            "intent": "link",
            "reason": "dependency",
            "edge": _edge_dict("n_1", "n_2", kind="depends_on"),
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch is not None
        assert len(patch.add_edges) == 1
        assert patch.add_edges[0].kind == EdgeKind.depends_on
        assert patch.add_edges[0].src == "n_1"

    def test_edge_removed(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_EDGE_REMOVED,
            "author": "user",
            "intent": "unlink",
            "reason": "wrong",
            "edge_id": "e_1",
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch is not None
        assert patch.remove_edge_ids == ["e_1"]

    def test_unknown_op_returns_none(self, protocol: GraphSyncProtocol):
        change = {"op": "frobnicate", "intent": "x", "reason": "y"}
        assert protocol.doc_change_to_patch(change) is None

    def test_missing_intent_returns_none(self, protocol: GraphSyncProtocol):
        change = {"op": OP_NODE_ADDED, "reason": "y", "node": _node_dict()}
        assert protocol.doc_change_to_patch(change) is None

    def test_missing_reason_returns_none(self, protocol: GraphSyncProtocol):
        change = {"op": OP_NODE_ADDED, "intent": "x", "node": _node_dict()}
        assert protocol.doc_change_to_patch(change) is None

    def test_node_added_missing_node_data_returns_none(self, protocol: GraphSyncProtocol):
        change = {"op": OP_NODE_ADDED, "intent": "x", "reason": "y"}
        assert protocol.doc_change_to_patch(change) is None

    def test_node_removed_missing_id_returns_none(self, protocol: GraphSyncProtocol):
        change = {"op": OP_NODE_REMOVED, "intent": "x", "reason": "y"}
        assert protocol.doc_change_to_patch(change) is None

    def test_patch_uses_graph_id_as_default_base(self, protocol: GraphSyncProtocol):
        change = {
            "op": OP_NODE_ADDED,
            "intent": "x",
            "reason": "y",
            "node": _node_dict(),
        }
        patch = protocol.doc_change_to_patch(change)
        assert patch.base_id == protocol.graph.id


# ─── GraphSyncProtocol: GraphPatch -> doc update ─────────────────────────


class TestGraphChangeToDocUpdate:
    def test_round_trip_node_added(self, protocol: GraphSyncProtocol):
        node = Node(label="X", kind=NodeKind.concept)
        patch = GraphPatch(
            base_id=protocol.graph.id,
            author="user",
            intent="add",
            reason="new",
            add_nodes=[node],
        )
        update = protocol.graph_change_to_doc_update(patch)
        assert update["author"] == "user"
        assert len(update["changes"]) == 1
        assert update["changes"][0]["op"] == OP_NODE_ADDED
        assert update["changes"][0]["node"]["label"] == "X"

    def test_round_trip_node_removed(self, protocol: GraphSyncProtocol):
        patch = GraphPatch(
            base_id=protocol.graph.id,
            author="user",
            intent="rm",
            reason="dup",
            remove_node_ids=["n_1"],
        )
        update = protocol.graph_change_to_doc_update(patch)
        assert update["changes"][0] == {"op": OP_NODE_REMOVED, "node_id": "n_1"}

    def test_round_trip_edge_added_and_removed(self, protocol: GraphSyncProtocol):
        edge = Edge(src="n_1", dst="n_2", kind=EdgeKind.depends_on)
        patch = GraphPatch(
            base_id=protocol.graph.id,
            author="user",
            intent="edges",
            reason="link",
            add_edges=[edge],
            remove_edge_ids=["e_9"],
        )
        update = protocol.graph_change_to_doc_update(patch)
        ops = [c["op"] for c in update["changes"]]
        assert OP_EDGE_ADDED in ops
        assert OP_EDGE_REMOVED in ops

    def test_empty_patch_yields_no_changes(self, protocol: GraphSyncProtocol):
        patch = GraphPatch(
            base_id=protocol.graph.id, author="u", intent="i", reason="r",
        )
        update = protocol.graph_change_to_doc_update(patch)
        assert update["changes"] == []
        assert update["patch_id"] == patch.patch_id

    def test_node_updated_in_doc_update(self, protocol: GraphSyncProtocol):
        node = Node(id="n_1", label="Updated", kind=NodeKind.claim)
        patch = GraphPatch(
            base_id=protocol.graph.id,
            author="user",
            intent="update",
            reason="fix",
            update_nodes=[node],
        )
        update = protocol.graph_change_to_doc_update(patch)
        assert update["changes"][0]["op"] == OP_NODE_UPDATED
        assert update["changes"][0]["node"]["id"] == "n_1"
