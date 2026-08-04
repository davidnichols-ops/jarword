"""NetworkX projection of a CogGraph.

The SQLite store is the source of truth. NetworkX is a computational view,
rebuilt from a CogGraph on demand. This gives us graph algorithms (shortest
path, centrality, clustering, DAG checks) for free without persisting to
NetworkX formats.

The view is read-only — mutations go through GraphPatch, not through the
NetworkX graph.
"""

from __future__ import annotations

import networkx as nx

from jarword_core.graph.models import CogGraph, Edge, EdgeKind, EpistemicState, Node


class GraphView:
    """A NetworkX DiGraph projection of a CogGraph."""

    def __init__(self, graph: CogGraph):
        self._graph = nx.DiGraph()
        self._build(graph)

    def _build(self, graph: CogGraph) -> None:
        for node in graph.nodes:
            self._graph.add_node(
                node.id,
                label=node.label,
                kind=node.kind.value,
                content=node.content,
                confidence=node.confidence,
                attributes=node.attributes,
                provenance=[p.model_dump() for p in node.provenance],
                epistemic_state=node.epistemic_state.value,
                is_active=node.is_active,
                node=node,
            )
        for edge in graph.edges:
            self._graph.add_edge(
                edge.src,
                edge.dst,
                id=edge.id,
                kind=edge.kind.value,
                confidence=edge.confidence,
                attributes=edge.attributes,
                provenance=[p.model_dump() for p in edge.provenance],
                edge=edge,
            )

    @property
    def nx(self) -> nx.DiGraph:
        return self._graph

    # ── Basic queries ────────────────────────────────────────────────

    def node(self, node_id: str) -> Node | None:
        data = self._graph.nodes.get(node_id)
        return data.get("node") if data else None

    def neighbors(self, node_id: str) -> list[Node]:
        return [
            self._graph.nodes[n].get("node")
            for n in self._graph.neighbors(node_id)
            if self._graph.nodes[n].get("node")
        ]

    def predecessors(self, node_id: str) -> list[Node]:
        return [
            self._graph.nodes[n].get("node")
            for n in self._graph.predecessors(node_id)
            if self._graph.nodes[n].get("node")
        ]

    def successors(self, node_id: str) -> list[Node]:
        return [
            self._graph.nodes[n].get("node")
            for n in self._graph.successors(node_id)
            if self._graph.nodes[n].get("node")
        ]

    def edges_from(self, node_id: str) -> list[Edge]:
        return [
            data.get("edge")
            for _, _, data in self._graph.out_edges(node_id, data=True)
            if data.get("edge")
        ]

    def edges_to(self, node_id: str) -> list[Edge]:
        return [
            data.get("edge")
            for _, _, data in self._graph.in_edges(node_id, data=True)
            if data.get("edge")
        ]

    # ── Subgraph extraction ──────────────────────────────────────────

    def subgraph(self, node_ids: list[str]) -> nx.DiGraph:
        return self._graph.subgraph(node_ids).copy()

    def neighborhood(self, node_id: str, radius: int = 1) -> nx.DiGraph:
        """Return the subgraph within `radius` hops of node_id (both directions)."""
        nodes = {node_id}
        frontier = {node_id}
        for _ in range(radius):
            next_frontier = set()
            for n in frontier:
                next_frontier.update(self._graph.successors(n))
                next_frontier.update(self._graph.predecessors(n))
            nodes.update(next_frontier)
            frontier = next_frontier
        return self._graph.subgraph(nodes).copy()

    def descendants(self, node_id: str) -> list[Node]:
        """All nodes reachable downstream from node_id (depends_on direction)."""
        return [
            self._graph.nodes[n].get("node")
            for n in nx.descendants(self._graph, node_id)
            if self._graph.nodes[n].get("node")
        ]

    def ancestors(self, node_id: str) -> list[Node]:
        """All nodes reachable upstream from node_id."""
        return [
            self._graph.nodes[n].get("node")
            for n in nx.ancestors(self._graph, node_id)
            if self._graph.nodes[n].get("node")
        ]

    def depends_on(self, node_id: str) -> list[Node]:
        """Direct dependencies: nodes this node depends_on."""
        return [
            self._graph.nodes[n].get("node")
            for _, n, data in self._graph.out_edges(node_id, data=True)
            if data.get("kind") == EdgeKind.depends_on.value
            and self._graph.nodes[n].get("node")
        ]

    def what_depends_on(self, node_id: str) -> list[Node]:
        """What depends on this node? (reverse depends_on)."""
        return [
            self._graph.nodes[n].get("node")
            for n, _, data in self._graph.in_edges(node_id, data=True)
            if data.get("kind") == EdgeKind.depends_on.value
            and self._graph.nodes[n].get("node")
        ]

    # ── Graph algorithms ─────────────────────────────────────────────

    def shortest_path(self, src_id: str, dst_id: str) -> list[str] | None:
        try:
            return nx.shortest_path(self._graph, src_id, dst_id)
        except (nx.NetworkXError, nx.NetworkXNoPath):
            return None

    def is_dag(self) -> bool:
        return nx.is_directed_acyclic_graph(self._graph)

    def topological_sort(self) -> list[str]:
        if not self.is_dag():
            raise ValueError("Graph has cycles; topological sort requires a DAG")
        return list(nx.topological_sort(self._graph))

    def connected_components(self) -> list[list[str]]:
        """Weakly connected components (ignoring edge direction)."""
        return [list(c) for c in nx.weakly_connected_components(self._graph)]

    def centrality(self) -> dict[str, float]:
        """Degree centrality for all nodes."""
        return nx.degree_centrality(self._graph)

    def betweenness_centrality(self) -> dict[str, float]:
        return nx.betweenness_centrality(self._graph)

    def clusters(self) -> list[list[str]]:
        """Community detection via greedy modularity (undirected projection)."""
        undirected = self._graph.to_undirected()
        communities = nx.community.greedy_modularity_communities(undirected)
        return [list(c) for c in communities]

    def cycles(self) -> list[list[str]]:
        """Find all simple cycles (warning: exponential for large graphs)."""
        return list(nx.simple_cycles(self._graph))

    # ── Stats ────────────────────────────────────────────────────────

    def stats(self) -> dict:
        return {
            "node_count": self._graph.number_of_nodes(),
            "edge_count": self._graph.number_of_edges(),
            "is_dag": self.is_dag(),
            "components": len(self.connected_components()),
            "density": nx.density(self._graph),
        }

    # ── Epistemic queries (iteration 1) ──────────────────────────────

    def active_nodes(self) -> list[Node]:
        """All nodes with active epistemic state (not superseded/retracted)."""
        return [
            data.get("node")
            for _, data in self._graph.nodes(data=True)
            if data.get("is_active") and data.get("node")
        ]

    def nodes_by_epistemic_state(self, state: EpistemicState) -> list[Node]:
        """Filter nodes by epistemic state."""
        return [
            data.get("node")
            for _, data in self._graph.nodes(data=True)
            if data.get("epistemic_state") == state.value and data.get("node")
        ]

    def contradictions(self) -> list[tuple[Node, Node, Edge]]:
        """Find all explicit contradiction relationships in the graph.

        Returns list of (source_node, target_node, edge) tuples where
        the edge kind is 'contradicts'.
        """
        results = []
        for u, v, data in self._graph.edges(data=True):
            if data.get("kind") == EdgeKind.contradicts.value:
                src_node = self._graph.nodes[u].get("node")
                dst_node = self._graph.nodes[v].get("node")
                edge = data.get("edge")
                if src_node and dst_node and edge:
                    results.append((src_node, dst_node, edge))
        return results

    def detect_contradictions(self) -> list[tuple[Node, Node, float]]:
        """Detect potential contradictions heuristically.

        Finds pairs of active claim/evidence nodes that:
        - Have the same or similar labels (case-insensitive)
        - Have conflicting confidence (one high, one low)
        - Or have explicit contradicts edges between them

        Returns list of (node_a, node_b, conflict_score) tuples.
        This is a heuristic — not a logical contradiction detector.
        """
        contradictions = []
        active_claims = [
            data.get("node")
            for _, data in self._graph.nodes(data=True)
            if data.get("is_active")
            and data.get("node")
            and data.get("node").kind.value in ("claim", "evidence", "assumption")
        ]

        # Check for explicit contradicts edges first
        for u, v, data in self._graph.edges(data=True):
            if data.get("kind") == EdgeKind.contradicts.value:
                src = self._graph.nodes[u].get("node")
                dst = self._graph.nodes[v].get("node")
                if src and dst:
                    contradictions.append((src, dst, 1.0))

        # Heuristic: same label, different confidence levels
        seen = set()
        for i, a in enumerate(active_claims):
            for b in active_claims[i + 1:]:
                if a.id == b.id:
                    continue
                pair_key = tuple(sorted([a.id, b.id]))
                if pair_key in seen:
                    continue
                if a.label.lower() == b.label.lower():
                    seen.add(pair_key)
                    conflict = abs(a.confidence - b.confidence)
                    if conflict > 0.3:  # significant confidence difference
                        contradictions.append((a, b, conflict))

        return contradictions

    def superseded_chain(self, node_id: str) -> list[Node]:
        """Follow the superseded_by chain from a node to its current replacement.

        Returns the chain [old, older, ..., current] or just [node] if not superseded.
        """
        chain = []
        current = self._graph.nodes.get(node_id)
        if not current:
            return []

        node = current.get("node")
        if not node:
            return []

        chain.append(node)
        visited = {node_id}

        while node.superseded_by and node.superseded_by not in visited:
            visited.add(node.superseded_by)
            next_data = self._graph.nodes.get(node.superseded_by)
            if not next_data:
                break
            node = next_data.get("node")
            if not node:
                break
            chain.append(node)

        return chain

    def belief_history(self, node_id: str) -> list[Node]:
        """Get the history of beliefs at a given label (superseded chain reversed)."""
        chain = self.superseded_chain(node_id)
        return list(reversed(chain))
