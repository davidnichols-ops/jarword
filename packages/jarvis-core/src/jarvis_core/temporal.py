"""Temporal intelligence — time-aware reasoning over graph history.

The system needs to answer:
- "What did we know at time T?"
- "What changed between T1 and T2?"
- "When did node X become active/superseded?"
- "What was the state of the graph after document D was ingested?"

This module provides:
- TemporalIndex: indexes graph versions by timestamp
- TemporalQuery: query the graph state at a specific time
- Timeline: produces a chronological view of changes
- DiffResult: describes what changed between two points in time

The temporal index is built from the graph version chain (parent_id) and
the event log. It enables time-travel queries without storing full snapshots.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from jarvis_core.graph.models import CogGraph, Node, Edge, EpistemicState
from jarvis_core.graph.view import GraphView


@dataclass
class GraphVersion:
    """A point in time with a graph version."""
    graph_id: str
    timestamp: str  # ISO format
    parent_id: str | None = None
    node_count: int = 0
    edge_count: int = 0
    author: str = ""
    intent: str = ""


@dataclass
class TimelineEntry:
    """A single entry in the timeline of changes."""
    timestamp: str
    event_type: str  # "graph_created", "node_added", "node_superseded", etc.
    description: str
    graph_id: str | None = None
    node_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class DiffResult:
    """The difference between two graph states."""
    from_graph_id: str
    to_graph_id: str
    nodes_added: list[Node] = field(default_factory=list)
    nodes_removed: list[Node] = field(default_factory=list)
    nodes_modified: list[tuple[Node, Node]] = field(default_factory=list)  # (old, new)
    edges_added: list[Edge] = field(default_factory=list)
    edges_removed: list[Edge] = field(default_factory=list)
    epistemic_changes: list[tuple[Node, EpistemicState, EpistemicState]] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(
            self.nodes_added or self.nodes_removed or self.nodes_modified
            or self.edges_added or self.edges_removed or self.epistemic_changes
        )

    def summary(self) -> dict[str, int]:
        return {
            "nodes_added": len(self.nodes_added),
            "nodes_removed": len(self.nodes_removed),
            "nodes_modified": len(self.nodes_modified),
            "edges_added": len(self.edges_added),
            "edges_removed": len(self.edges_removed),
            "epistemic_changes": len(self.epistemic_changes),
        }


class TemporalIndex:
    """Indexes graph versions by timestamp for temporal queries.

    Usage:
        index = TemporalIndex()
        index.add_version(graph)
        versions = index.versions_before(timestamp)
        state = index.reconstruct_at(timestamp, graph_store)
    """

    def __init__(self) -> None:
        self._versions: list[GraphVersion] = []

    def add_version(self, graph: CogGraph, author: str = "", intent: str = "") -> GraphVersion:
        """Record a graph version in the temporal index."""
        version = GraphVersion(
            graph_id=graph.id,
            timestamp=graph.created_at,
            parent_id=graph.parent_id,
            node_count=graph.node_count(),
            edge_count=graph.edge_count(),
            author=author,
            intent=intent,
        )
        self._versions.append(version)
        # Keep sorted by timestamp
        self._versions.sort(key=lambda v: v.timestamp)
        return version

    @property
    def versions(self) -> list[GraphVersion]:
        """All versions in chronological order."""
        return list(self._versions)

    def versions_before(self, timestamp: str) -> list[GraphVersion]:
        """Get all versions before a given timestamp."""
        return [v for v in self._versions if v.timestamp <= timestamp]

    def versions_after(self, timestamp: str) -> list[GraphVersion]:
        """Get all versions after a given timestamp."""
        return [v for v in self._versions if v.timestamp >= timestamp]

    def version_at(self, timestamp: str) -> GraphVersion | None:
        """Get the most recent version at or before a given timestamp."""
        candidates = self.versions_before(timestamp)
        return candidates[-1] if candidates else None

    def version_chain(self, graph_id: str, graphs: dict[str, CogGraph]) -> list[GraphVersion]:
        """Trace the parent chain from a graph back to the root."""
        chain = []
        current_id = graph_id
        visited = set()
        while current_id and current_id not in visited:
            visited.add(current_id)
            graph = graphs.get(current_id)
            if not graph:
                break
            version = next((v for v in self._versions if v.graph_id == current_id), None)
            if version:
                chain.append(version)
            current_id = graph.parent_id
        chain.reverse()
        return chain


class TemporalQuery:
    """Query the temporal state of the cognitive graph.

    Usage:
        query = TemporalQuery(temporal_index, graph_store)
        state = query.state_at(timestamp)
        diff = query.diff(timestamp1, timestamp2)
    """

    def __init__(self, index: TemporalIndex, graphs: dict[str, CogGraph]) -> None:
        self._index = index
        self._graphs = graphs

    def state_at(self, timestamp: str) -> CogGraph | None:
        """Reconstruct the graph state at a given timestamp.

        This walks the version chain and applies patches up to the given time.
        For now, we return the graph at that version (assuming all graphs are
        materialized in memory).
        """
        version = self._index.version_at(timestamp)
        if not version:
            return None
        return self._graphs.get(version.graph_id)

    def diff(self, from_timestamp: str, to_timestamp: str) -> DiffResult:
        """Compute the difference between two points in time."""
        from_graph = self.state_at(from_timestamp)
        to_graph = self.state_at(to_timestamp)

        if not from_graph or not to_graph:
            return DiffResult(
                from_graph_id=from_graph.id if from_graph else "unknown",
                to_graph_id=to_graph.id if to_graph else "unknown",
            )

        return diff_graphs_temporal(from_graph, to_graph)

    def timeline(self, graph_id: str | None = None) -> list[TimelineEntry]:
        """Produce a chronological timeline of changes."""
        entries: list[TimelineEntry] = []

        for version in self._index.versions:
            graph = self._graphs.get(version.graph_id)
            if not graph:
                continue
            if graph_id and version.graph_id != graph_id:
                # Only include versions in the chain of graph_id
                continue

            entries.append(TimelineEntry(
                timestamp=version.timestamp,
                event_type="graph_version",
                description=f"Graph version: {version.node_count} nodes, {version.edge_count} edges"
                           + (f" (by {version.author})" if version.author else ""),
                graph_id=version.graph_id,
            ))

            # Track epistemic state changes
            for node in graph.nodes:
                if node.epistemic_state != EpistemicState.observed:
                    entries.append(TimelineEntry(
                        timestamp=node.updated_at or version.timestamp,
                        event_type=f"node_{node.epistemic_state.value}",
                        description=f"Node '{node.label}' became {node.epistemic_state.value}",
                        graph_id=version.graph_id,
                        node_id=node.id,
                    ))

        entries.sort(key=lambda e: e.timestamp)
        return entries


def diff_graphs_temporal(from_graph: CogGraph, to_graph: CogGraph) -> DiffResult:
    """Compute the temporal difference between two graphs.

    This is different from diff_graphs (which compares parent-child patches).
    Temporal diff compares any two graphs, even if they're not in the same
    version chain.
    """
    result = DiffResult(
        from_graph_id=from_graph.id,
        to_graph_id=to_graph.id,
    )

    from_nodes = {n.id: n for n in from_graph.nodes}
    to_nodes = {n.id: n for n in to_graph.nodes}

    # Nodes added
    for node_id, node in to_nodes.items():
        if node_id not in from_nodes:
            result.nodes_added.append(node)

    # Nodes removed
    for node_id, node in from_nodes.items():
        if node_id not in to_nodes:
            result.nodes_removed.append(node)

    # Nodes modified (including epistemic state changes)
    for node_id, to_node in to_nodes.items():
        if node_id in from_nodes:
            from_node = from_nodes[node_id]
            if from_node.epistemic_state != to_node.epistemic_state:
                result.epistemic_changes.append((to_node, from_node.epistemic_state, to_node.epistemic_state))
            if (from_node.confidence != to_node.confidence
                or from_node.label != to_node.label
                or from_node.content != to_node.content):
                result.nodes_modified.append((from_node, to_node))

    # Edges
    from_edges = {e.id: e for e in from_graph.edges}
    to_edges = {e.id: e for e in to_graph.edges}

    for edge_id, edge in to_edges.items():
        if edge_id not in from_edges:
            result.edges_added.append(edge)

    for edge_id, edge in from_edges.items():
        if edge_id not in to_edges:
            result.edges_removed.append(edge)

    return result
