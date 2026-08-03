"""Provider abstraction layer — pluggable intelligence for Jarvis Word.

The core system must not care if intelligence comes from:
- A deterministic regex extractor
- A local Ollama model
- An MLX model on Apple Silicon
- An OpenAI-compatible API
- Another agent

This module defines the capability interfaces (Protocols) that providers
implement. The registry allows runtime selection and swapping.

Design principles:
- Protocol-based (structural typing, no inheritance required)
- Sync-first (async-ready via the async methods)
- Stateless providers (state lives in the graph, not the provider)
- Capability-scoped (each provider does ONE thing well)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from jarvis_core.graph.models import CogGraph, Node, Edge


@runtime_checkable
class ExtractionProvider(Protocol):
    """Extracts a CogGraph from raw text.

    This is the primary intelligence interface. Given text (and optional
    context), produce nodes and edges with provenance.
    """

    name: str
    model: str  # e.g. "deterministic", "ollama:llama3.1:8b", "mlx:qwen2.5-7b"

    def extract(self, text: str, document_id: str, **kwargs: Any) -> tuple[list[Node], list[Edge]]:
        """Extract nodes and edges from text.

        Args:
            text: The raw text to extract from.
            document_id: The document being processed.
            **kwargs: Provider-specific options.

        Returns:
            Tuple of (nodes, edges) with provenance attached.
        """
        ...


@runtime_checkable
class ReasoningProvider(Protocol):
    """Generates inferences from an existing CogGraph.

    Given a graph, produce NEW nodes (inferences, hypotheses) and edges
    (supports, contradicts, derives_from) that weren't in the original.
    """

    name: str
    model: str

    def reason(self, graph: CogGraph, **kwargs: Any) -> tuple[list[Node], list[Edge]]:
        """Reason over a graph and produce new nodes/edges.

        Args:
            graph: The current cognitive graph.
            **kwargs: Provider-specific options (e.g. focus_node_id, depth).

        Returns:
            Tuple of (new_nodes, new_edges) to add via GraphPatch.
            New nodes should have epistemic_state=inferred or hypothesized.
        """
        ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Generates vector embeddings for nodes or text.

    Used for semantic search, similarity detection, and clustering.
    """

    name: str
    model: str
    dimension: int

    def embed_text(self, text: str) -> list[float]:
        """Embed a text string into a vector."""
        ...

    def embed_node(self, node: Node) -> list[float]:
        """Embed a node (label + content) into a vector."""
        ...


@runtime_checkable
class VerificationProvider(Protocol):
    """Verifies claims or patches against evidence.

    Given a claim (or patch), check it against the existing graph
    and return a verification result.
    """

    name: str
    model: str

    def verify(self, claim: str, graph: CogGraph, **kwargs: Any) -> VerificationResult:
        """Verify a claim against the graph.

        Args:
            claim: The claim text to verify.
            graph: The graph to check against.
            **kwargs: Provider-specific options.

        Returns:
            VerificationResult with verdict, confidence, and evidence.
        """
        ...


@runtime_checkable
class ContradictionProvider(Protocol):
    """Detects contradictions in a graph.

    More sophisticated than the heuristic in GraphView.detect_contradictions.
    Can use semantic similarity, logical analysis, or LLM reasoning.
    """

    name: str
    model: str

    def detect(self, graph: CogGraph, **kwargs: Any) -> list[Contradiction]:
        """Detect contradictions in the graph.

        Returns:
            List of Contradiction objects with the conflicting nodes
            and a conflict score.
        """
        ...


@dataclass
class VerificationResult:
    """Result of a verification check."""
    verdict: str  # "verified", "refuted", "uncertain"
    confidence: float
    evidence: list[str] = field(default_factory=list)
    reasoning: str = ""


@dataclass
class Contradiction:
    """A detected contradiction between two nodes."""
    node_a_id: str
    node_b_id: str
    conflict_score: float  # 0-1
    reason: str = ""
    suggested_resolution: str = ""


class ProviderRegistry:
    """Registry for capability providers.

    Allows runtime selection and swapping of providers.
    The system asks for a capability by name and gets the registered provider.
    """

    def __init__(self) -> None:
        self._extraction: dict[str, ExtractionProvider] = {}
        self._reasoning: dict[str, ReasoningProvider] = {}
        self._embedding: dict[str, EmbeddingProvider] = {}
        self._verification: dict[str, VerificationProvider] = {}
        self._contradiction: dict[str, ContradictionProvider] = {}
        # Default provider names per capability
        self._defaults: dict[str, str] = {}

    def register_extraction(self, provider: ExtractionProvider) -> None:
        self._extraction[provider.name] = provider

    def register_reasoning(self, provider: ReasoningProvider) -> None:
        self._reasoning[provider.name] = provider

    def register_embedding(self, provider: EmbeddingProvider) -> None:
        self._embedding[provider.name] = provider

    def register_verification(self, provider: VerificationProvider) -> None:
        self._verification[provider.name] = provider

    def register_contradiction(self, provider: ContradictionProvider) -> None:
        self._contradiction[provider.name] = provider

    def get_extraction(self, name: str | None = None) -> ExtractionProvider | None:
        if name:
            return self._extraction.get(name)
        default = self._defaults.get("extraction")
        if default:
            return self._extraction.get(default)
        # Return first registered
        return next(iter(self._extraction.values()), None)

    def get_reasoning(self, name: str | None = None) -> ReasoningProvider | None:
        if name:
            return self._reasoning.get(name)
        default = self._defaults.get("reasoning")
        if default:
            return self._reasoning.get(default)
        return next(iter(self._reasoning.values()), None)

    def get_embedding(self, name: str | None = None) -> EmbeddingProvider | None:
        if name:
            return self._embedding.get(name)
        default = self._defaults.get("embedding")
        if default:
            return self._embedding.get(default)
        return next(iter(self._embedding.values()), None)

    def get_verification(self, name: str | None = None) -> VerificationProvider | None:
        if name:
            return self._verification.get(name)
        default = self._defaults.get("verification")
        if default:
            return self._verification.get(default)
        return next(iter(self._verification.values()), None)

    def get_contradiction(self, name: str | None = None) -> ContradictionProvider | None:
        if name:
            return self._contradiction.get(name)
        default = self._defaults.get("contradiction")
        if default:
            return self._contradiction.get(default)
        return next(iter(self._contradiction.values()), None)

    def set_default(self, capability: str, name: str) -> None:
        self._defaults[capability] = name

    def list_providers(self) -> dict[str, list[str]]:
        return {
            "extraction": list(self._extraction.keys()),
            "reasoning": list(self._reasoning.keys()),
            "embedding": list(self._embedding.keys()),
            "verification": list(self._verification.keys()),
            "contradiction": list(self._contradiction.keys()),
        }


# Global registry
_default_registry: ProviderRegistry | None = None


def get_registry() -> ProviderRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = ProviderRegistry()
    return _default_registry
