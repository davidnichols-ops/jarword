"""Grid↔graph bidirectional sync.

Keeps the Grid Surface (spreadsheet) and the CogGraph in sync:
- Cell edit → GraphPatch (update node label/content/confidence)
- Graph change → grid update (refresh cell values)

The grid is a projection of the graph. Each row represents a node.
Column mapping:
- A: Node ID (hidden, read-only)
- B: Label (editable → updates node.label)
- C: Kind (editable → updates node.kind)
- D: Confidence (editable → updates node.confidence)
- E: Content (editable → updates node.content)
- F: Provenance count (read-only)
- G: Epistemic state (editable → updates node.epistemic_state)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from jarword_core.graph.models import (
    CogGraph,
    EpistemicState,
    GraphPatch,
    Node,
    NodeKind,
)

logger = logging.getLogger(__name__)


# ─── Grid Cell Mapping ───────────────────────────────────────────────────


COLUMN_MAP = {
    0: "id",         # A — read-only
    1: "label",      # B — editable
    2: "kind",       # C — editable (dropdown)
    3: "confidence", # D — editable (0-1)
    4: "content",    # E — editable
    5: "provenance", # F — read-only
    6: "epistemic",  # G — editable (dropdown)
}

COLUMN_HEADERS = ["ID", "Label", "Kind", "Confidence", "Content", "Provenance", "Epistemic"]


# ─── Sync Result ─────────────────────────────────────────────────────────


@dataclass
class GridSyncResult:
    """Result of a grid↔graph sync operation."""
    patches: list[GraphPatch] = field(default_factory=list)
    cell_updates: list[CellUpdate] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    summary: str = ""


@dataclass
class CellUpdate:
    """A cell update to apply to the grid."""
    row: int
    col: int
    old_value: Any
    new_value: Any
    node_id: str | None = None
    reason: str = ""


# ─── Grid→Graph Sync ─────────────────────────────────────────────────────


class GridToGraphSync:
    """Converts grid cell edits to graph patches."""

    def __init__(self, graph: CogGraph):
        self.graph = graph

    def sync_cell_edit(
        self,
        row: int,
        col: int,
        old_value: Any,
        new_value: Any,
        node_id: str | None = None,
    ) -> GridSyncResult:
        """Convert a single cell edit to a graph patch."""
        result = GridSyncResult()

        if col == 0:  # ID column — read-only
            result.errors.append("Cannot edit ID column")
            return result

        field_name = COLUMN_MAP.get(col)
        if not field_name:
            result.errors.append(f"Unknown column {col}")
            return result

        if field_name == "provenance":
            result.errors.append("Cannot edit provenance column")
            return result

        # Find the node
        if not node_id:
            # Try to find by row index (assuming rows match nodes 1:1)
            if row < len(self.graph.nodes):
                node_id = self.graph.nodes[row].id
            else:
                result.errors.append(f"No node at row {row}")
                return result

        node = next((n for n in self.graph.nodes if n.id == node_id), None)
        if not node:
            result.errors.append(f"Node {node_id} not found")
            return result

        # Build the updated node
        updated = node.model_copy()

        if field_name == "label":
            updated.label = str(new_value)
        elif field_name == "kind":
            try:
                updated.kind = NodeKind(new_value)
            except ValueError:
                result.errors.append(f"Invalid node kind: {new_value}")
                return result
        elif field_name == "confidence":
            try:
                updated.confidence = float(new_value)
                if not 0 <= updated.confidence <= 1:
                    result.errors.append("Confidence must be between 0 and 1")
                    return result
            except (ValueError, TypeError):
                result.errors.append(f"Invalid confidence value: {new_value}")
                return result
        elif field_name == "content":
            updated.content = str(new_value)
        elif field_name == "epistemic":
            try:
                updated.epistemic_state = EpistemicState(new_value)
            except ValueError:
                result.errors.append(f"Invalid epistemic state: {new_value}")
                return result

        # Create the patch
        patch = GraphPatch(
            base_id=self.graph.id,
            author="grid-sync",
            intent="update",
            reason=f"Grid edit: {field_name} '{old_value}' → '{new_value}' for node '{node.label}'",
            update_nodes=[updated],
        )
        result.patches.append(patch)
        result.summary = f"Updated {field_name} for node '{node.label}'"
        return result

    def sync_row_add(
        self,
        label: str,
        kind: str = "concept",
        content: str = "",
        confidence: float = 0.5,
    ) -> GridSyncResult:
        """Convert a new row to a graph patch (add node)."""
        result = GridSyncResult()

        try:
            node_kind = NodeKind(kind)
        except ValueError:
            result.errors.append(f"Invalid node kind: {kind}")
            return result

        import uuid
        new_node = Node(
            id=f"n_{uuid.uuid4().hex[:8]}",
            label=label,
            kind=node_kind,
            content=content,
            confidence=confidence,
        )

        patch = GraphPatch(
            base_id=self.graph.id,
            author="grid-sync",
            intent="add",
            reason=f"Added from grid: new {kind} '{label}'",
            add_nodes=[new_node],
        )
        result.patches.append(patch)
        result.summary = f"Added new {kind} node '{label}'"
        return result

    def sync_row_delete(self, node_id: str) -> GridSyncResult:
        """Convert a row deletion to a graph patch (remove node)."""
        result = GridSyncResult()

        node = next((n for n in self.graph.nodes if n.id == node_id), None)
        if not node:
            result.errors.append(f"Node {node_id} not found")
            return result

        # Also remove edges connected to this node
        edge_ids = [e.id for e in self.graph.edges if e.src == node_id or e.dst == node_id]

        patch = GraphPatch(
            base_id=self.graph.id,
            author="grid-sync",
            intent="remove",
            reason=f"Deleted from grid: removed node '{node.label}'",
            remove_node_ids=[node_id],
            remove_edge_ids=edge_ids,
        )
        result.patches.append(patch)
        result.summary = f"Removed node '{node.label}' and {len(edge_ids)} connected edges"
        return result


# ─── Graph→Grid Sync ─────────────────────────────────────────────────────


class GraphToGridSync:
    """Converts graph changes to grid cell updates."""

    def __init__(self, graph: CogGraph):
        self.graph = graph

    def graph_to_rows(self) -> list[list[Any]]:
        """Convert the graph to a 2D array for the grid."""
        rows: list[list[Any]] = [COLUMN_HEADERS]
        for node in self.graph.nodes:
            rows.append([
                node.id,
                node.label,
                node.kind.value,
                node.confidence,
                node.content,
                len(node.provenance),
                node.epistemic_state.value,
            ])
        return rows

    def edges_to_rows(self) -> list[list[Any]]:
        """Convert graph edges to a 2D array for the edges sheet."""
        rows = [["Source", "Target", "Kind", "Confidence"]]
        node_map = {n.id: n.label for n in self.graph.nodes}
        for edge in self.graph.edges:
            rows.append([
                node_map.get(edge.src, edge.src),
                node_map.get(edge.dst, edge.dst),
                edge.kind.value,
                edge.confidence,
            ])
        return rows

    def stats_to_rows(self) -> list[list[Any]]:
        """Convert graph stats to a 2D array for the stats sheet."""
        kind_counts: dict[str, int] = {}
        for node in self.graph.nodes:
            kind_counts[node.kind.value] = kind_counts.get(node.kind.value, 0) + 1

        edge_kind_counts: dict[str, int] = {}
        for edge in self.graph.edges:
            edge_kind_counts[edge.kind.value] = edge_kind_counts.get(edge.kind.value, 0) + 1

        rows = [["Metric", "Value"]]
        rows.append(["Total Nodes", len(self.graph.nodes)])
        rows.append(["Total Edges", len(self.graph.edges)])
        rows.append(["", ""])
        rows.append(["Node Kinds", ""])
        for kind, count in sorted(kind_counts.items()):
            rows.append([kind, count])
        rows.append(["", ""])
        rows.append(["Edge Kinds", ""])
        for kind, count in sorted(edge_kind_counts.items()):
            rows.append([kind, count])
        return rows

    def sync_patch(self, patch: GraphPatch) -> list[CellUpdate]:
        """Convert a graph patch to cell updates."""
        updates: list[CellUpdate] = []

        # Build row index
        row_map = {n.id: i + 1 for i, n in enumerate(self.graph.nodes)}  # +1 for header

        for update_node in patch.update_nodes:
            row = row_map.get(update_node.id)
            if row is None:
                continue
            old_node = next((n for n in self.graph.nodes if n.id == update_node.id), None)
            if not old_node:
                continue

            if old_node.label != update_node.label:
                updates.append(CellUpdate(row=row, col=1, old_value=old_node.label, new_value=update_node.label, node_id=update_node.id))
            if old_node.kind != update_node.kind:
                updates.append(CellUpdate(row=row, col=2, old_value=old_node.kind.value, new_value=update_node.kind.value, node_id=update_node.id))
            if old_node.confidence != update_node.confidence:
                updates.append(CellUpdate(row=row, col=3, old_value=old_node.confidence, new_value=update_node.confidence, node_id=update_node.id))
            if old_node.content != update_node.content:
                updates.append(CellUpdate(row=row, col=4, old_value=old_node.content, new_value=update_node.content, node_id=update_node.id))

        return updates


# ─── Bidirectional Grid Sync ─────────────────────────────────────────────


class BidirectionalGridSync:
    """Manages bidirectional sync between grid and graph."""

    def __init__(self, graph: CogGraph):
        self.graph = graph
        self.grid_to_graph = GridToGraphSync(graph)
        self.graph_to_grid = GraphToGridSync(graph)
        self._applying_grid_change = False
        self._applying_graph_change = False

    def on_cell_edit(self, row: int, col: int, old_value: Any, new_value: Any, node_id: str | None = None) -> GridSyncResult:
        """Called when a grid cell is edited."""
        if self._applying_graph_change:
            return GridSyncResult(summary="Skipping (graph-initiated)")
        self._applying_grid_change = True
        try:
            return self.grid_to_graph.sync_cell_edit(row, col, old_value, new_value, node_id)
        finally:
            self._applying_grid_change = False

    def on_graph_patch(self, patch: GraphPatch) -> list[CellUpdate]:
        """Called when a graph patch is applied."""
        if self._applying_grid_change:
            return []
        self._applying_graph_change = True
        try:
            return self.graph_to_grid.sync_patch(patch)
        finally:
            self._applying_graph_change = False

    def get_grid_data(self) -> dict[str, list[list[Any]]]:
        """Get all grid sheets data."""
        return {
            "Nodes": self.graph_to_grid.graph_to_rows(),
            "Edges": self.graph_to_grid.edges_to_rows(),
            "Stats": self.graph_to_grid.stats_to_rows(),
        }
