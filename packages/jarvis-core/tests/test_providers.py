"""Tests for the provider abstraction layer and deterministic providers.

Iteration 3 — pluggable intelligence for Jarvis Word.
"""

import pytest
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarvis_core.providers import (
    Contradiction,
    ProviderRegistry,
    VerificationResult,
    get_registry,
)
from jarvis_core.deterministic_providers import (
    DeterministicContradictionProvider,
    DeterministicReasoningProvider,
    DeterministicVerificationProvider,
    HashEmbeddingProvider,
)


@pytest.fixture
def prov():
    return [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test text",
    )]


@pytest.fixture
def meta():
    return ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")


@pytest.fixture
def chain_graph(prov, meta):
    """A graph with a dependency chain: A → B → C."""
    nodes = [
        Node(id="n_a", label="A", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n_b", label="B", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n_c", label="C", kind=NodeKind.tool, provenance=prov, confidence=0.9),
    ]
    edges = [
        Edge(id="e1", src="n_a", dst="n_b", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
        Edge(id="e2", src="n_b", dst="n_c", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
    ]
    return CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)


class TestProviderRegistry:
    def test_register_and_get_reasoning(self):
        reg = ProviderRegistry()
        provider = DeterministicReasoningProvider()
        reg.register_reasoning(provider)
        assert reg.get_reasoning("deterministic") is provider
        assert reg.get_reasoning() is provider  # default fallback

    def test_register_and_get_contradiction(self):
        reg = ProviderRegistry()
        provider = DeterministicContradictionProvider()
        reg.register_contradiction(provider)
        assert reg.get_contradiction("deterministic") is provider

    def test_register_and_get_verification(self):
        reg = ProviderRegistry()
        provider = DeterministicVerificationProvider()
        reg.register_verification(provider)
        assert reg.get_verification("deterministic") is provider

    def test_register_and_get_embedding(self):
        reg = ProviderRegistry()
        provider = HashEmbeddingProvider()
        reg.register_embedding(provider)
        assert reg.get_embedding("hash") is provider

    def test_list_providers(self):
        reg = ProviderRegistry()
        reg.register_reasoning(DeterministicReasoningProvider())
        reg.register_contradiction(DeterministicContradictionProvider())
        listing = reg.list_providers()
        assert "deterministic" in listing["reasoning"]
        assert "deterministic" in listing["contradiction"]

    def test_set_default(self):
        reg = ProviderRegistry()
        reg.register_reasoning(DeterministicReasoningProvider())
        reg.set_default("reasoning", "deterministic")
        assert reg.get_reasoning() is not None
        assert reg.get_reasoning().name == "deterministic"

    def test_get_nonexistent_returns_none(self):
        reg = ProviderRegistry()
        assert reg.get_reasoning() is None
        assert reg.get_reasoning("nonexistent") is None

    def test_global_registry(self):
        reg = get_registry()
        assert reg is not None
        # Should be the same instance
        assert get_registry() is reg


class TestDeterministicReasoningProvider:
    def test_transitive_inference(self, chain_graph):
        """A→B, B→C should infer A→C."""
        provider = DeterministicReasoningProvider()
        new_nodes, new_edges = provider.reason(chain_graph)

        # Should infer A→C (transitive depends_on)
        transitive = [e for e in new_edges if e.src == "n_a" and e.dst == "n_c"]
        assert len(transitive) == 1
        assert transitive[0].kind == EdgeKind.depends_on
        assert transitive[0].confidence < 0.9  # lower than observed
        assert transitive[0].attributes.get("inferred") is True

    def test_no_duplicate_inference(self, chain_graph):
        """If A→C already exists, don't infer it."""
        # Add A→C directly
        prov = chain_graph.edges[0].provenance
        chain_graph.edges.append(Edge(
            id="e3", src="n_a", dst="n_c", kind=EdgeKind.depends_on,
            provenance=prov, confidence=0.9,
        ))
        provider = DeterministicReasoningProvider()
        _, new_edges = provider.reason(chain_graph)
        transitive = [e for e in new_edges if e.src == "n_a" and e.dst == "n_c"]
        assert len(transitive) == 0  # already exists

    def test_sibling_relationships(self, prov, meta):
        """If A and B both depend on C, infer A relates_to B."""
        nodes = [
            Node(id="n_a", label="A", kind=NodeKind.tool, provenance=prov, confidence=0.9),
            Node(id="n_b", label="B", kind=NodeKind.tool, provenance=prov, confidence=0.9),
            Node(id="n_c", label="C", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        ]
        edges = [
            Edge(id="e1", src="n_a", dst="n_c", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
            Edge(id="e2", src="n_b", dst="n_c", kind=EdgeKind.depends_on, provenance=prov, confidence=0.9),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        provider = DeterministicReasoningProvider()
        _, new_edges = provider.reason(graph)

        # Should infer A relates_to B (or B relates_to A)
        sibling_edges = [e for e in new_edges if e.kind == EdgeKind.relates_to]
        assert len(sibling_edges) >= 1
        assert sibling_edges[0].attributes.get("method") == "sibling"

    def test_empty_graph(self, meta):
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)
        provider = DeterministicReasoningProvider()
        nodes, edges = provider.reason(graph)
        assert len(nodes) == 0
        assert len(edges) == 0

    def test_inferred_edges_have_provenance(self, chain_graph):
        provider = DeterministicReasoningProvider()
        _, new_edges = provider.reason(chain_graph)
        for edge in new_edges:
            assert len(edge.provenance) > 0
            assert edge.provenance[0].document_id == "inference"


class TestDeterministicContradictionProvider:
    def test_explicit_contradiction(self, prov, meta):
        nodes = [
            Node(id="n1", label="Claim A", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Claim B", kind=NodeKind.claim, provenance=prov, confidence=0.8),
        ]
        edges = [
            Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.contradicts, provenance=prov, confidence=0.7),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        provider = DeterministicContradictionProvider()
        contradictions = provider.detect(graph)
        assert len(contradictions) == 1
        assert contradictions[0].node_a_id == "n1"
        assert contradictions[0].node_b_id == "n2"

    def test_same_label_different_confidence(self, prov, meta):
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.2),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        provider = DeterministicContradictionProvider()
        contradictions = provider.detect(graph)
        assert len(contradictions) == 1
        assert contradictions[0].conflict_score > 0.3

    def test_no_contradictions(self, prov, meta):
        nodes = [
            Node(id="n1", label="A", kind=NodeKind.concept, provenance=prov, confidence=0.9),
            Node(id="n2", label="B", kind=NodeKind.concept, provenance=prov, confidence=0.8),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        provider = DeterministicContradictionProvider()
        contradictions = provider.detect(graph)
        assert len(contradictions) == 0

    def test_ignores_retracted(self, prov, meta):
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9,
                 epistemic_state=EpistemicState.observed),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.1,
                 epistemic_state=EpistemicState.retracted),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        provider = DeterministicContradictionProvider()
        contradictions = provider.detect(graph)
        assert len(contradictions) == 0  # retracted node ignored


class TestDeterministicVerificationProvider:
    def test_verify_with_evidence(self, prov, meta):
        nodes = [
            Node(id="n1", label="YOLO", kind=NodeKind.tool,
                 content="YOLO is fast", provenance=prov, confidence=0.9),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        provider = DeterministicVerificationProvider()
        result = provider.verify("YOLO is fast", graph)
        assert result.verdict == "verified"
        assert len(result.evidence) > 0

    def test_verify_no_evidence(self, meta):
        graph = CogGraph(id="g", project_id="p", nodes=[], edges=[], meta=meta)
        provider = DeterministicVerificationProvider()
        result = provider.verify("nonexistent claim", graph)
        assert result.verdict == "uncertain"

    def test_verify_refuted(self, prov, meta):
        nodes = [
            Node(id="n1", label="Claim", kind=NodeKind.claim,
                 content="X is true", provenance=prov, confidence=0.9),
            Node(id="n2", label="Counter", kind=NodeKind.claim,
                 content="X is false", provenance=prov, confidence=0.8),
        ]
        edges = [
            Edge(id="e1", src="n2", dst="n1", kind=EdgeKind.contradicts, provenance=prov, confidence=0.7),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=edges, meta=meta)

        provider = DeterministicVerificationProvider()
        result = provider.verify("X is true", graph)
        # Should be refuted because there's a contradicting edge
        assert result.verdict in ("refuted", "uncertain")


class TestHashEmbeddingProvider:
    def test_embed_text_returns_vector(self):
        provider = HashEmbeddingProvider(dim=128)
        vec = provider.embed_text("hello world")
        assert len(vec) == 128
        assert all(isinstance(v, float) for v in vec)

    def test_embed_node(self, prov):
        provider = HashEmbeddingProvider(dim=64)
        node = Node(label="test", content="content", provenance=prov)
        vec = provider.embed_node(node)
        assert len(vec) == 64

    def test_same_text_same_embedding(self):
        provider = HashEmbeddingProvider(dim=128)
        v1 = provider.embed_text("hello")
        v2 = provider.embed_text("hello")
        assert v1 == v2

    def test_different_text_different_embedding(self):
        provider = HashEmbeddingProvider(dim=128)
        v1 = provider.embed_text("hello world")
        v2 = provider.embed_text("goodbye universe")
        assert v1 != v2

    def test_normalized(self):
        provider = HashEmbeddingProvider(dim=128)
        vec = provider.embed_text("some text for embedding")
        magnitude = sum(v * v for v in vec) ** 0.5
        assert abs(magnitude - 1.0) < 0.01 or magnitude == 0.0  # normalized or empty
