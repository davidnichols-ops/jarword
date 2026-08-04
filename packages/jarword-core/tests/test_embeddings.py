"""Tests for semantic embeddings and similarity search."""

from __future__ import annotations

import pytest
from jarword_core.embeddings import (
    EmbeddingIndex,
    HashEmbeddingProvider,
    cosine_similarity,
    create_embedding_index,
    semantic_search,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
)

# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def sample_graph() -> CogGraph:
    """Create a sample graph with diverse nodes."""
    nodes = [
        Node(id="n1", label="Neural Networks", kind=NodeKind.concept,
             content="Computational models inspired by biological neurons", confidence=0.9),
        Node(id="n2", label="Deep Learning", kind=NodeKind.concept,
             content="Neural networks with many layers", confidence=0.9),
        Node(id="n3", label="Backpropagation", kind=NodeKind.method,
             content="Training algorithm using gradient descent", confidence=0.85),
        Node(id="n4", label="Database Indexing", kind=NodeKind.method,
             content="Data structure for fast database queries", confidence=0.8),
        Node(id="n5", label="Quantum Computing", kind=NodeKind.concept,
             content="Computing using quantum mechanical phenomena", confidence=0.85),
    ]
    edges = [
        Edge(id="e1", src="n1", dst="n3", kind=EdgeKind.depends_on, confidence=0.8),
        Edge(id="e2", src="n2", dst="n1", kind=EdgeKind.derives_from, confidence=0.9),
    ]
    return CogGraph(
        project_id="proj1", document_ids=["doc1"],
        nodes=nodes, edges=edges,
        meta=ExtractionMeta(),
    )


# ─── HashEmbeddingProvider Tests ─────────────────────────────────────────


class TestHashEmbeddingProvider:
    def test_embed_text_returns_correct_dimension(self):
        provider = HashEmbeddingProvider(dimension=128)
        vec = provider.embed_text("hello world")
        assert len(vec) == 128

    def test_embed_text_is_deterministic(self):
        provider = HashEmbeddingProvider()
        vec1 = provider.embed_text("same text")
        vec2 = provider.embed_text("same text")
        assert vec1 == vec2

    def test_different_texts_different_vectors(self):
        provider = HashEmbeddingProvider()
        vec1 = provider.embed_text("hello")
        vec2 = provider.embed_text("world")
        assert vec1 != vec2

    def test_embed_node_uses_label_and_content(self):
        provider = HashEmbeddingProvider()
        node1 = Node(label="Same", content="content A")
        node2 = Node(label="Same", content="content B")
        vec1 = provider.embed_node(node1)
        vec2 = provider.embed_node(node2)
        assert vec1 != vec2  # different content → different vector

    def test_default_dimension(self):
        provider = HashEmbeddingProvider()
        assert provider.dimension == 256


# ─── Cosine Similarity Tests ─────────────────────────────────────────────


class TestCosineSimilarity:
    def test_identical_vectors(self):
        assert cosine_similarity([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)

    def test_orthogonal_vectors(self):
        assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)

    def test_opposite_vectors(self):
        assert cosine_similarity([1, 0], [-1, 0]) == pytest.approx(-1.0)

    def test_zero_vector(self):
        assert cosine_similarity([0, 0, 0], [1, 2, 3]) == 0.0

    def test_different_dimensions(self):
        assert cosine_similarity([1, 2], [1, 2, 3]) == 0.0


# ─── EmbeddingIndex Tests ────────────────────────────────────────────────


class TestEmbeddingIndex:
    def test_index_graph_populates_embeddings(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        assert index.size == 5

    def test_search_similar_returns_results(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        results = index.search_similar("neural networks", sample_graph, limit=3)
        assert len(results) > 0
        assert all(isinstance(node, Node) for node, _ in results)

    def test_search_similar_respects_limit(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        results = index.search_similar("test", sample_graph, limit=2)
        assert len(results) <= 2

    def test_find_similar_nodes_excludes_self(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        node = sample_graph.nodes[0]
        results = index.find_similar_nodes(node, sample_graph, min_similarity=0.0)
        assert all(n.id != node.id for n, _ in results)

    def test_cluster_nodes_groups_similar(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        clusters = index.cluster_nodes(sample_graph, threshold=0.0)
        # With threshold 0.0, everything might be in one cluster or multiple
        assert len(clusters) > 0
        # All nodes should be in some cluster
        all_clustered = {nid for cluster in clusters for nid in cluster}
        assert len(all_clustered) == 5

    def test_index_node_adds_to_index(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        new_node = Node(id="n6", label="New Concept", content="Something new")
        index.index_node(new_node)
        assert index.size == 6

    def test_remove_node_from_index(self, sample_graph):
        index = EmbeddingIndex()
        index.index_graph(sample_graph)
        index.remove_node("n1")
        assert index.size == 4

    def test_empty_graph_search(self):
        empty_graph = CogGraph(project_id="p", document_ids=[], nodes=[], edges=[])
        index = EmbeddingIndex()
        index.index_graph(empty_graph)
        results = index.search_similar("test", empty_graph)
        assert results == []


# ─── Convenience Function Tests ──────────────────────────────────────────


class TestConvenienceFunctions:
    def test_create_embedding_index(self, sample_graph):
        index = create_embedding_index(sample_graph)
        assert index.size == 5

    def test_semantic_search_returns_nodes(self, sample_graph):
        results = semantic_search(sample_graph, "neural networks", limit=3)
        assert len(results) > 0
        assert all(isinstance(n, Node) for n, _ in results)

    def test_semantic_search_with_custom_provider(self, sample_graph):
        provider = HashEmbeddingProvider(dimension=64)
        results = semantic_search(sample_graph, "test", limit=2, provider=provider)
        assert len(results) <= 2
