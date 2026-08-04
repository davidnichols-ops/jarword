"""GraphPatch system — the only mutation path for CogGraphs (TD-11).

The runtime enforces:
- intent non-empty
- reason non-empty
- verification non-empty (or auto-verified with provenance)
- every added node/edge has provenance
- edge endpoints exist in the graph after patch

A patch that fails any check is REJECTED with a concrete reason. This is
the unavoidable enforcement of "no autonomous chaos" — it lives in code,
not in a guideline document.
"""

from __future__ import annotations

from dataclasses import dataclass

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    GraphPatch,
    Node,
    PatchRecord,
    VerificationStatus,
)


class PatchRejectedError(Exception):
    """Raised when a patch fails validation and cannot be applied."""

    def __init__(self, patch: GraphPatch, reasons: list[str]):
        self.patch = patch
        self.reasons = reasons
        super().__init__(f"Patch {patch.patch_id} rejected: {'; '.join(reasons)}")


@dataclass
class PatchValidation:
    valid: bool
    reasons: list[str]

    @classmethod
    def ok(cls) -> PatchValidation:
        return cls(valid=True, reasons=[])

    @classmethod
    def fail(cls, *reasons: str) -> PatchValidation:
        return cls(valid=False, reasons=list(reasons))


def validate_patch(patch: GraphPatch, base: CogGraph) -> PatchValidation:
    """Check whether a patch is valid against a base CogGraph.

    Returns PatchValidation with valid=True or a list of rejection reasons.
    This function does NOT mutate anything.
    """
    reasons: list[str] = []

    # ── Required fields ──────────────────────────────────────────────
    if not patch.intent.strip():
        reasons.append("intent is empty")
    if not patch.reason.strip():
        reasons.append("reason is empty")
    if not patch.verification.strip():
        reasons.append("verification is empty (must explain how the patch was verified)")

    # ── Base graph exists ────────────────────────────────────────────
    if patch.base_id != base.id:
        reasons.append(f"base_id {patch.base_id} does not match graph {base.id}")

    # ── Added nodes must have provenance ─────────────────────────────
    for node in patch.add_nodes:
        if not node.provenance:
            reasons.append(f"added node '{node.label}' ({node.id}) has no provenance")

    # ── Added edges must have provenance ─────────────────────────────
    for edge in patch.add_edges:
        if not edge.provenance:
            reasons.append(f"added edge {edge.id} ({edge.src}->{edge.dst}) has no provenance")

    # ── Edge endpoints must exist (after adds, before removes) ───────
    # Build the set of node ids that will exist after the patch
    existing_ids = {n.id for n in base.nodes}
    existing_ids.update(n.id for n in patch.add_nodes)
    existing_ids.update(n.id for n in patch.update_nodes)
    existing_ids -= set(patch.remove_node_ids)

    for edge in patch.add_edges:
        if edge.src not in existing_ids:
            reasons.append(f"edge {edge.id} src '{edge.src}' not in graph")
        if edge.dst not in existing_ids:
            reasons.append(f"edge {edge.id} dst '{edge.dst}' not in graph")

    # ── Update nodes must already exist ──────────────────────────────
    base_node_ids = {n.id for n in base.nodes}
    for node in patch.update_nodes:
        if node.id not in base_node_ids:
            reasons.append(f"update node {node.id} does not exist in base graph")

    # ── Remove ids must exist ────────────────────────────────────────
    for nid in patch.remove_node_ids:
        if nid not in base_node_ids:
            reasons.append(f"remove node {nid} does not exist in base graph")
    base_edge_ids = {e.id for e in base.edges}
    for eid in patch.remove_edge_ids:
        if eid not in base_edge_ids:
            reasons.append(f"remove edge {eid} does not exist in base graph")

    # ── Removing a node should not orphan edges (warn, not reject) ───
    # We handle this in apply by also removing edges connected to removed nodes.

    if reasons:
        return PatchValidation.fail(*reasons)
    return PatchValidation.ok()


def apply_patch(base: CogGraph, patch: GraphPatch) -> tuple[CogGraph, PatchRecord]:
    """Apply a validated patch to a base CogGraph.

    Returns (new_graph, patch_record). The base graph is NOT mutated.
    Raises PatchRejectedError if the patch is invalid.

    The new graph has parent_id = base.id, preserving the version chain.
    """
    validation = validate_patch(patch, base)
    if not validation.valid:
        raise PatchRejectedError(patch, validation.reasons)

    # Build the new graph
    removed_node_ids = set(patch.remove_node_ids)
    removed_edge_ids = set(patch.remove_edge_ids)

    # Nodes: keep base nodes not removed, apply updates, add new
    node_map: dict[str, Node] = {}
    for node in base.nodes:
        if node.id not in removed_node_ids:
            node_map[node.id] = node.model_copy()

    for node in patch.update_nodes:
        node_map[node.id] = node.model_copy()

    for node in patch.add_nodes:
        node_map[node.id] = node.model_copy()

    # Edges: keep base edges not removed, also drop edges orphaned by node removals
    edge_map: dict[str, Edge] = {}
    for edge in base.edges:
        if edge.id in removed_edge_ids:
            continue
        if edge.src in removed_node_ids or edge.dst in removed_node_ids:
            continue  # orphaned by node removal
        edge_map[edge.id] = edge.model_copy()

    for edge in patch.add_edges:
        edge_map[edge.id] = edge.model_copy()

    new_graph = CogGraph(
        project_id=base.project_id,
        document_ids=list(base.document_ids),
        nodes=list(node_map.values()),
        edges=list(edge_map.values()),
        meta=base.meta.model_copy(),
        parent_id=base.id,
    )

    # Auto-verify: provenance present + schema valid (we got here)
    patch.verification_status = VerificationStatus.auto

    record = PatchRecord(
        patch=patch,
        resulting_graph_id=new_graph.id,
        accepted=True,
    )
    return new_graph, record


def diff_graphs(old: CogGraph, new: CogGraph) -> dict:
    """Compute a structural diff between two CogGraphs.

    Useful for showing what a patch changed.
    """
    old_nodes = {n.id: n for n in old.nodes}
    new_nodes = {n.id: n for n in new.nodes}
    old_edges = {e.id: e for e in old.edges}
    new_edges = {e.id: e for e in new.edges}

    added_nodes = [n for nid, n in new_nodes.items() if nid not in old_nodes]
    removed_nodes = [n for nid, n in old_nodes.items() if nid not in new_nodes]
    updated_nodes = [
        new_nodes[nid]
        for nid in new_nodes
        if nid in old_nodes and old_nodes[nid] != new_nodes[nid]
    ]

    added_edges = [e for eid, e in new_edges.items() if eid not in old_edges]
    removed_edges = [e for eid, e in old_edges.items() if eid not in new_edges]

    return {
        "added_nodes": [n.model_dump() for n in added_nodes],
        "removed_nodes": [n.model_dump() for n in removed_nodes],
        "updated_nodes": [n.model_dump() for n in updated_nodes],
        "added_edges": [e.model_dump() for e in added_edges],
        "removed_edges": [e.model_dump() for e in removed_edges],
    }
