"""Real-time collaboration — Yjs bridge for Jarword.

This module provides the backend collaboration primitives that mirror the
Yjs document model on the frontend. Because we cannot run a real Yjs CRDT
server in pure Python (without the optional ``y-py`` native binding), the
``CollaborationSession`` stores raw Yjs update bytes opaque and tracks
participant membership + a serializable document-state dict that the
frontend can hydrate a ``Y.Doc`` from.

The ``GraphSyncProtocol`` bridges the two worlds: it converts document
change dicts (emitted by the frontend's y-prosemirror observer) into
``GraphPatch`` objects (the only mutation path — TD-11), and converts
``GraphPatch`` objects back into document update dicts that the frontend
can apply to its shared ``Y.Doc``.

See: task #561.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
)


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _uid(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


# ─── CollaborationSession ────────────────────────────────────────────────


class CollaborationSession:
    """A single real-time editing session backed by a (logical) Yjs document.

    The session is the server-side authority for participant membership and
    the opaque Yjs update log. ``document_state`` is a serializable dict
    representation of the shared document — the frontend hydrates a
    ``Y.Doc`` from it on join and emits update bytes back via
    ``apply_update``.
    """

    def __init__(
        self,
        session_id: str | None = None,
        project_id: str = "",
        participants: list[str] | None = None,
        document_state: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        self.session_id: str = session_id or _uid("sess_")
        self.project_id: str = project_id
        self.participants: list[str] = list(participants) if participants else []
        self.document_state: dict[str, Any] = document_state or {
            "nodes": {},
            "edges": {},
            "metadata": {},
        }
        self.created_at: str = created_at or _utcnow()
        # Opaque log of Yjs update bytes, tagged with the originating
        # participant. We cannot decode these without y-py, but we keep
        # them so a late-joining participant can request a replay.
        self._updates: list[tuple[bytes, str]] = []
        self._closed: bool = False

    # ── participants ──────────────────────────────────────────────────

    def add_participant(self, participant_id: str) -> None:
        """Add a participant to the session (idempotent)."""
        if participant_id not in self.participants:
            self.participants.append(participant_id)

    def remove_participant(self, participant_id: str) -> bool:
        """Remove a participant. Returns True if the participant was present."""
        if participant_id in self.participants:
            self.participants.remove(participant_id)
            return True
        return False

    @property
    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        self._closed = True

    # ── Yjs update log ────────────────────────────────────────────────

    def apply_update(self, update: bytes, participant_id: str) -> None:
        """Record a Yjs update from a participant.

        We store the raw bytes opaquely (pure Python cannot decode the Yjs
        binary CRDT format without the ``y-py`` native binding). The
        frontend is responsible for producing and consuming these bytes
        via ``y-prosemirror``.
        """
        if not isinstance(update, (bytes, bytearray)):
            raise TypeError("update must be bytes")
        self._updates.append((bytes(update), participant_id))

    def get_state_vector(self) -> bytes:
        """Return the current state vector.

        Placeholder: without a real Yjs CRDT implementation we return empty
        bytes. A late joiner treats this as "give me everything".
        """
        return b""

    def get_update(self, since: bytes = b"") -> bytes:
        """Return updates since a state vector.

        Placeholder: we concatenate all stored update bytes. A real
        implementation would diff against ``since`` and return only the
        missing updates. The frontend's ``Y.applyUpdate`` is tolerant of
        receiving already-applied updates (CRDTs are idempotent).
        """
        return b"".join(u for u, _ in self._updates)

    @property
    def update_count(self) -> int:
        return len(self._updates)

    # ── serialization ─────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        """Serialize the session state to a dict (JSON-safe)."""
        return {
            "session_id": self.session_id,
            "project_id": self.project_id,
            "participants": list(self.participants),
            "document_state": self.document_state,
            "created_at": self.created_at,
            "closed": self._closed,
            "update_count": self.update_count,
        }


# ─── CollaborationManager ────────────────────────────────────────────────


class CollaborationManager:
    """Manages a collection of collaboration sessions.

    This is the top-level entry point for the collaboration subsystem.
    The FastAPI server holds a single instance and routes WebSocket
    connections to sessions by id.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, CollaborationSession] = {}

    def create_session(self, project_id: str) -> CollaborationSession:
        """Create and register a new collaboration session for a project."""
        session = CollaborationSession(project_id=project_id)
        self._sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> CollaborationSession | None:
        return self._sessions.get(session_id)

    def list_sessions(self, project_id: str) -> list[CollaborationSession]:
        """Return all open sessions belonging to a project."""
        return [
            s
            for s in self._sessions.values()
            if s.project_id == project_id and not s.is_closed
        ]

    def close_session(self, session_id: str) -> bool:
        """Close a session. Returns True if the session existed and was open."""
        session = self._sessions.get(session_id)
        if session is None or session.is_closed:
            return False
        session.close()
        return True

    def add_participant(self, session_id: str, participant_id: str) -> bool:
        """Add a participant to a session. Returns True on success."""
        session = self._sessions.get(session_id)
        if session is None or session.is_closed:
            return False
        session.add_participant(participant_id)
        return True

    def remove_participant(self, session_id: str, participant_id: str) -> bool:
        """Remove a participant from a session. Returns True on success."""
        session = self._sessions.get(session_id)
        if session is None or session.is_closed:
            return False
        return session.remove_participant(participant_id)

    @property
    def session_count(self) -> int:
        return len(self._sessions)


# ─── GraphSyncProtocol ────────────────────────────────────────────────────


# Change "op" constants — the vocabulary shared between frontend and backend.
OP_NODE_ADDED = "node_added"
OP_NODE_REMOVED = "node_removed"
OP_NODE_UPDATED = "node_updated"
OP_EDGE_ADDED = "edge_added"
OP_EDGE_REMOVED = "edge_removed"

_VALID_OPS = {
    OP_NODE_ADDED,
    OP_NODE_REMOVED,
    OP_NODE_UPDATED,
    OP_EDGE_ADDED,
    OP_EDGE_REMOVED,
}


class GraphSyncProtocol:
    """Bridges Yjs document changes <-> CogGraph patches.

    The frontend's shared ``Y.Doc`` is observed by y-prosemirror. When a
    participant edits the document, the observer emits a *change dict*
    describing what changed in graph terms. This protocol converts that
    change dict into a ``GraphPatch`` (the only mutation path — TD-11).

    Conversely, when the backend (or an agent) applies a ``GraphPatch`` to
    the CogGraph, this protocol converts it into a document update dict
    that the frontend can apply to its ``Y.Doc``.
    """

    def __init__(self, graph: CogGraph) -> None:
        self.graph = graph

    # ── doc change -> GraphPatch ──────────────────────────────────────

    def doc_change_to_patch(self, change: dict[str, Any]) -> GraphPatch | None:
        """Convert a document change dict into a GraphPatch.

        Returns ``None`` if the change is unrecognized or malformed.

        Expected change shape::

            {"op": "node_added", "author": "...", "intent": "...",
             "reason": "...", "verification": "...",
             "node": {<Node fields>}}
            {"op": "node_removed", ..., "node_id": "..."}
            {"op": "node_updated", ..., "node": {<Node fields>}}
            {"op": "edge_added", ..., "edge": {<Edge fields>}}
            {"op": "edge_removed", ..., "edge_id": "..."}
        """
        op = change.get("op")
        if op not in _VALID_OPS:
            return None

        base_id = change.get("base_id", self.graph.id)
        author = change.get("author", "user")
        intent = change.get("intent", "")
        reason = change.get("reason", "")
        verification = change.get("verification", "")

        # TD-11: patches require non-empty intent + reason.
        if not intent or not reason:
            return None

        patch = GraphPatch(
            base_id=base_id,
            author=author,
            intent=intent,
            reason=reason,
            verification=verification,
        )

        if op == OP_NODE_ADDED:
            node_data = change.get("node")
            if not isinstance(node_data, dict):
                return None
            patch.add_nodes.append(self._build_node(node_data))
        elif op == OP_NODE_UPDATED:
            node_data = change.get("node")
            if not isinstance(node_data, dict):
                return None
            patch.update_nodes.append(self._build_node(node_data))
        elif op == OP_NODE_REMOVED:
            node_id = change.get("node_id")
            if not isinstance(node_id, str) or not node_id:
                return None
            patch.remove_node_ids.append(node_id)
        elif op == OP_EDGE_ADDED:
            edge_data = change.get("edge")
            if not isinstance(edge_data, dict):
                return None
            patch.add_edges.append(self._build_edge(edge_data))
        elif op == OP_EDGE_REMOVED:
            edge_id = change.get("edge_id")
            if not isinstance(edge_id, str) or not edge_id:
                return None
            patch.remove_edge_ids.append(edge_id)

        return patch

    # ── GraphPatch -> doc update dict ─────────────────────────────────

    def graph_change_to_doc_update(self, change: GraphPatch) -> dict[str, Any]:
        """Convert a GraphPatch into a document update dict.

        The frontend applies this to its ``Y.Doc`` via the sync protocol.
        """
        updates: list[dict[str, Any]] = []

        for node in change.add_nodes:
            updates.append(
                {
                    "op": OP_NODE_ADDED,
                    "node": node.model_dump(mode="json"),
                }
            )
        for node in change.update_nodes:
            updates.append(
                {
                    "op": OP_NODE_UPDATED,
                    "node": node.model_dump(mode="json"),
                }
            )
        for node_id in change.remove_node_ids:
            updates.append({"op": OP_NODE_REMOVED, "node_id": node_id})
        for edge in change.add_edges:
            updates.append(
                {
                    "op": OP_EDGE_ADDED,
                    "edge": edge.model_dump(mode="json"),
                }
            )
        for edge_id in change.remove_edge_ids:
            updates.append({"op": OP_EDGE_REMOVED, "edge_id": edge_id})

        return {
            "patch_id": change.patch_id,
            "base_id": change.base_id,
            "author": change.author,
            "intent": change.intent,
            "reason": change.reason,
            "changes": updates,
        }

    # ── helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _build_node(data: dict[str, Any]) -> Node:
        """Construct a Node from a dict, coercing kind strings to NodeKind."""
        coerced = dict(data)
        if "kind" in coerced and isinstance(coerced["kind"], str):
            coerced["kind"] = NodeKind(coerced["kind"])
        return Node(**coerced)

    @staticmethod
    def _build_edge(data: dict[str, Any]) -> Edge:
        """Construct an Edge from a dict, coercing kind strings to EdgeKind."""
        coerced = dict(data)
        if "kind" in coerced and isinstance(coerced["kind"], str):
            coerced["kind"] = EdgeKind(coerced["kind"])
        return Edge(**coerced)
