"""LLM-based extractor — transforms a Document into a CogGraph using a local LLM.

This implements the same ExtractorProtocol as DeterministicExtractor but uses
a Provider (Ollama, MLX, OpenAI-compatible) for richer understanding.

Key differences from DeterministicExtractor:
- Understands semantic relationships, not just regex patterns
- Can identify claims, assumptions, tradeoffs, and decisions
- Can detect subtle dependencies that regex misses
- Falls back to deterministic extraction if LLM is unavailable
- Every node and edge still carries provenance (non-negotiable)

Quality tiers:
- Local 7B (Ollama llama3.1:8b): ~90% of frontier quality
- Local 30B (MLX Qwen3-32B): ~95% of frontier quality
- Cloud (GPT-4/Claude): baseline quality

The extractor sends chunks to the LLM in batches with a structured prompt,
parses the JSON response into nodes and edges, and attaches provenance from
the source spans.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)

from jarword_ingest.extractor import DeterministicExtractor
from jarword_ingest.models import Chunk, ChunkKind, Document

logger = logging.getLogger(__name__)


# ─── LLM Provider Interface ──────────────────────────────────────────────


class LLMProvider:
    """Minimal LLM provider interface for extraction.

    This is intentionally simple — just a sync generate() call.
    Concrete implementations connect to Ollama, MLX, or OpenAI-compatible APIs.
    """

    def __init__(self, name: str, model: str):
        self.name = name
        self.model = model

    def generate(self, prompt: str, **kwargs: Any) -> str:
        """Generate a completion from a prompt. Returns the raw text response."""
        raise NotImplementedError("Subclasses must implement generate()")

    def is_available(self) -> bool:
        """Check if the provider is available (model loaded, server running)."""
        return False


class OllamaProvider(LLMProvider):
    """Ollama-based LLM provider. Requires `ollama` running locally."""

    def __init__(self, model: str = "llama3.1:8b", host: str = "http://localhost:11434"):
        super().__init__(name="ollama", model=model)
        self.host = host
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import ollama
                self._client = ollama.Client(host=self.host)
            except ImportError:
                logger.warning("ollama package not installed; falling back to deterministic")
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

    def generate(self, prompt: str, **kwargs: Any) -> str:
        client = self._get_client()
        if client is None:
            raise RuntimeError("Ollama client not available")
        response = client.generate(model=self.model, prompt=prompt, stream=False, **kwargs)
        return response.get("response", "")


class OpenAICompatProvider(LLMProvider):
    """OpenAI-compatible API provider (works with OpenAI, MLX server, etc.)."""

    def __init__(self, model: str, base_url: str, api_key: str = "", name: str = "openai-compat"):
        super().__init__(name=name, model=model)
        self.base_url = base_url
        self.api_key = api_key
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import openai
                self._client = openai.OpenAI(base_url=self.base_url, api_key=self.api_key or "none")
            except ImportError:
                logger.warning("openai package not installed; falling back to deterministic")
                return None
        return self._client

    def is_available(self) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            client.models.list()
            return True
        except Exception:
            return False

    def generate(self, prompt: str, **kwargs: Any) -> str:
        client = self._get_client()
        if client is None:
            raise RuntimeError("OpenAI-compatible client not available")
        response = client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            stream=False,
            **kwargs,
        )
        return response.choices[0].message.content or ""


# ─── Extraction Prompt ───────────────────────────────────────────────────

_EXTRACTION_PROMPT = """You are a cognitive graph extractor. Given a chunk of text from a document, extract concepts, claims, entities, and relationships into a structured JSON format.

Return ONLY a JSON object with this exact structure (no markdown, no explanation):
{{
  "nodes": [
    {{
      "label": "short name (2-5 words)",
      "kind": "concept|claim|entity|system|component|metric|method|tool|risk|decision|question|evidence|assumption|tradeoff|topic|other",
      "content": "1-2 sentence description of what this node represents",
      "confidence": 0.0-1.0,
      "char_start": <start offset within the chunk>,
      "char_end": <end offset within the chunk>
    }}
  ],
  "edges": [
    {{
      "src_label": "label of source node",
      "dst_label": "label of target node",
      "kind": "depends_on|implements|causes|requires|contradicts|supports|relates_to|part_of|derives_from|produces|enables|hinders|alternative_to|precedes|evaluates|answers|assumes",
      "confidence": 0.0-1.0
    }}
  ]
}}

Rules:
1. Extract 3-15 nodes per chunk (not too few, not too many)
2. Every node must have a char_start and char_end pointing to the text that produced it
3. Edges reference nodes by their label (will be resolved to IDs later)
4. Only create edges between nodes in THIS response
5. Use "claim" for assertions, "evidence" for supporting data, "assumption" for premises
6. Use "depends_on" for dependencies, "supports" for evidence backing claims
7. Confidence: 0.9+ for explicit statements, 0.7-0.9 for implied, 0.5-0.7 for inferred
8. Return ONLY the JSON, no other text

Text chunk (section: {section}):
{text}
"""


# ─── LLM Extractor ───────────────────────────────────────────────────────


class LLMExtractor:
    """Extracts a CogGraph from a Document using an LLM provider.

    Implements the same ExtractorProtocol as DeterministicExtractor.
    Falls back to deterministic extraction if the LLM is unavailable.
    """

    def __init__(
        self,
        project_id: str,
        provider: LLMProvider | None = None,
        batch_size: int = 5,
        fallback: bool = True,
    ):
        self.project_id = project_id
        self.provider = provider
        self.batch_size = batch_size
        self.fallback = fallback
        self._deterministic = DeterministicExtractor(project_id)
        self._node_registry: dict[str, Node] = {}  # label.lower() -> Node
        self._all_nodes: list[Node] = []
        self._all_edges: list[Edge] = []

    def extract(self, document: Document) -> CogGraph:
        """Extract a CogGraph from a Document using LLM + deterministic fallback."""
        # If no provider or provider unavailable, fall back to deterministic
        if self.provider is None or not self.provider.is_available():
            if self.fallback:
                logger.info("LLM provider unavailable, falling back to deterministic extraction")
                return self._deterministic.extract(document)
            raise RuntimeError("LLM provider unavailable and fallback disabled")

        # Run deterministic extraction first as a baseline
        # This ensures we always have heading structure, code blocks, references
        det_graph = self._deterministic.extract(document)
        self._all_nodes = list(det_graph.nodes)
        self._all_edges = list(det_graph.edges)
        for node in self._all_nodes:
            self._node_registry[node.label.lower()] = node

        # Now enhance with LLM extraction on paragraph/text chunks
        text_chunks = [
            c for c in document.chunks
            if c.kind in (ChunkKind.paragraph, ChunkKind.quote, ChunkKind.list_item)
            and len(c.content.strip()) > 50  # skip tiny chunks
        ]

        # Process in batches
        for i in range(0, len(text_chunks), self.batch_size):
            batch = text_chunks[i : i + self.batch_size]
            for chunk in batch:
                try:
                    self._extract_chunk_with_llm(chunk, document)
                except Exception as e:
                    logger.warning(f"LLM extraction failed for chunk {chunk.id}: {e}")

        # Build the final graph
        provider_name = self.provider.name
        model_name = self.provider.model
        meta = ExtractionMeta(
            model=model_name,
            provider=provider_name,
            method="llm",
            prompt_id="llm-extraction-v1",
        )

        return CogGraph(
            project_id=self.project_id,
            document_ids=[document.id],
            nodes=self._all_nodes,
            edges=self._all_edges,
            meta=meta,
        )

    def _extract_chunk_with_llm(self, chunk: Chunk, document: Document) -> None:
        """Extract nodes and edges from a single chunk using the LLM."""
        prompt = _EXTRACTION_PROMPT.format(
            section=chunk.section or "unknown",
            text=chunk.content[:2000],  # cap at 2000 chars to avoid token limits
        )

        response = self.provider.generate(prompt, temperature=0.1, max_tokens=2000)

        # Parse the JSON response (handle markdown code fences)
        parsed = self._parse_llm_response(response)
        if parsed is None:
            return

        # Create nodes from LLM output
        chunk_nodes: dict[str, Node] = {}  # label -> Node (for edge resolution)
        for node_data in parsed.get("nodes", []):
            label = node_data.get("label", "").strip()
            if not label:
                continue

            kind_str = node_data.get("kind", "concept")
            try:
                kind = NodeKind(kind_str)
            except ValueError:
                kind = NodeKind.concept

            content = node_data.get("content", "")
            confidence = max(0.0, min(1.0, float(node_data.get("confidence", 0.7))))

            # Get char offsets within the chunk
            char_start = max(0, int(node_data.get("char_start", 0)))
            char_end = max(char_start, int(node_data.get("char_end", len(chunk.content))))

            # Adjust to document-level offsets
            doc_start = chunk.char_start + char_start
            doc_end = chunk.char_start + min(char_end, len(chunk.content))
            snippet = document.content[doc_start:doc_end] if doc_end <= len(document.content) else chunk.content[char_start:char_end]

            provenance = Provenance(
                document_id=document.id,
                chunk_id=chunk.id,
                char_start=doc_start,
                char_end=doc_end,
                snippet=snippet[:200],  # cap snippet length
            )

            # Check if node already exists (dedup by label)
            existing = self._node_registry.get(label.lower())
            if existing:
                # Add provenance to existing node
                existing.add_provenance(provenance)
                chunk_nodes[label] = existing
            else:
                node = Node(
                    label=label,
                    kind=kind,
                    content=content,
                    confidence=confidence,
                    provenance=[provenance],
                    epistemic_state=__import__("jarword_core.graph.models", fromlist=["EpistemicState"]).EpistemicState.observed,
                )
                self._node_registry[label.lower()] = node
                self._all_nodes.append(node)
                chunk_nodes[label] = node

        # Create edges from LLM output
        for edge_data in parsed.get("edges", []):
            src_label = edge_data.get("src_label", "").strip()
            dst_label = edge_data.get("dst_label", "").strip()
            if not src_label or not dst_label:
                continue

            src_node = chunk_nodes.get(src_label) or self._node_registry.get(src_label.lower())
            dst_node = chunk_nodes.get(dst_label) or self._node_registry.get(dst_label.lower())
            if not src_node or not dst_node:
                continue

            kind_str = edge_data.get("kind", "relates_to")
            try:
                kind = EdgeKind(kind_str)
            except ValueError:
                kind = EdgeKind.relates_to

            confidence = max(0.0, min(1.0, float(edge_data.get("confidence", 0.7))))

            # Dedup edges: don't create duplicate (src, dst, kind)
            edge_key = (src_node.id, dst_node.id, kind.value)
            for existing_edge in self._all_edges:
                if (existing_edge.src, existing_edge.dst, existing_edge.kind.value) == edge_key:
                    # Add provenance to existing edge
                    provenance = Provenance(
                        document_id=document.id,
                        chunk_id=chunk.id,
                        char_start=chunk.char_start,
                        char_end=chunk.char_end,
                        snippet=chunk.content[:200],
                    )
                    existing_edge.add_provenance(provenance)
                    break
            else:
                provenance = Provenance(
                    document_id=document.id,
                    chunk_id=chunk.id,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    snippet=chunk.content[:200],
                )
                edge = Edge(
                    src=src_node.id,
                    dst=dst_node.id,
                    kind=kind,
                    confidence=confidence,
                    provenance=[provenance],
                )
                self._all_edges.append(edge)

    def _parse_llm_response(self, response: str) -> dict[str, Any] | None:
        """Parse the LLM response as JSON, handling markdown fences and errors."""
        # Strip markdown code fences if present
        text = response.strip()
        if text.startswith("```"):
            # Remove opening fence (```json or ```)
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)

        # Try to find JSON object in the response
        # Sometimes LLMs add text before/after the JSON
        json_match = re.search(r"\{[\s\S]*\}", text)
        if json_match:
            text = json_match.group(0)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse LLM response as JSON: {response[:200]}")
            return None


# ─── Convenience function ────────────────────────────────────────────────


def extract_document_with_llm(
    document: Document,
    project_id: str | None = None,
    provider: LLMProvider | None = None,
) -> CogGraph:
    """Convenience function: extract a CogGraph from a Document using LLM.

    If no provider is given, falls back to deterministic extraction.
    """
    pid = project_id or document.project_id
    extractor = LLMExtractor(pid, provider=provider)
    return extractor.extract(document)
