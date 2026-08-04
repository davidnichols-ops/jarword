"""Tests for grid↔graph bidirectional sync."""

from __future__ import annotations

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    GraphPatch,
    Node,
    NodeKind,
)
from jarword_core.grid_sync import (
    COLUMN_HEADERS,
    COLUMN_MAP,
    BidirectionalGridSync,
    GraphToGridSync,
    GridToGraphSync,
)


@pytest.fixture
def sample_graph() -> CogGraph:
    nodes = [
        Node(id="n1", label="Neural Networks", kind=NodeKind.concept, content="AI models", confidence=0.9),
        Node(id="n2", label="Backpropagation", kind=NodeKind.method, content="Training algo", confidence=0.8),
        Node(id="n3", label="Deep Learning", kind=NodeKind.concept, content="ML technique", confidence=0.85),
    ]
    edges = [
        Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.depends_on),
        Edge(id="e2", src="n3", dst="n1", kind=EdgeKind.relates_to),
    ]
    return CogGraph(project_id="p", document_ids=[], nodes=nodes, edges=edges, meta=ExtractionMeta())


class TestColumnMap:
    def test_column_map_has_all_columns(self):
        assert len(COLUMN_MAP) == 7
        assert COLUMN_MAP[1] == "label"

    def test_column_headers(self):
        assert len(COLUMN_HEADERS) == 7
        assert COLUMN_HEADERS[1] == "Label"


class TestGridToGraphSync:
    def test_sync_cell_edit_label(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=1, old_value="Neural Networks", new_value="Neural Nets", node_id="n1")
        assert len(result.patches) == 1
        assert result.patches[0].update_nodes[0].label == "Neural Nets"

    def test_sync_cell_edit_kind(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=2, old_value="concept", new_value="claim", node_id="n1")
        assert len(result.patches) == 1
        assert result.patches[0].update_nodes[0].kind == NodeKind.claim

    def test_sync_cell_edit_confidence(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=3, old_value=0.9, new_value=0.95, node_id="n1")
        assert len(result.patches) == 1
        assert result.patches[0].update_nodes[0].confidence == 0.95

    def test_sync_cell_edit_content(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=4, old_value="AI models", new_value="AI/ML models", node_id="n1")
        assert len(result.patches) == 1
        assert result.patches[0].update_nodes[0].content == "AI/ML models"

    def test_sync_cell_edit_id_column_rejected(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=0, old_value="n1", new_value="n9", node_id="n1")
        assert len(result.errors) > 0
        assert "Cannot edit ID" in result.errors[0]

    def test_sync_cell_edit_provenance_rejected(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=5, old_value=0, new_value=1, node_id="n1")
        assert len(result.errors) > 0

    def test_sync_cell_edit_invalid_kind(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=2, old_value="concept", new_value="invalid_kind", node_id="n1")
        assert len(result.errors) > 0

    def test_sync_cell_edit_invalid_confidence(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=3, old_value=0.9, new_value=1.5, node_id="n1")
        assert len(result.errors) > 0
        assert "between 0 and 1" in result.errors[0]

    def test_sync_cell_edit_node_not_found(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=0, col=1, old_value="x", new_value="y", node_id="nonexistent")
        assert len(result.errors) > 0

    def test_sync_row_add(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_row_add(label="New Concept", kind="concept", content="test")
        assert len(result.patches) == 1
        assert result.patches[0].add_nodes[0].label == "New Concept"

    def test_sync_row_add_invalid_kind(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_row_add(label="Test", kind="invalid")
        assert len(result.errors) > 0

    def test_sync_row_delete(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_row_delete("n1")
        assert len(result.patches) == 1
        assert "n1" in result.patches[0].remove_node_ids
        # Should also remove connected edges
        assert len(result.patches[0].remove_edge_ids) > 0

    def test_sync_row_delete_not_found(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_row_delete("nonexistent")
        assert len(result.errors) > 0

    def test_sync_cell_edit_by_row_index(self, sample_graph):
        sync = GridToGraphSync(sample_graph)
        result = sync.sync_cell_edit(row=1, col=1, old_value="Backpropagation", new_value="Backprop")
        assert len(result.patches) == 1


class TestGraphToGridSync:
    def test_graph_to_rows(self, sample_graph):
        sync = GraphToGridSync(sample_graph)
        rows = sync.graph_to_rows()
        assert rows[0] == COLUMN_HEADERS
        assert len(rows) == 4  # header + 3 nodes
        assert rows[1][1] == "Neural Networks"

    def test_edges_to_rows(self, sample_graph):
        sync = GraphToGridSync(sample_graph)
        rows = sync.edges_to_rows()
        assert rows[0] == ["Source", "Target", "Kind", "Confidence"]
        assert len(rows) == 3  # header + 2 edges

    def test_stats_to_rows(self, sample_graph):
        sync = GraphToGridSync(sample_graph)
        rows = sync.stats_to_rows()
        assert rows[0] == ["Metric", "Value"]
        assert any(r[0] == "Total Nodes" and r[1] == 3 for r in rows)

    def test_sync_patch_label_change(self, sample_graph):
        sync = GraphToGridSync(sample_graph)
        updated = sample_graph.nodes[0].model_copy(update={"label": "AI"})
        patch = GraphPatch(
            base_id=sample_graph.id, author="test",
            intent="update", reason="test", update_nodes=[updated],
        )
        updates = sync.sync_patch(patch)
        assert len(updates) == 1
        assert updates[0].new_value == "AI"
        assert updates[0].col == 1  # label column


class TestBidirectionalGridSync:
    def test_on_cell_edit(self, sample_graph):
        sync = BidirectionalGridSync(sample_graph)
        result = sync.on_cell_edit(0, 1, "Neural Networks", "Neural Nets", "n1")
        assert len(result.patches) == 1

    def test_on_graph_patch(self, sample_graph):
        sync = BidirectionalGridSync(sample_graph)
        updated = sample_graph.nodes[0].model_copy(update={"label": "AI"})
        patch = GraphPatch(
            base_id=sample_graph.id, author="test",
            intent="update", reason="test", update_nodes=[updated],
        )
        updates = sync.on_graph_patch(patch)
        assert len(updates) > 0

    def test_get_grid_data(self, sample_graph):
        sync = BidirectionalGridSync(sample_graph)
        data = sync.get_grid_data()
        assert "Nodes" in data
        assert "Edges" in data
        assert "Stats" in data
        assert len(data["Nodes"]) == 4  # header + 3 nodes
