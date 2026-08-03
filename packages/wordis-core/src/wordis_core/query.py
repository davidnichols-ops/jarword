"""Query engine — structured queries over the cognitive graph.

The system needs to answer:
- "What tools depend on CoreML?"
- "What claims were superseded after document D was ingested?"
- "What nodes have confidence below 0.5?"
- "What are all the inferred edges?"
- "What nodes changed epistemic state in the last cycle?"

This module provides a fluent query API:
    Query(graph).nodes(kind=NodeKind.tool).depends_on("CoreML").results()

Queries are composable and chainable. Each filter narrows the result set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from wordis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    Node,
    NodeKind,
)
from wordis_core.graph.view import GraphView


@dataclass
class QueryResult:
    """The result of a graph query."""
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    explanation: str = ""

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    @property
    def is_empty(self) -> bool:
        """True if no nodes match (edges are secondary)."""
        return not self.nodes

    def labels(self) -> list[str]:
        """Get just the labels of the result nodes."""
        return [n.label for n in self.nodes]

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "nodes": [{"id": n.id, "label": n.label, "kind": n.kind.value,
                       "confidence": n.confidence, "epistemic_state": n.epistemic_state.value}
                      for n in self.nodes],
            "edges": [{"id": e.id, "src": e.src, "dst": e.dst, "kind": e.kind.value,
                       "confidence": e.confidence}
                      for e in self.edges],
            "explanation": self.explanation,
        }


class Query:
    """A fluent query builder for the cognitive graph.

    Usage:
        results = (Query(graph)
                   .nodes(kind=NodeKind.tool)
                   .depends_on("CoreML")
                   .results())

        results = (Query(graph)
                   .nodes(epistemic_state=EpistemicState.superseded)
                   .results())
    """

    def __init__(self, graph: CogGraph) -> None:
        self._graph = graph
        self._view = GraphView(graph)
        self._node_filters: list[callable] = []
        self._edge_filters: list[callable] = []
        self._explanation_parts: list[str] = []

    def nodes(
        self,
        kind: NodeKind | None = None,
        epistemic_state: EpistemicState | None = None,
        min_confidence: float | None = None,
        max_confidence: float | None = None,
        label_contains: str | None = None,
        label_equals: str | None = None,
        active_only: bool = False,
    ) -> "Query":
        """Filter nodes by attributes."""
        if kind is not None:
            self._node_filters.append(lambda n: n.kind == kind)
            self._explanation_parts.append(f"kind={kind.value}")
        if epistemic_state is not None:
            self._node_filters.append(lambda n: n.epistemic_state == epistemic_state)
            self._explanation_parts.append(f"epistemic_state={epistemic_state.value}")
        if min_confidence is not None:
            self._node_filters.append(lambda n: n.confidence >= min_confidence)
            self._explanation_parts.append(f"confidence>={min_confidence}")
        if max_confidence is not None:
            self._node_filters.append(lambda n: n.confidence <= max_confidence)
            self._explanation_parts.append(f"confidence<={max_confidence}")
        if label_contains is not None:
            self._node_filters.append(lambda n: label_contains.lower() in n.label.lower())
            self._explanation_parts.append(f"label contains '{label_contains}'")
        if label_equals is not None:
            self._node_filters.append(lambda n: n.label.lower() == label_equals.lower())
            self._explanation_parts.append(f"label='{label_equals}'")
        if active_only:
            self._node_filters.append(lambda n: n.is_active)
            self._explanation_parts.append("active only")
        return self

    def edges(
        self,
        kind: EdgeKind | None = None,
        min_confidence: float | None = None,
    ) -> "Query":
        """Filter edges by attributes."""
        if kind is not None:
            self._edge_filters.append(lambda e: e.kind == kind)
            self._explanation_parts.append(f"edge kind={kind.value}")
        if min_confidence is not None:
            self._edge_filters.append(lambda e: e.confidence >= min_confidence)
            self._explanation_parts.append(f"edge confidence>={min_confidence}")
        return self

    def depends_on(self, label: str) -> "Query":
        """Filter to nodes that depend on a node with the given label."""
        target_nodes = [n for n in self._graph.nodes if n.label.lower() == label.lower()]
        target_ids = {n.id for n in target_nodes}

        dependent_ids = set()
        for edge in self._graph.edges:
            if edge.kind == EdgeKind.depends_on and edge.dst in target_ids:
                dependent_ids.add(edge.src)

        self._node_filters.append(lambda n: n.id in dependent_ids)
        self._explanation_parts.append(f"depends on '{label}'")
        return self

    def depended_by(self, label: str) -> "Query":
        """Filter to nodes that are depended on by a node with the given label."""
        source_nodes = [n for n in self._graph.nodes if n.label.lower() == label.lower()]
        source_ids = {n.id for n in source_nodes}

        target_ids = set()
        for edge in self._graph.edges:
            if edge.kind == EdgeKind.depends_on and edge.src in source_ids:
                target_ids.add(edge.dst)

        self._node_filters.append(lambda n: n.id in target_ids)
        self._explanation_parts.append(f"depended by '{label}'")
        return self

    def related_to(self, label: str) -> "Query":
        """Filter to nodes related to a node with the given label."""
        target_nodes = [n for n in self._graph.nodes if n.label.lower() == label.lower()]
        target_ids = {n.id for n in target_nodes}

        related_ids = set()
        for edge in self._graph.edges:
            if edge.kind == EdgeKind.relates_to:
                if edge.dst in target_ids:
                    related_ids.add(edge.src)
                if edge.src in target_ids:
                    related_ids.add(edge.dst)

        self._node_filters.append(lambda n: n.id in related_ids)
        self._explanation_parts.append(f"related to '{label}'")
        return self

    def contradicted(self) -> "Query":
        """Filter to nodes that have contradictions."""
        contradicted_ids = set()
        for edge in self._graph.edges:
            if edge.kind == EdgeKind.contradicts:
                contradicted_ids.add(edge.src)
                contradicted_ids.add(edge.dst)

        self._node_filters.append(lambda n: n.id in contradicted_ids)
        self._explanation_parts.append("contradicted")
        return self

    def superseded(self) -> "Query":
        """Filter to nodes that have been superseded."""
        self._node_filters.append(lambda n: n.epistemic_state == EpistemicState.superseded)
        self._explanation_parts.append("superseded")
        return self

    def from_document(self, document_id: str) -> "Query":
        """Filter to nodes extracted from a specific document."""
        self._node_filters.append(
            lambda n: any(p.document_id == document_id for p in n.provenance)
        )
        self._explanation_parts.append(f"from document '{document_id}'")
        return self

    def results(self) -> QueryResult:
        """Execute the query and return results."""
        nodes = list(self._graph.nodes)
        for f in self._node_filters:
            nodes = [n for n in nodes if f(n)]

        edges = list(self._graph.edges)
        for f in self._edge_filters:
            edges = [e for e in edges if f(e)]

        explanation = "Query: " + ", ".join(self._explanation_parts) if self._explanation_parts else "All nodes"
        return QueryResult(nodes=nodes, edges=edges, explanation=explanation)
