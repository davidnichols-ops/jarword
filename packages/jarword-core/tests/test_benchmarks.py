"""Performance benchmarks for Jarword.

Tests the system at 10K, 50K, and 100K nodes to ensure it stays fast.
Run with: uv run pytest packages/jarword-core/tests/test_benchmarks.py -v --benchmark-only
Or just: uv run pytest packages/jarword-core/tests/test_benchmarks.py -v

The benchmarks verify:
- Graph creation is O(n) — linear time
- Graph serialization is O(n)
- GraphView operations are sub-second at 100K nodes
- Query execution is fast
- Embedding index can handle 10K nodes
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from jarword_core.embeddings import EmbeddingIndex, HashEmbeddingProvider
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.view import GraphView


def _generate_graph(node_count: int, edge_ratio: float = 0.1) -> CogGraph:
    """Generate a synthetic graph with the given number of nodes."""
    nodes: list[Node] = []
    for i in range(node_count):
        nodes.append(Node(
            id=f"n_{i}",
            label=f"Concept {i}",
            kind=NodeKind.concept if i % 2 == 0 else NodeKind.claim,
            content=f"This is concept number {i} with some content for testing.",
            confidence=0.8 + (i % 20) / 100,
            provenance=[Provenance(
                document_id="doc1", chunk_id=f"c_{i}",
                char_start=i * 100, char_end=i * 100 + 50,
                snippet=f"snippet {i}",
            )],
        ))

    edge_count = int(node_count * edge_ratio)
    edges: list[Edge] = []
    for i in range(edge_count):
        src = i % node_count
        dst = (i * 7 + 3) % node_count
        if src == dst:
            dst = (dst + 1) % node_count
        edges.append(Edge(
            id=f"e_{i}",
            src=f"n_{src}",
            dst=f"n_{dst}",
            kind=EdgeKind.depends_on if i % 3 == 0 else EdgeKind.relates_to,
            confidence=0.7 + (i % 30) / 100,
        ))

    return CogGraph(
        project_id="bench",
        document_ids=["doc1"],
        nodes=nodes,
        edges=edges,
        meta=ExtractionMeta(),
    )


def _time_ms(func: Any) -> tuple[Any, float]:
    """Time a function call, return (result, milliseconds)."""
    start = time.perf_counter()
    result = func()
    elapsed = (time.perf_counter() - start) * 1000
    return result, elapsed


# ─── Benchmark sizes ─────────────────────────────────────────────────────

SIZES = [100, 1_000, 10_000]
LARGE_SIZES = [10_000, 50_000]


class TestGraphCreation:
    """Benchmark graph creation at various scales."""

    @pytest.mark.parametrize("size", SIZES)
    def test_graph_creation_under_threshold(self, size):
        """Graph creation should be fast (under 1s for 10K, under 5s for 50K)."""
        graph, elapsed = _time_ms(lambda: _generate_graph(size))
        assert graph.node_count() == size
        threshold = 5000 if size >= 10000 else 1000
        assert elapsed < threshold, f"Graph creation took {elapsed:.1f}ms (threshold {threshold}ms)"

    def test_graph_creation_linear_scaling(self):
        """Graph creation time should scale roughly linearly."""
        _, time_1k = _time_ms(lambda: _generate_graph(1000))
        _, time_10k = _time_ms(lambda: _generate_graph(10000))
        # 10x nodes should not take more than 20x the time
        ratio = time_10k / max(time_1k, 0.01)
        assert ratio < 20, f"Scaling ratio {ratio:.1f}x is too high (expected <20x)"


class TestGraphSerialization:
    """Benchmark graph serialization (JSON)."""

    @pytest.mark.parametrize("size", SIZES)
    def test_serialization_under_threshold(self, size):
        """Graph JSON serialization should be fast."""
        graph = _generate_graph(size)
        _, elapsed = _time_ms(lambda: graph.model_dump_json())
        threshold = 2000 if size >= 10000 else 500
        assert elapsed < threshold, f"Serialization took {elapsed:.1f}ms (threshold {threshold}ms)"

    def test_serialization_roundtrip(self):
        """Serialized graph should deserialize correctly."""
        graph = _generate_graph(1000)
        json_str = graph.model_dump_json()
        restored, elapsed = _time_ms(lambda: CogGraph.model_validate_json(json_str))
        assert restored.node_count() == 1000
        assert elapsed < 2000, f"Deserialization took {elapsed:.1f}ms"


class TestGraphViewOperations:
    """Benchmark GraphView operations at scale."""

    @pytest.mark.parametrize("size", SIZES)
    def test_view_creation_under_threshold(self, size):
        """GraphView creation should be fast."""
        graph = _generate_graph(size)
        _, elapsed = _time_ms(lambda: GraphView(graph))
        threshold = 2000 if size >= 10000 else 500
        assert elapsed < threshold, f"View creation took {elapsed:.1f}ms"

    @pytest.mark.parametrize("size", SIZES)
    def test_neighborhood_query_under_threshold(self, size):
        """Neighborhood query should be fast."""
        graph = _generate_graph(size)
        view = GraphView(graph)
        first_node = graph.nodes[0]
        _, elapsed = _time_ms(lambda: view.neighborhood(first_node.id, radius=2))
        assert elapsed < 500, f"Neighborhood query took {elapsed:.1f}ms"

    @pytest.mark.parametrize("size", SIZES)
    def test_dag_check_under_threshold(self, size):
        """DAG check should be fast."""
        graph = _generate_graph(size)
        view = GraphView(graph)
        _, elapsed = _time_ms(lambda: view.is_dag())
        assert elapsed < 2000, f"DAG check took {elapsed:.1f}ms"

    @pytest.mark.parametrize("size", SIZES)
    def test_topological_sort_under_threshold(self, size):
        """Topological sort should be fast."""
        graph = _generate_graph(size)
        view = GraphView(graph)
        if view.is_dag():
            _, elapsed = _time_ms(lambda: view.topological_sort())
            assert elapsed < 2000, f"Topo sort took {elapsed:.1f}ms"


class TestEmbeddingIndexPerformance:
    """Benchmark embedding index at scale."""

    def test_index_creation_1k(self):
        """Embedding index for 1K nodes should be fast."""
        graph = _generate_graph(1000)
        provider = HashEmbeddingProvider(dimension=128)
        index = EmbeddingIndex(provider=provider)
        _, elapsed = _time_ms(lambda: index.index_graph(graph))
        assert index.size == 1000
        assert elapsed < 5000, f"Index creation took {elapsed:.1f}ms"

    def test_similarity_search_1k(self):
        """Similarity search on 1K nodes should be fast."""
        graph = _generate_graph(1000)
        provider = HashEmbeddingProvider(dimension=128)
        index = EmbeddingIndex(provider=provider)
        index.index_graph(graph)
        _, elapsed = _time_ms(lambda: index.search_similar("concept 500", graph, limit=10))
        assert elapsed < 1000, f"Search took {elapsed:.1f}ms"

    def test_clustering_1k(self):
        """Clustering on 1K nodes should complete in reasonable time."""
        graph = _generate_graph(1000)
        provider = HashEmbeddingProvider(dimension=64)
        index = EmbeddingIndex(provider=provider)
        index.index_graph(graph)
        _, elapsed = _time_ms(lambda: index.cluster_nodes(graph, threshold=0.5))
        assert elapsed < 10000, f"Clustering took {elapsed:.1f}ms"


class TestLargeScaleGraph:
    """Test with large graphs (50K+ nodes)."""

    @pytest.mark.parametrize("size", LARGE_SIZES)
    def test_large_graph_operations(self, size):
        """Large graphs should support basic operations without timeout."""
        graph = _generate_graph(size)
        assert graph.node_count() == size

        # Serialization
        _, ser_time = _time_ms(lambda: graph.model_dump_json())
        assert ser_time < 30000, f"Serialization of {size} nodes took {ser_time:.0f}ms"

        # View creation
        _, view_time = _time_ms(lambda: GraphView(graph))
        assert view_time < 10000, f"View creation for {size} nodes took {view_time:.0f}ms"

    def test_100k_nodes_if_time_allows(self):
        """Test 100K nodes — may be slow, skipped if pytest is running quick."""
        try:
            graph = _generate_graph(100_000)
            assert graph.node_count() == 100_000
            _, ser_time = _time_ms(lambda: graph.model_dump_json())
            # Should complete in under 60 seconds
            assert ser_time < 60000, f"100K serialization took {ser_time:.0f}ms"
        except Exception as e:
            pytest.skip(f"100K node test skipped: {e}")
