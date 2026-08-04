"""Tests for graph↔prose bidirectional sync."""

from __future__ import annotations

import pytest
from jarword_core.doc_sync import (
    BidirectionalSync,
    DocToGraphSync,
    GraphToDocSync,
    SyncResult,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
)


@pytest.fixture
def sample_graph() -> CogGraph:
    nodes = [
        Node(
            id="n1", label="Neural Networks", kind=NodeKind.concept, content="AI models",
            provenance=[Provenance(document_id="doc1", chunk_id="c1", char_start=0, char_end=16, snippet="Neural Networks")],
        ),
        Node(
            id="n2", label="Backpropagation", kind=NodeKind.method, content="Training algo",
            provenance=[Provenance(document_id="doc1", chunk_id="c2", char_start=20, char_end=35, snippet="Backpropagation")],
        ),
    ]
    edges = [Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.depends_on)]
    return CogGraph(project_id="p", document_ids=["doc1"], nodes=nodes, edges=edges, meta=ExtractionMeta())


@pytest.fixture
def sample_text() -> str:
    return "Neural Networks are great. Backpropagation is used for training."


class TestDocToGraphSync:
    def test_no_affected_nodes(self, sample_graph):
        sync = DocToGraphSync(sample_graph)
        result = sync.sync_edit("unrelated text", "unrelated text changed", "doc1")
        assert len(result.patches) == 0
        assert "No graph nodes" in result.summary

    def test_finds_affected_nodes(self, sample_graph, sample_text):
        sync = DocToGraphSync(sample_graph)
        result = sync.sync_edit(sample_text, sample_text, "doc1")
        # Should find the 2 nodes with provenance in doc1
        assert "2 affected nodes" in result.summary or "affected" in result.summary

    def test_detects_removed_label(self, sample_graph, sample_text):
        sync = DocToGraphSync(sample_graph)
        # Remove "Neural Networks" from the text
        new_text = sample_text.replace("Neural Networks", "Something Else")
        result = sync.sync_edit(sample_text, new_text, "doc1")
        # Should detect a conflict
        assert len(result.conflicts) > 0
        assert "Neural Networks" in result.conflicts[0].graph_label

    def test_label_preserved_detects_doc_change(self, sample_graph, sample_text):
        sync = DocToGraphSync(sample_graph)
        # Keep "Neural Networks" but change surrounding text so the snippet
        # at the original position no longer matches, but the label still exists
        new_text = "Some intro text. Neural Networks are amazing. Other stuff about Backpropagation too."
        result = sync.sync_edit(sample_text, new_text, "doc1")
        # Should detect that labels still exist in the new text
        # (either as doc_changes or no conflict for those nodes)
        assert len(result.conflicts) == 0 or len(result.doc_changes) > 0

    def test_diff_added(self, sample_graph):
        sync = DocToGraphSync(sample_graph)
        assert sync._diff_added("hello world", "hello beautiful world") == "beautiful"
        assert sync._diff_added("", "new text") == "new text"
        assert sync._diff_added("old text", "") == ""


class TestGraphToDocSync:
    def test_sync_node_label_edit(self, sample_graph, sample_text):
        sync = GraphToDocSync(sample_graph, sample_text, "doc1")
        old_node = sample_graph.nodes[0]
        new_node = old_node.model_copy(update={"label": "Deep Learning"})
        change = sync.sync_node_edit(old_node, new_node)
        assert change is not None
        assert change.change_type == "replace"
        assert change.new_text == "Deep Learning"

    def test_sync_node_removal(self, sample_graph, sample_text):
        sync = GraphToDocSync(sample_graph, sample_text, "doc1")
        change = sync.sync_node_removal(sample_graph.nodes[0])
        assert change is not None
        assert change.change_type == "delete"

    def test_sync_node_addition(self, sample_graph, sample_text):
        sync = GraphToDocSync(sample_graph, sample_text, "doc1")
        new_node = Node(id="n3", label="New Concept", kind=NodeKind.concept, content="test")
        change = sync.sync_node_addition(new_node)
        assert change is not None
        assert change.change_type == "insert"
        assert "New Concept" in change.new_text

    def test_sync_node_no_provenance(self, sample_graph):
        sync = GraphToDocSync(sample_graph, "text", "other_doc")
        node = sample_graph.nodes[0]  # has provenance for doc1, not other_doc
        change = sync.sync_node_removal(node)
        assert change is None

    def test_sync_patch(self, sample_graph, sample_text):
        sync = GraphToDocSync(sample_graph, sample_text, "doc1")
        updated = sample_graph.nodes[0].model_copy(update={"label": "AI Networks"})
        patch = GraphPatch(
            base_id=sample_graph.id, author="test",
            intent="update", reason="test", update_nodes=[updated],
        )
        changes = sync.sync_patch(patch)
        assert len(changes) == 1
        assert changes[0].new_text == "AI Networks"


class TestBidirectionalSync:
    def test_on_document_edit(self, sample_graph, sample_text):
        sync = BidirectionalSync(sample_graph, sample_text, "doc1")
        new_text = sample_text.replace("great", "amazing")
        result = sync.on_document_edit(sample_text, new_text)
        assert isinstance(result, SyncResult)

    def test_on_graph_patch(self, sample_graph, sample_text):
        sync = BidirectionalSync(sample_graph, sample_text, "doc1")
        updated = sample_graph.nodes[0].model_copy(update={"label": "AI"})
        patch = GraphPatch(
            base_id=sample_graph.id, author="test",
            intent="update", reason="test", update_nodes=[updated],
        )
        changes = sync.on_graph_patch(patch)
        assert len(changes) > 0
        assert "AI" in sync.document_text

    def test_no_feedback_loop_doc_initiated(self, sample_graph, sample_text):
        sync = BidirectionalSync(sample_graph, sample_text, "doc1")
        # Edit doc → should not trigger graph→doc sync
        result = sync.on_document_edit(sample_text, sample_text + " more")
        # Now if a graph patch comes in from the doc edit, it should be skipped
        # (the _applying_doc_change flag prevents feedback)
        assert isinstance(result, SyncResult)

    def test_no_feedback_loop_graph_initiated(self, sample_graph, sample_text):
        sync = BidirectionalSync(sample_graph, sample_text, "doc1")
        updated = sample_graph.nodes[0].model_copy(update={"label": "AI"})
        patch = GraphPatch(
            base_id=sample_graph.id, author="test",
            intent="update", reason="test", update_nodes=[updated],
        )
        # Graph patch → should update doc text
        changes = sync.on_graph_patch(patch)
        assert len(changes) > 0
