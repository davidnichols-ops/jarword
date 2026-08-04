"""Graph operations — merge, split, extract.

These are higher-level transformations built on top of the GraphPatch
system (TD-11). Every operation constructs a GraphPatch with a proper
intent/reason/verification and provenance on all added nodes/edges, then
applies it via ``apply_patch``. This preserves the version chain, audit
trail, and runtime enforcement that TD-11 guarantees.

Operations:
- ``merge_nodes`` — combine 2+ nodes into one, rewiring edges to the
  merged node and dropping internal edges (which would become self-loops).
- ``split_node`` — break a node into ``count`` copies, distributing its
  edges round-robin and linking the copies with ``relates_to`` edges.
- ``extract_subgraph`` — produce a new CogGraph containing only the
  selected nodes and the edges between them. This is a *new* graph (not a
  patch on the original) so it gets a fresh id with ``parent_id`` set to
  the source graph.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.patch import apply_patch


class GraphOperationError(ValueError):
    """Raised when a graph operation cannot be performed (bad inputs)."""


# ─── Helpers ──────────────────────────────────────────────────────────────


def _union_provenance(nodes: Sequence[Node]) -> list[Provenance]:
    """Combine provenance from multiple nodes, deduplicating by span key."""
    seen: set[tuple[str, str, int, int]] = set()
    out: list[Provenance] = []
    for node in nodes:
        for p in node.provenance:
            key = (p.document_id, p.chunk_id, p.char_start, p.char_end)
            if key not in seen:
                seen.add(key)
                out.append(p)
    return out


def _most_common_kind(nodes: Sequence[Node]) -> NodeKind:
    """Pick the most frequent NodeKind among the given nodes (ties → first)."""
    counts = Counter(n.kind for n in nodes)
    return counts.most_common(1)[0][0]


def _new_edge_id() -> str:
    from jarword_core.graph.models import _uid

    return _uid("e_")


def _new_node_id() -> str:
    from jarword_core.graph.models import _uid

    return _uid("n_")


# ─── Merge ────────────────────────────────────────────────────────────────


def merge_nodes(graph: CogGraph, node_ids: Sequence[str]) -> CogGraph:
    """Merge 2+ nodes into a single node, preserving external edges.

    The merged node:
    - label: the original labels joined with " + "
    - content: the original contents joined with newlines
    - kind: the most common kind among the merged nodes
    - confidence: the average of the merged nodes' confidence
    - provenance: the union of all merged nodes' provenance

    Edges:
    - Edges *between* merged nodes are dropped (they would be self-loops).
    - Edges from/to external nodes are rewired to point at the merged node.
      Rewired edges keep their original provenance and kind.

    Returns a new CogGraph (parent_id = graph.id) produced via GraphPatch.
    """
    ids = list(node_ids)
    if len(ids) < 2:
        raise GraphOperationError("merge requires at least 2 nodes")

    nodes: list[Node] = []
    for nid in ids:
        node = graph.node_by_id(nid)
        if node is None:
            raise GraphOperationError(f"node {nid} not found in graph")
        nodes.append(node)

    id_set = set(ids)

    # Build the merged node.
    merged_label = " + ".join(n.label for n in nodes)
    merged_content = "\n".join(n.content for n in nodes if n.content)
    merged_node = Node(
        id=_new_node_id(),
        label=merged_label,
        kind=_most_common_kind(nodes),
        content=merged_content,
        confidence=sum(n.confidence for n in nodes) / len(nodes),
        provenance=_union_provenance(nodes),
        attributes={"merged_from": list(ids)},
    )

    # Rewire edges: any edge touching a merged node but NOT fully internal
    # gets redirected to the merged node.
    add_edges: list[Edge] = []
    remove_edge_ids: list[str] = []
    for edge in graph.edges:
        src_internal = edge.src in id_set
        dst_internal = edge.dst in id_set
        if src_internal and dst_internal:
            # Internal edge — drop it (would be a self-loop).
            remove_edge_ids.append(edge.id)
            continue
        if src_internal or dst_internal:
            remove_edge_ids.append(edge.id)
            new_src = merged_node.id if src_internal else edge.src
            new_dst = merged_node.id if dst_internal else edge.dst
            add_edges.append(
                Edge(
                    id=_new_edge_id(),
                    src=new_src,
                    dst=new_dst,
                    kind=edge.kind,
                    confidence=edge.confidence,
                    provenance=list(edge.provenance),
                    attributes=dict(edge.attributes),
                )
            )

    patch = GraphPatch(
        base_id=graph.id,
        author="graph-ops",
        intent=f"merge {len(ids)} nodes into one",
        reason="user requested node merge",
        verification="merged node carries union of source provenance",
        add_nodes=[merged_node],
        add_edges=add_edges,
        remove_node_ids=list(ids),
        remove_edge_ids=remove_edge_ids,
    )
    new_graph, _record = apply_patch(graph, patch)
    return new_graph


# ─── Split ────────────────────────────────────────────────────────────────


def split_node(graph: CogGraph, node_id: str, count: int = 2) -> CogGraph:
    """Split a single node into ``count`` nodes.

    Each new node is a copy of the original with a numeric suffix on the
    label (e.g. "Foo (1)", "Foo (2)"). The original node's edges are
    distributed round-robin among the new nodes. The new nodes are linked
    to each other with ``relates_to`` edges so the split lineage is visible.

    Returns a new CogGraph (parent_id = graph.id) produced via GraphPatch.
    """
    if count < 2:
        raise GraphOperationError("split requires count >= 2")

    node = graph.node_by_id(node_id)
    if node is None:
        raise GraphOperationError(f"node {node_id} not found in graph")

    # Create the new nodes.
    new_nodes: list[Node] = []
    for i in range(count):
        new_nodes.append(
            Node(
                id=_new_node_id(),
                label=f"{node.label} ({i + 1})",
                kind=node.kind,
                content=node.content,
                confidence=node.confidence,
                provenance=list(node.provenance),
                attributes={**node.attributes, "split_from": node_id, "split_index": i},
            )
        )

    # Distribute the original node's edges round-robin.
    add_edges: list[Edge] = []
    remove_edge_ids: list[str] = []
    outgoing = graph.edges_from(node_id)
    incoming = graph.edges_to(node_id)

    for i, edge in enumerate(outgoing):
        remove_edge_ids.append(edge.id)
        new_src = new_nodes[i % count].id
        add_edges.append(
            Edge(
                id=_new_edge_id(),
                src=new_src,
                dst=edge.dst,
                kind=edge.kind,
                confidence=edge.confidence,
                provenance=list(edge.provenance),
                attributes=dict(edge.attributes),
            )
        )

    for i, edge in enumerate(incoming):
        remove_edge_ids.append(edge.id)
        new_dst = new_nodes[i % count].id
        add_edges.append(
            Edge(
                id=_new_edge_id(),
                src=edge.src,
                dst=new_dst,
                kind=edge.kind,
                confidence=edge.confidence,
                provenance=list(edge.provenance),
                attributes=dict(edge.attributes),
            )
        )

    # Link the new nodes with relates_to edges (chain: 0→1, 1→2, …).
    # These need provenance — reuse the original node's provenance.
    link_prov = list(node.provenance)
    for i in range(count - 1):
        add_edges.append(
            Edge(
                id=_new_edge_id(),
                src=new_nodes[i].id,
                dst=new_nodes[i + 1].id,
                kind=EdgeKind.relates_to,
                confidence=node.confidence,
                provenance=link_prov,
                attributes={"split_link": True},
            )
        )

    patch = GraphPatch(
        base_id=graph.id,
        author="graph-ops",
        intent=f"split node into {count} nodes",
        reason="user requested node split",
        verification="split nodes carry original provenance",
        add_nodes=new_nodes,
        add_edges=add_edges,
        remove_node_ids=[node_id],
        remove_edge_ids=remove_edge_ids,
    )
    new_graph, _record = apply_patch(graph, patch)
    return new_graph


# ─── Extract ──────────────────────────────────────────────────────────────


def extract_subgraph(graph: CogGraph, node_ids: Sequence[str]) -> CogGraph:
    """Extract a subgraph containing only the selected nodes and edges between them.

    Unlike merge/split, this produces a *new* CogGraph (not a patch on the
    original). The new graph has ``parent_id`` set to the source graph id so
    the lineage is traceable. Nodes and edges are deep-copied from the source.

    Returns the new CogGraph.
    """
    ids = list(node_ids)
    if len(ids) == 0:
        raise GraphOperationError("extract requires at least 1 node")

    id_set = set(ids)
    for nid in ids:
        if graph.node_by_id(nid) is None:
            raise GraphOperationError(f"node {nid} not found in graph")

    sub_nodes = [n.model_copy() for n in graph.nodes if n.id in id_set]
    sub_edges = [
        e.model_copy() for e in graph.edges if e.src in id_set and e.dst in id_set
    ]

    return CogGraph(
        project_id=graph.project_id,
        document_ids=list(graph.document_ids),
        nodes=sub_nodes,
        edges=sub_edges,
        meta=graph.meta.model_copy(),
        parent_id=graph.id,
    )
