"""Graph↔prose bidirectional sync.

Keeps the document editor and the CogGraph in sync:
- Edit document → extract changes → propose GraphPatch
- Edit graph → update document to reflect graph changes

The sync is bidirectional but not symmetric:
- Doc→Graph: extract new entities/claims from edited text, propose as patch
- Graph→Doc: when a node is edited (label, content), update the corresponding
  text span in the document

Conflict resolution: the graph is the source of truth for structure.
The document is the source of truth for prose. When both change,
the user decides which to keep.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from jarword_core.graph.models import (
    CogGraph,
    GraphPatch,
    Node,
)

logger = logging.getLogger(__name__)


# ─── Sync Result ─────────────────────────────────────────────────────────


@dataclass
class SyncResult:
    """Result of a sync operation."""
    patches: list[GraphPatch] = field(default_factory=list)
    doc_changes: list[DocChange] = field(default_factory=list)
    conflicts: list[SyncConflict] = field(default_factory=list)
    summary: str = ""


@dataclass
class DocChange:
    """A change to apply to the document."""
    change_type: str  # "replace", "insert", "delete"
    char_start: int
    char_end: int
    old_text: str
    new_text: str
    node_id: str | None = None
    reason: str = ""


@dataclass
class SyncConflict:
    """A conflict between doc and graph changes."""
    node_id: str
    doc_text: str
    graph_label: str
    description: str


# ─── Doc→Graph Sync ──────────────────────────────────────────────────────


class DocToGraphSync:
    """Syncs document edits to the graph.

    When the user edits the document, this module:
    1. Identifies which text spans correspond to existing graph nodes (via provenance)
    2. Detects new entities/claims in the edited text
    3. Detects removed entities (text that was deleted)
    4. Proposes a GraphPatch with the changes
    """

    def __init__(self, graph: CogGraph, extractor: Any | None = None):
        self.graph = graph
        self.extractor = extractor  # optional LLM extractor for new entities

    def sync_edit(
        self,
        old_text: str,
        new_text: str,
        document_id: str = "doc1",
    ) -> SyncResult:
        """Analyze a text edit and propose graph changes."""
        result = SyncResult()

        # 1. Find nodes whose provenance points to the edited region
        affected_nodes = self._find_affected_nodes(old_text, new_text, document_id)
        if not affected_nodes:
            result.summary = "No graph nodes affected by this edit"
            return result

        # 2. For each affected node, check if its label/content still exists in the new text
        for node, old_span in affected_nodes:
            old_snippet = old_text[old_span[0]:old_span[1]]
            if old_snippet not in new_text:
                # The text was changed — check if the label still appears
                if node.label and node.label in new_text:
                    # Label still exists, just the snippet changed — update provenance
                    result.doc_changes.append(DocChange(
                        change_type="replace",
                        char_start=old_span[0],
                        char_end=old_span[1],
                        old_text=old_snippet,
                        new_text=node.label,
                        node_id=node.id,
                        reason="Label preserved, snippet updated",
                    ))
                else:
                    # Label was removed from the text — mark node for removal or update
                    result.conflicts.append(SyncConflict(
                        node_id=node.id,
                        doc_text=old_snippet,
                        graph_label=node.label,
                        description=f"Node '{node.label}' no longer appears in the edited text",
                    ))

        # 3. Detect new entities in the added text
        added_text = self._diff_added(old_text, new_text)
        if added_text and self.extractor:
            new_nodes = self._extract_new_entities(added_text, document_id)
            if new_nodes:
                patch = GraphPatch(
                    base_id=self.graph.id,
                    author="doc-sync",
                    intent="add",
                    reason=f"Extracted from document edit: {added_text[:50]}...",
                    add_nodes=new_nodes,
                )
                result.patches.append(patch)

        result.summary = f"Found {len(affected_nodes)} affected nodes, {len(result.conflicts)} conflicts, {len(result.patches)} patches"
        return result

    def _find_affected_nodes(
        self, old_text: str, new_text: str, document_id: str,
    ) -> list[tuple[Node, tuple[int, int]]]:
        """Find nodes whose provenance points to the edited text."""
        affected: list[tuple[Node, tuple[int, int]]] = []
        for node in self.graph.nodes:
            for prov in node.provenance:
                if prov.document_id != document_id:
                    continue
                # Check if this node's span is in the edited region
                if prov.char_start < len(old_text) and prov.char_end <= len(old_text):
                    affected.append((node, (prov.char_start, prov.char_end)))
        return affected

    def _diff_added(self, old_text: str, new_text: str) -> str:
        """Extract text that was added in the edit."""
        # Simple approach: find common prefix and suffix, the middle is the diff
        if not old_text:
            return new_text
        if not new_text:
            return ""

        # Find common prefix
        prefix_len = 0
        for i in range(min(len(old_text), len(new_text))):
            if old_text[i] != new_text[i]:
                break
            prefix_len = i + 1

        # Find common suffix
        suffix_len = 0
        for i in range(1, min(len(old_text), len(new_text)) + 1):
            if old_text[-i] != new_text[-i]:
                break
            suffix_len = i

        added = new_text[prefix_len:len(new_text) - suffix_len if suffix_len else len(new_text)]
        return added.strip()

    def _extract_new_entities(self, text: str, document_id: str) -> list[Node]:
        """Extract new entities from text using the extractor (if available)."""
        if not self.extractor:
            return []
        try:
            # The extractor should return nodes
            result = self.extractor.extract(text)
            if hasattr(result, "nodes"):
                return result.nodes
            return []
        except Exception as e:
            logger.warning(f"Entity extraction failed: {e}")
            return []


# ─── Graph→Doc Sync ──────────────────────────────────────────────────────


class GraphToDocSync:
    """Syncs graph changes to the document.

    When a node is edited (label/content changed, node removed, node added),
    this module generates the corresponding document changes.
    """

    def __init__(self, graph: CogGraph, document_text: str = "", document_id: str = "doc1"):
        self.graph = graph
        self.document_text = document_text
        self.document_id = document_id

    def sync_node_edit(self, old_node: Node, new_node: Node) -> DocChange | None:
        """Generate a document change for a node edit."""
        # Find the node's text span in the document
        prov = next(
            (p for p in old_node.provenance if p.document_id == self.document_id),
            None,
        )
        if not prov:
            return None

        if old_node.label != new_node.label:
            # Label changed — replace old label with new in the document
            return DocChange(
                change_type="replace",
                char_start=prov.char_start,
                char_end=prov.char_end,
                old_text=prov.snippet,
                new_text=new_node.label,
                node_id=new_node.id,
                reason=f"Node label changed: '{old_node.label}' → '{new_node.label}'",
            )
        return None

    def sync_node_removal(self, node: Node) -> DocChange | None:
        """Generate a document change for a node removal."""
        prov = next(
            (p for p in node.provenance if p.document_id == self.document_id),
            None,
        )
        if not prov:
            return None

        return DocChange(
            change_type="delete",
            char_start=prov.char_start,
            char_end=prov.char_end,
            old_text=prov.snippet,
            new_text="",
            node_id=node.id,
            reason=f"Node '{node.label}' was removed from the graph",
        )

    def sync_node_addition(self, node: Node) -> DocChange | None:
        """Generate a document change for a node addition (insert text)."""
        if not node.label:
            return None

        # Insert at the end of the document
        insert_pos = len(self.document_text)
        return DocChange(
            change_type="insert",
            char_start=insert_pos,
            char_end=insert_pos,
            old_text="",
            new_text=f"\n\n{node.label}",
            node_id=node.id,
            reason=f"New node '{node.label}' added to the graph",
        )

    def sync_patch(self, patch: GraphPatch) -> list[DocChange]:
        """Apply a graph patch and generate all corresponding document changes."""
        changes: list[DocChange] = []

        # Build a lookup of current nodes
        node_map = {n.id: n for n in self.graph.nodes}

        for node_id in patch.remove_node_ids:
            node = node_map.get(node_id)
            if node:
                change = self.sync_node_removal(node)
                if change:
                    changes.append(change)

        for node in patch.add_nodes:
            change = self.sync_node_addition(node)
            if change:
                changes.append(change)

        for update in patch.update_nodes:
            old_node = node_map.get(update.id)
            if old_node:
                change = self.sync_node_edit(old_node, update)
                if change:
                    changes.append(change)

        return changes


# ─── Bidirectional Sync Manager ──────────────────────────────────────────


class BidirectionalSync:
    """Manages bidirectional sync between document and graph.

    Tracks which side initiated a change to avoid feedback loops.
    """

    def __init__(self, graph: CogGraph, document_text: str = "", document_id: str = "doc1"):
        self.graph = graph
        self.document_text = document_text
        self.document_id = document_id
        self.doc_to_graph = DocToGraphSync(graph)
        self.graph_to_doc = GraphToDocSync(graph, document_text, document_id)
        self._applying_doc_change = False
        self._applying_graph_change = False

    def on_document_edit(self, old_text: str, new_text: str) -> SyncResult:
        """Called when the user edits the document."""
        if self._applying_graph_change:
            # This edit was triggered by a graph change — don't sync back
            return SyncResult(summary="Skipping sync (graph-initiated change)")
        self._applying_doc_change = True
        try:
            result = self.doc_to_graph.sync_edit(old_text, new_text, self.document_id)
            self.document_text = new_text
            return result
        finally:
            self._applying_doc_change = False

    def on_graph_patch(self, patch: GraphPatch) -> list[DocChange]:
        """Called when a graph patch is applied."""
        if self._applying_doc_change:
            # This patch was triggered by a doc change — don't sync back
            return []
        self._applying_graph_change = True
        try:
            changes = self.graph_to_doc.sync_patch(patch)
            # Apply changes to the document text
            for change in sorted(changes, key=lambda c: c.char_start, reverse=True):
                if change.change_type == "replace":
                    self.document_text = (
                        self.document_text[:change.char_start]
                        + change.new_text
                        + self.document_text[change.char_end:]
                    )
                elif change.change_type == "delete":
                    self.document_text = (
                        self.document_text[:change.char_start]
                        + self.document_text[change.char_end:]
                    )
                elif change.change_type == "insert":
                    self.document_text = (
                        self.document_text[:change.char_start]
                        + change.new_text
                        + self.document_text[change.char_start:]
                    )
            return changes
        finally:
            self._applying_graph_change = False
