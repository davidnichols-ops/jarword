"""Tests for the LLM-based extractor.

Tests cover:
1. Fallback to deterministic when no provider available
2. Parsing LLM JSON responses (with and without markdown fences)
3. Node creation from LLM output with provenance
4. Edge creation and deduplication
5. Integration with existing deterministic nodes
6. Mock provider for deterministic testing
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from jarword_core.graph.models import EdgeKind, EpistemicState, NodeKind
from jarword_ingest.llm_extractor import (
    LLMExtractor,
    LLMProvider,
    extract_document_with_llm,
)
from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

# ─── Mock Provider ───────────────────────────────────────────────────────


class MockLLMProvider(LLMProvider):
    """Mock LLM provider that returns predetermined JSON responses."""

    def __init__(self, responses: list[str] | None = None):
        super().__init__(name="mock", model="mock:test")
        self._responses = responses or []
        self._call_count = 0
        self._available = True

    def is_available(self) -> bool:
        return self._available

    def generate(self, prompt: str, **kwargs: Any) -> str:
        if self._call_count < len(self._responses):
            resp = self._responses[self._call_count]
            self._call_count += 1
            return resp
        # Default: return empty extraction
        return json.dumps({"nodes": [], "edges": []})


class UnavailableProvider(LLMProvider):
    """Provider that is never available — tests fallback."""

    def __init__(self):
        super().__init__(name="unavailable", model="none")

    def is_available(self) -> bool:
        return False

    def generate(self, prompt: str, **kwargs: Any) -> str:
        raise RuntimeError("Provider unavailable")


# ─── Fixtures ────────────────────────────────────────────────────────────


@pytest.fixture
def sample_document() -> Document:
    """Create a sample document with a few chunks."""
    content = """# Introduction to Neural Networks

Neural networks are computational models inspired by biological neurons.
They depend on backpropagation for training.

## Training

The training process requires a dataset and a loss function.
Backpropagation computes gradients for each layer.
"""
    chunks = [
        Chunk(
            id="c1",
            document_id="doc1",
            kind=ChunkKind.heading,
            content="Introduction to Neural Networks",
            char_start=0,
            char_end=30,
            section="Introduction to Neural Networks",
            section_level=1,
        ),
        Chunk(
            id="c2",
            document_id="doc1",
            kind=ChunkKind.paragraph,
            content="Neural networks are computational models inspired by biological neurons. They depend on backpropagation for training.",
            char_start=32,
            char_end=130,
            section="Introduction to Neural Networks",
            section_level=1,
        ),
        Chunk(
            id="c3",
            document_id="doc1",
            kind=ChunkKind.heading,
            content="Training",
            char_start=132,
            char_end=142,
            section="Introduction to Neural Networks > Training",
            section_level=2,
        ),
        Chunk(
            id="c4",
            document_id="doc1",
            kind=ChunkKind.paragraph,
            content="The training process requires a dataset and a loss function. Backpropagation computes gradients for each layer.",
            char_start=144,
            char_end=240,
            section="Introduction to Neural Networks > Training",
            section_level=2,
        ),
    ]
    return Document(
        id="doc1",
        project_id="proj1",
        filename="test.md",
        format=DocumentFormat.md,
        content=content,
        chunks=chunks,
    )


@pytest.fixture
def llm_response_with_nodes() -> str:
    """A sample LLM response with nodes and edges."""
    return json.dumps({
        "nodes": [
            {
                "label": "Neural Networks",
                "kind": "concept",
                "content": "Computational models inspired by biological neurons",
                "confidence": 0.95,
                "char_start": 0,
                "char_end": 40,
            },
            {
                "label": "Backpropagation",
                "kind": "method",
                "content": "Training algorithm for neural networks",
                "confidence": 0.9,
                "char_start": 70,
                "char_end": 85,
            },
        ],
        "edges": [
            {
                "src_label": "Neural Networks",
                "dst_label": "Backpropagation",
                "kind": "depends_on",
                "confidence": 0.85,
            },
        ],
    })


@pytest.fixture
def llm_response_with_markdown_fence() -> str:
    """LLM response wrapped in markdown code fences."""
    return f"""```json
{json.dumps({
    "nodes": [
        {
            "label": "Training Process",
            "kind": "method",
            "content": "The process of training a model",
            "confidence": 0.8,
            "char_start": 0,
            "char_end": 30,
        }
    ],
    "edges": []
})}
```"""


# ─── Tests ───────────────────────────────────────────────────────────────


class TestLLMExtractorFallback:
    """Tests for fallback behavior when LLM is unavailable."""

    def test_falls_back_to_deterministic_when_no_provider(self, sample_document):
        """When no provider is given, should fall back to deterministic."""
        extractor = LLMExtractor("proj1", provider=None, fallback=True)
        graph = extractor.extract(sample_document)

        # Should still produce a graph (from deterministic extraction)
        assert graph.node_count() > 0
        # Meta should say deterministic
        assert graph.meta.method == "deterministic"

    def test_falls_back_when_provider_unavailable(self, sample_document):
        """When provider.is_available() returns False, should fall back."""
        provider = UnavailableProvider()
        extractor = LLMExtractor("proj1", provider=provider, fallback=True)
        graph = extractor.extract(sample_document)

        assert graph.node_count() > 0
        assert graph.meta.method == "deterministic"

    def test_raises_when_fallback_disabled_and_no_provider(self, sample_document):
        """When fallback=False and no provider, should raise."""
        extractor = LLMExtractor("proj1", provider=None, fallback=False)
        with pytest.raises(RuntimeError, match="LLM provider unavailable"):
            extractor.extract(sample_document)


class TestLLMResponseParsing:
    """Tests for parsing LLM JSON responses."""

    def test_parse_clean_json(self, sample_document, llm_response_with_nodes):
        """Should parse clean JSON response correctly."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        extractor.extract(sample_document)

        # Check that LLM nodes were added
        labels = [n.label for n in extractor._all_nodes]
        assert "Neural Networks" in labels
        assert "Backpropagation" in labels

    def test_parse_markdown_fenced_json(self, sample_document, llm_response_with_markdown_fence):
        """Should parse JSON wrapped in markdown code fences."""
        provider = MockLLMProvider(responses=[llm_response_with_markdown_fence])
        extractor = LLMExtractor("proj1", provider=provider)
        extractor.extract(sample_document)

        labels = [n.label for n in extractor._all_nodes]
        assert "Training Process" in labels

    def test_parse_invalid_json_returns_none(self, sample_document):
        """Should handle invalid JSON gracefully."""
        extractor = LLMExtractor("proj1", provider=MockLLMProvider(responses=["not json at all"]))
        result = extractor._parse_llm_response("not json at all")
        assert result is None

    def test_parse_json_with_surrounding_text(self, sample_document):
        """Should extract JSON from text with surrounding content."""
        response = f'Here is the result:\n{json.dumps({"nodes": [], "edges": []})}\nDone!'
        extractor = LLMExtractor("proj1", provider=MockLLMProvider())
        result = extractor._parse_llm_response(response)
        assert result is not None
        assert "nodes" in result
        assert "edges" in result


class TestLLMNodeCreation:
    """Tests for node creation from LLM output."""

    def test_nodes_have_provenance(self, sample_document, llm_response_with_nodes):
        """Every LLM-extracted node must have provenance."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        llm_nodes = [n for n in graph.nodes if n.label == "Neural Networks"]
        assert len(llm_nodes) == 1
        assert len(llm_nodes[0].provenance) > 0
        prov = llm_nodes[0].provenance[0]
        assert prov.document_id == "doc1"
        assert prov.char_start >= 0
        assert prov.char_end > prov.char_start

    def test_nodes_have_correct_kind(self, sample_document, llm_response_with_nodes):
        """Nodes should have the kind specified by the LLM."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_node = next(n for n in graph.nodes if n.label == "Neural Networks")
        assert nn_node.kind == NodeKind.concept

        bp_node = next(n for n in graph.nodes if n.label == "Backpropagation")
        assert bp_node.kind == NodeKind.method

    def test_nodes_have_confidence(self, sample_document, llm_response_with_nodes):
        """Nodes should have the confidence specified by the LLM."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_node = next(n for n in graph.nodes if n.label == "Neural Networks")
        assert nn_node.confidence == 0.95

    def test_nodes_are_observed_epistemic_state(self, sample_document, llm_response_with_nodes):
        """LLM-extracted nodes should be 'observed' (directly from source)."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_node = next(n for n in graph.nodes if n.label == "Neural Networks")
        assert nn_node.epistemic_state == EpistemicState.observed

    def test_node_dedup_by_label(self, sample_document):
        """If LLM returns same label twice, should dedup and add provenance."""
        response = json.dumps({
            "nodes": [
                {"label": "Neural Networks", "kind": "concept", "content": "test", "confidence": 0.9, "char_start": 0, "char_end": 20},
            ],
            "edges": [],
        })
        # Two responses with the same node label
        provider = MockLLMProvider(responses=[response, response])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_nodes = [n for n in graph.nodes if n.label == "Neural Networks"]
        assert len(nn_nodes) == 1  # deduped
        # Should have provenance from both extractions
        assert len(nn_nodes[0].provenance) >= 2


class TestLLMEdgeCreation:
    """Tests for edge creation from LLM output."""

    def test_edges_created_correctly(self, sample_document, llm_response_with_nodes):
        """Edges should be created between LLM-extracted nodes."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_node = next(n for n in graph.nodes if n.label == "Neural Networks")
        bp_node = next(n for n in graph.nodes if n.label == "Backpropagation")

        dep_edges = [
            e for e in graph.edges
            if e.src == nn_node.id and e.dst == bp_node.id and e.kind == EdgeKind.depends_on
        ]
        assert len(dep_edges) == 1
        assert dep_edges[0].confidence == 0.85

    def test_edges_have_provenance(self, sample_document, llm_response_with_nodes):
        """Edges should have provenance."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        nn_node = next(n for n in graph.nodes if n.label == "Neural Networks")
        bp_node = next(n for n in graph.nodes if n.label == "Backpropagation")

        dep_edges = [
            e for e in graph.edges
            if e.src == nn_node.id and e.dst == bp_node.id
        ]
        assert len(dep_edges) >= 1
        assert len(dep_edges[0].provenance) > 0

    def test_edge_dedup(self, sample_document):
        """Duplicate edges (same src, dst, kind) should be deduped."""
        response = json.dumps({
            "nodes": [
                {"label": "Node A", "kind": "concept", "content": "test", "confidence": 0.9, "char_start": 0, "char_end": 10},
                {"label": "Node B", "kind": "concept", "content": "test", "confidence": 0.9, "char_start": 10, "char_end": 20},
            ],
            "edges": [
                {"src_label": "Node A", "dst_label": "Node B", "kind": "depends_on", "confidence": 0.8},
            ],
        })
        # Same response twice — should dedup the edge
        provider = MockLLMProvider(responses=[response, response])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        a_node = next(n for n in graph.nodes if n.label == "Node A")
        b_node = next(n for n in graph.nodes if n.label == "Node B")

        dep_edges = [
            e for e in graph.edges
            if e.src == a_node.id and e.dst == b_node.id and e.kind == EdgeKind.depends_on
        ]
        assert len(dep_edges) == 1  # deduped

    def test_invalid_edge_kind_falls_back_to_relates_to(self, sample_document):
        """Invalid edge kinds should default to relates_to."""
        response = json.dumps({
            "nodes": [
                {"label": "X", "kind": "concept", "content": "test", "confidence": 0.9, "char_start": 0, "char_end": 5},
                {"label": "Y", "kind": "concept", "content": "test", "confidence": 0.9, "char_start": 5, "char_end": 10},
            ],
            "edges": [
                {"src_label": "X", "dst_label": "Y", "kind": "invalid_kind", "confidence": 0.5},
            ],
        })
        provider = MockLLMProvider(responses=[response])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        x_node = next(n for n in graph.nodes if n.label == "X")
        y_node = next(n for n in graph.nodes if n.label == "Y")

        edges = [e for e in graph.edges if e.src == x_node.id and e.dst == y_node.id]
        assert len(edges) == 1
        assert edges[0].kind == EdgeKind.relates_to


class TestLLMExtractorIntegration:
    """Integration tests for LLM extractor with deterministic baseline."""

    def test_llm_enhances_deterministic(self, sample_document, llm_response_with_nodes):
        """LLM extraction should ADD to deterministic extraction, not replace it."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        # Should have deterministic nodes (headings) AND LLM nodes
        labels = [n.label for n in graph.nodes]
        # Deterministic: heading nodes
        assert "Introduction to Neural Networks" in labels
        assert "Training" in labels
        # LLM: extracted nodes
        assert "Neural Networks" in labels
        assert "Backpropagation" in labels

    def test_meta_records_llm_method(self, sample_document, llm_response_with_nodes):
        """Graph meta should record that LLM was used."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        assert graph.meta.method == "llm"
        assert graph.meta.provider == "mock"
        assert graph.meta.model == "mock:test"

    def test_convenience_function_with_provider(self, sample_document, llm_response_with_nodes):
        """extract_document_with_llm should work with a provider."""
        provider = MockLLMProvider(responses=[llm_response_with_nodes])
        graph = extract_document_with_llm(sample_document, provider=provider)
        assert graph.node_count() > 0

    def test_convenience_function_without_provider_falls_back(self, sample_document):
        """extract_document_with_llm should fall back when no provider."""
        graph = extract_document_with_llm(sample_document, provider=None)
        assert graph.node_count() > 0
        assert graph.meta.method == "deterministic"

    def test_empty_llm_response(self, sample_document):
        """Empty LLM response should not crash, just use deterministic."""
        provider = MockLLMProvider(responses=[json.dumps({"nodes": [], "edges": []})])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        # Should still have deterministic nodes
        assert graph.node_count() > 0

    def test_malformed_llm_response(self, sample_document):
        """Malformed LLM response should not crash."""
        provider = MockLLMProvider(responses=["This is not JSON at all!"])
        extractor = LLMExtractor("proj1", provider=provider)
        graph = extractor.extract(sample_document)

        # Should still have deterministic nodes
        assert graph.node_count() > 0
