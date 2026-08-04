"""Table of Contents — auto-generated TOC from CogGraph structure.

Generates a hierarchical TOC from the graph's node hierarchy (part_of edges)
and node kinds (topic, concept, claim). Each TOC entry links to the document
position via provenance spans.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarword_core.graph.models import CogGraph, EdgeKind, Node


@dataclass
class TOCEntry:
    """A single entry in the table of contents."""

    node_id: str
    label: str
    kind: str
    level: int
    char_start: int | None = None
    char_end: int | None = None
    document_id: str | None = None
    children: list[TOCEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "label": self.label,
            "kind": self.kind,
            "level": self.level,
            "char_start": self.char_start,
            "char_end": self.char_end,
            "document_id": self.document_id,
            "children": [c.to_dict() for c in self.children],
        }


def _get_first_provenance(node: Node) -> tuple[int | None, int | None, str | None]:
    """Get the first provenance span for a node. Returns (char_start, char_end, doc_id)."""
    if not node.provenance:
        return None, None, None
    p = node.provenance[0]
    return p.char_start, p.char_end, p.document_id


def _build_hierarchy(graph: CogGraph) -> dict[str, list[str]]:
    """Build a parent-to-children mapping from part_of edges."""
    hierarchy: dict[str, list[str]] = {}
    for edge in graph.edges:
        if edge.kind == EdgeKind.part_of:
            # edge.src is part of edge.dst → dst is the parent
            hierarchy.setdefault(edge.dst, []).append(edge.src)
    return hierarchy


def _find_roots(graph: CogGraph, hierarchy: dict[str, list[str]]) -> list[str]:
    """Find root nodes — nodes that are not part of any other node."""
    children = set()
    for kids in hierarchy.values():
        children.update(kids)
    return [n.id for n in graph.nodes if n.id not in children]


def _get_node_map(graph: CogGraph) -> dict[str, Node]:
    """Build a node ID to Node mapping."""
    return {n.id: n for n in graph.nodes}


def _sort_children(node_ids: list[str], node_map: dict[str, Node]) -> list[str]:
    """Sort children by their first provenance position (or label)."""
    def sort_key(nid: str) -> tuple[int, str]:
        node = node_map.get(nid)
        if node and node.provenance:
            return (node.provenance[0].char_start, node.label)
        return (float('inf'), node.label if node else nid)
    return sorted(node_ids, key=sort_key)


def _build_entry(
    node_id: str,
    node_map: dict[str, Node],
    hierarchy: dict[str, list[str]],
    level: int,
    visited: set[str],
) -> TOCEntry | None:
    """Recursively build a TOC entry with children."""
    if node_id in visited:
        return None
    visited.add(node_id)

    node = node_map.get(node_id)
    if not node:
        return None

    char_start, char_end, doc_id = _get_first_provenance(node)

    entry = TOCEntry(
        node_id=node_id,
        label=node.label,
        kind=node.kind.value,
        level=level,
        char_start=char_start,
        char_end=char_end,
        document_id=doc_id,
    )

    for child_id in _sort_children(hierarchy.get(node_id, []), node_map):
        child = _build_entry(child_id, node_map, hierarchy, level + 1, visited)
        if child:
            entry.children.append(child)

    return entry


def generate_toc(graph: CogGraph) -> list[TOCEntry]:
    """Generate a table of contents from a CogGraph.

    The TOC is built from the graph's hierarchy (part_of edges).
    Root nodes (not part of any other node) are top-level entries.
    """
    hierarchy = _build_hierarchy(graph)
    node_map = _get_node_map(graph)
    roots = _find_roots(graph, hierarchy)

    # Sort roots by provenance position
    roots = _sort_children(roots, node_map)

    visited: set[str] = set()
    entries: list[TOCEntry] = []
    for root_id in roots:
        entry = _build_entry(root_id, node_map, hierarchy, 0, visited)
        if entry:
            entries.append(entry)

    return entries


def generate_toc_flat(graph: CogGraph) -> list[TOCEntry]:
    """Generate a flat (non-hierarchical) TOC, sorted by document position."""
    entries: list[TOCEntry] = []
    for node in graph.nodes:
        char_start, char_end, doc_id = _get_first_provenance(node)
        entries.append(
            TOCEntry(
                node_id=node.id,
                label=node.label,
                kind=node.kind.value,
                level=0,
                char_start=char_start,
                char_end=char_end,
                document_id=doc_id,
            )
        )

    # Sort by char_start (None goes last)
    entries.sort(key=lambda e: (e.char_start if e.char_start is not None else float('inf'), e.label))
    return entries


def toc_to_dict(entries: list[TOCEntry]) -> dict[str, Any]:
    """Convert a list of TOCEntry to a serializable dict."""
    return {"entries": [e.to_dict() for e in entries]}


def filter_toc_by_kind(entries: list[TOCEntry], kinds: set[str]) -> list[TOCEntry]:
    """Filter TOC entries by node kind, preserving hierarchy."""
    result: list[TOCEntry] = []
    for entry in entries:
        filtered_children = filter_toc_by_kind(entry.children, kinds)
        if entry.kind in kinds or filtered_children:
            result.append(
                TOCEntry(
                    node_id=entry.node_id,
                    label=entry.label,
                    kind=entry.kind,
                    level=entry.level,
                    char_start=entry.char_start,
                    char_end=entry.char_end,
                    document_id=entry.document_id,
                    children=filtered_children,
                )
            )
    return result
