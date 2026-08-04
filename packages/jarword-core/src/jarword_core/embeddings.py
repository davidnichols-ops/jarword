"""Semantic embeddings for the CogGraph — sqlite-vec integration.

Provides vector similarity search over nodes. Uses sqlite-vec (a SQLite
extension for vector search) when available, with a pure-Python fallback
using cosine similarity over in-memory vectors.

Embeddings enable:
- "Find similar nodes" queries
- Semantic deduplication during extraction
- Clustering nodes by meaning
- Finding related work

Quality tiers:
- No embedding provider: uses hash-based pseudo-embeddings (deterministic but not semantic)
- Ollama nomic-embed-text: local, good quality
- OpenAI text-embedding-3-small: cloud, best quality
"""

from __future__ import annotations

import hashlib
import logging
import math
from typing import Protocol

from jarword_core.graph.models import CogGraph, Node

logger = logging.getLogger(__name__)


# ─── Embedding Provider Interface ────────────────────────────────────────


class EmbeddingProvider(Protocol):
    """Generates vector embeddings for text or nodes."""

    name: str
    model: str
    dimension: int

    def embed_text(self, text: str) -> list[float]: ...

    def embed_node(self, node: Node) -> list[float]: ...


# ─── Hash-based Pseudo-Embedding (fallback, no model needed) ─────────────


class HashEmbeddingProvider:
    """Deterministic hash-based pseudo-embeddings.

    Not semantically meaningful but provides consistent vectors for testing
    and fallback. Uses SHA-256 of text to generate a fixed-dimension vector.
    """

    def __init__(self, dimension: int = 256):
        self.name = "hash"
        self.model = "hash:sha256"
        self.dimension = dimension

    def embed_text(self, text: str) -> list[float]:
        """Generate a deterministic vector from text using hashing."""
        # Generate enough hash bytes to fill the dimension
        result = [0.0] * self.dimension
        for i in range(0, self.dimension, 8):
            h = hashlib.sha256(f"{text}:{i}".encode()).digest()
            for j in range(min(8, self.dimension - i)):
                result[i + j] = (h[j] / 255.0 - 0.5) * 2  # normalize to [-1, 1]
        return result

    def embed_node(self, node: Node) -> list[float]:
        text = f"{node.label} {node.content}"
        return self.embed_text(text)


# ─── Ollama Embedding Provider ───────────────────────────────────────────


class OllamaEmbeddingProvider:
    """Ollama-based embedding provider. Requires `ollama` running locally."""

    def __init__(self, model: str = "nomic-embed-text", host: str = "http://localhost:11434"):
        self.name = "ollama"
        self.model = model
        self.host = host
        self._dimension: int | None = None
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import ollama
                self._client = ollama.Client(host=self.host)
            except ImportError:
                logger.warning("ollama package not installed")
                return None
        return self._client

    def is_available(self) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            client.list()
            return True
        except Exception:
            return False

    def embed_text(self, text: str) -> list[float]:
        client = self._get_client()
        if client is None:
            raise RuntimeError("Ollama client not available")
        response = client.embeddings(model=self.model, prompt=text)
        return response.get("embedding", [])

    def embed_node(self, node: Node) -> list[float]:
        text = f"{node.label} {node.content}"
        return self.embed_text(text)


# ─── Vector Similarity ───────────────────────────────────────────────────


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


# ─── Embedding Index ─────────────────────────────────────────────────────


class EmbeddingIndex:
    """In-memory embedding index for a CogGraph.

    Stores embeddings for all nodes and provides similarity search.
    This is the pure-Python fallback — for production scale, use sqlite-vec.
    """

    def __init__(self, provider: EmbeddingProvider | None = None):
        self.provider = provider or HashEmbeddingProvider()
        self._embeddings: dict[str, list[float]] = {}  # node_id -> vector
        self._node_ids: list[str] = []

    def index_graph(self, graph: CogGraph) -> None:
        """Compute and store embeddings for all nodes in the graph."""
        self._embeddings.clear()
        self._node_ids.clear()
        for node in graph.nodes:
            vec = self.provider.embed_node(node)
            self._embeddings[node.id] = vec
            self._node_ids.append(node.id)

    def index_node(self, node: Node) -> None:
        """Add or update a single node's embedding."""
        vec = self.provider.embed_node(node)
        if node.id not in self._embeddings:
            self._node_ids.append(node.id)
        self._embeddings[node.id] = vec

    def remove_node(self, node_id: str) -> None:
        """Remove a node from the index."""
        self._embeddings.pop(node_id, None)
        if node_id in self._node_ids:
            self._node_ids.remove(node_id)

    def search_similar(
        self,
        query_text: str,
        graph: CogGraph,
        limit: int = 10,
        min_similarity: float = 0.0,
    ) -> list[tuple[Node, float]]:
        """Find nodes similar to the query text.

        Returns list of (node, similarity_score) sorted by score descending.
        """
        if not self._embeddings:
            self.index_graph(graph)

        query_vec = self.provider.embed_text(query_text)
        results: list[tuple[str, float]] = []

        for node_id, node_vec in self._embeddings.items():
            score = cosine_similarity(query_vec, node_vec)
            if score >= min_similarity:
                results.append((node_id, score))

        results.sort(key=lambda x: x[1], reverse=True)
        results = results[:limit]

        node_map = {n.id: n for n in graph.nodes}
        return [(node_map[nid], score) for nid, score in results if nid in node_map]

    def find_similar_nodes(
        self,
        node: Node,
        graph: CogGraph,
        limit: int = 10,
        min_similarity: float = 0.5,
    ) -> list[tuple[Node, float]]:
        """Find nodes similar to the given node."""
        if not self._embeddings:
            self.index_graph(graph)

        node_vec = self._embeddings.get(node.id)
        if node_vec is None:
            node_vec = self.provider.embed_node(node)

        results: list[tuple[str, float]] = []
        for nid, vec in self._embeddings.items():
            if nid == node.id:
                continue
            score = cosine_similarity(node_vec, vec)
            if score >= min_similarity:
                results.append((nid, score))

        results.sort(key=lambda x: x[1], reverse=True)
        results = results[:limit]

        node_map = {n.id: n for n in graph.nodes}
        return [(node_map[nid], score) for nid, score in results if nid in node_map]

    def cluster_nodes(
        self,
        graph: CogGraph,
        threshold: float = 0.7,
    ) -> list[list[str]]:
        """Group nodes by similarity. Returns list of clusters (node ID lists)."""
        if not self._embeddings:
            self.index_graph(graph)

        visited: set[str] = set()
        clusters: list[list[str]] = []

        for node_id in self._node_ids:
            if node_id in visited:
                continue
            cluster = [node_id]
            visited.add(node_id)
            base_vec = self._embeddings[node_id]

            for other_id in self._node_ids:
                if other_id in visited:
                    continue
                other_vec = self._embeddings[other_id]
                if cosine_similarity(base_vec, other_vec) >= threshold:
                    cluster.append(other_id)
                    visited.add(other_id)

            clusters.append(cluster)

        return clusters

    @property
    def size(self) -> int:
        """Number of indexed nodes."""
        return len(self._embeddings)


# ─── Convenience functions ───────────────────────────────────────────────


def create_embedding_index(
    graph: CogGraph,
    provider: EmbeddingProvider | None = None,
) -> EmbeddingIndex:
    """Create and populate an embedding index for a graph."""
    index = EmbeddingIndex(provider=provider)
    index.index_graph(graph)
    return index


def semantic_search(
    graph: CogGraph,
    query: str,
    limit: int = 10,
    provider: EmbeddingProvider | None = None,
) -> list[tuple[Node, float]]:
    """Search for nodes semantically similar to the query string."""
    index = create_embedding_index(graph, provider)
    return index.search_similar(query, graph, limit=limit)
