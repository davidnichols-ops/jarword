"""Deterministic extractor — transforms a Document into a CogGraph.

This is the "structured cognition" stage of the pipeline. It uses NO LLM.
Instead, it uses lightweight, deterministic methods:

- Headings → concept/topic nodes
- Code blocks → tool/method nodes
- References → evidence nodes
- Capitalized terms and technical patterns → entity nodes
- "X depends on Y" / "X uses Y" / "X requires Y" patterns → dependency edges
- "X implements Y" patterns → implements edges
- Heading hierarchy → part_of edges

Every node and edge carries provenance pointing to the exact source span.
This is what makes the extraction verifiable.

Future LLM extraction will implement the same ExtractorProtocol but use a
Provider for richer understanding. The deterministic extractor is the
baseline that always works, offline, with zero model cost.
"""

from __future__ import annotations

import re
from typing import Protocol

from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)

from jarvis_ingest.models import Chunk, ChunkKind, Document


class ExtractorProtocol(Protocol):
    """The extraction protocol. Both deterministic and LLM extractors implement this."""

    def extract(self, document: Document) -> CogGraph:
        """Transform a Document into a CogGraph."""
        ...


# ─── Patterns for deterministic extraction ──────────────────────────────

# Dependency patterns: "X depends on Y", "X uses Y", "X requires Y"
# Constrained to 1-4 words to prevent catastrophic backtracking on long texts.
_DEPENDS_PATTERNS = [
    re.compile(r"(?i)(\w[\w-]*(?:\s+\w[\w-]*){0,3})\s+(?:depends\s+on|uses|requires|needs)\s+([\w-]+(?:\s+\w[\w-]*){0,3})", re.MULTILINE),
    re.compile(r"(?i)(\w[\w-]*(?:\s+\w[\w-]*){0,3})\s+(?:is\s+built\s+on|is\s+based\s+on)\s+([\w-]+(?:\s+\w[\w-]*){0,3})", re.MULTILINE),
]

# Implements patterns: "X implements Y", "X is an implementation of Y"
_IMPLEMENTS_PATTERNS = [
    re.compile(r"(?i)(\w[\w-]*(?:\s+\w[\w-]*){0,3})\s+implements\s+([\w-]+(?:\s+\w[\w-]*){0,3})", re.MULTILINE),
    re.compile(r"(?i)(\w[\w-]*(?:\s+\w[\w-]*){0,3})\s+is\s+an\s+implementation\s+of\s+([\w-]+(?:\s+\w[\w-]*){0,3})", re.MULTILINE),
]

# Contradiction/support patterns
_CONTRADICTS_PATTERN = re.compile(r"(?i)(?:however|but|contradicts|contrary\s+to|on\s+the\s+other\s+hand)", re.MULTILINE)
_SUPPORTS_PATTERN = re.compile(r"(?i)(?:supports|confirms|validates|demonstrates|proves)", re.MULTILINE)

# Technical entity patterns: CamelCase, ALL_CAPS, version numbers
_CAMEL_CASE = re.compile(r"\b([A-Z][a-z]+[A-Z][a-zA-Z]+)\b")
_ALL_CAPS = re.compile(r"\b([A-Z][A-Z0-9_]{2,})\b")
_VERSIONED_NAME = re.compile(r"\b([A-Z][a-zA-Z]+-?\d+(?:\.\d+)*)\b")  # YOLO11, CoreML, GPT-4
_TECH_KEYWORDS = {
    "api", "sdk", "cli", "gpu", "cpu", "ml", "ai", "llm", "cnn", "rnn",
    "transformer", "encoder", "decoder", "inference", "training", "model",
    "dataset", "pipeline", "framework", "library", "runtime", "compiler",
    "kernel", "tensor", "gradient", "backprop", "embedding", "token",
}

# Metric patterns: "accuracy", "latency", "throughput", numbers with units
_METRIC_PATTERN = re.compile(r"(?i)\b(accuracy|precision|recall|f1|latency|throughput|fps|memory|gpu\s+usage)\b")
_NUMBER_METRIC = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(%|ms|seconds?|gb|mb|fps|hz)")


class DeterministicExtractor:
    """Extracts a CogGraph from a Document using pattern-based methods.

    No LLM. No model. No network. This is the baseline that always works.
    Every node and edge carries provenance to the source span.
    """

    def __init__(self, project_id: str):
        self.project_id = project_id

    def extract(self, document: Document) -> CogGraph:
        nodes: list[Node] = []
        edges: list[Edge] = []
        node_registry: dict[str, Node] = {}  # label -> Node, for dedup

        for chunk in document.chunks:
            # ── Headings → concept/topic nodes ────────────────────────
            if chunk.kind == ChunkKind.heading:
                node = self._make_node(
                    label=chunk.content,
                    kind=NodeKind.topic,
                    chunk=chunk,
                    confidence=0.95,
                )
                self._register(node, node_registry, nodes)

                # Link to parent heading (part_of)
                if chunk.section_level > 1 and " > " in chunk.section:
                    parts = chunk.section.split(" > ")
                    if len(parts) > 1:
                        parent_label = parts[-2]
                        parent_node = node_registry.get(parent_label.lower())
                        if parent_node:
                            edge = self._make_edge(
                                src=node.id, dst=parent_node.id,
                                kind=EdgeKind.part_of,
                                chunk=chunk,
                                confidence=0.9,
                            )
                            edges.append(edge)

            # ── Code blocks → tool/method nodes ──────────────────────
            elif chunk.kind == ChunkKind.code_block:
                lang = chunk.metadata.get("language", "")
                label = f"Code: {lang}" if lang else "Code Block"
                node = self._make_node(
                    label=label,
                    kind=NodeKind.method,
                    chunk=chunk,
                    confidence=0.7,
                    attributes={"language": lang} if lang else {},
                )
                self._register(node, node_registry, nodes)

            # ── References → evidence nodes ──────────────────────────
            elif chunk.kind == ChunkKind.reference:
                ref_url = chunk.metadata.get("url", "")
                ref_id = chunk.metadata.get("ref_id", "")
                node = self._make_node(
                    label=f"Reference [{ref_id}]",
                    kind=NodeKind.evidence,
                    chunk=chunk,
                    confidence=0.9,
                    attributes={"url": ref_url, "ref_id": ref_id},
                )
                self._register(node, node_registry, nodes)

            # ── Paragraphs → extract entities, claims, relations ─────
            elif chunk.kind in (ChunkKind.paragraph, ChunkKind.list_item, ChunkKind.quote):
                # Extract technical entities
                entities = self._extract_entities(chunk)
                for label, kind, start, end in entities:
                    node = self._make_node(
                        label=label,
                        kind=kind,
                        chunk=chunk,
                        confidence=0.6,
                        provenance_override=(start, end),
                    )
                    self._register(node, node_registry, nodes)

                # Extract metrics
                metrics = self._extract_metrics(chunk)
                for label, value, unit, start, end in metrics:
                    node = self._make_node(
                        label=label,
                        kind=NodeKind.metric,
                        chunk=chunk,
                        confidence=0.7,
                        provenance_override=(start, end),
                        attributes={"value": value, "unit": unit},
                    )
                    self._register(node, node_registry, nodes)

                # Extract relations (depends_on, implements)
                relations = self._extract_relations(chunk)
                for src_label, dst_label, rel_kind, start, end in relations:
                    src_node = self._find_or_create(src_label, NodeKind.concept, chunk, node_registry, nodes)
                    dst_node = self._find_or_create(dst_label, NodeKind.concept, chunk, node_registry, nodes)
                    edge = self._make_edge(
                        src=src_node.id, dst=dst_node.id,
                        kind=rel_kind,
                        chunk=chunk,
                        confidence=0.65,
                        provenance_override=(start, end),
                    )
                    edges.append(edge)

                # If the chunk looks like a claim (contains "is", "are", "means", etc.)
                if self._looks_like_claim(chunk.content):
                    node = self._make_node(
                        label=chunk.content[:80] + ("..." if len(chunk.content) > 80 else ""),
                        kind=NodeKind.claim,
                        chunk=chunk,
                        confidence=0.5,
                    )
                    self._register(node, node_registry, nodes)

        # Link heading nodes to entities mentioned in their sections
        self._link_headings_to_entities(document, node_registry, nodes, edges)

        meta = ExtractionMeta(
            model="deterministic",
            provider="deterministic",
            method="deterministic",
            prompt_id="deterministic:v1",
        )

        return CogGraph(
            project_id=self.project_id,
            document_ids=[document.id],
            nodes=nodes,
            edges=edges,
            meta=meta,
        )

    def _make_node(self, label: str, kind: NodeKind, chunk: Chunk,
                   confidence: float, attributes: dict | None = None,
                   provenance_override: tuple[int, int] | None = None) -> Node:
        if provenance_override:
            start, end = provenance_override
            snippet = chunk.content[start:end] if end <= len(chunk.content) else chunk.content
            # Adjust to document-level coordinates
            doc_start = chunk.char_start + start
            doc_end = chunk.char_start + end
        else:
            doc_start = chunk.char_start
            doc_end = chunk.char_end
            snippet = chunk.content

        return Node(
            label=label,
            kind=kind,
            content=chunk.content if kind != NodeKind.topic else label,
            confidence=confidence,
            attributes=attributes or {},
            provenance=[Provenance(
                document_id=chunk.document_id,
                chunk_id=chunk.id,
                char_start=doc_start,
                char_end=doc_end,
                snippet=snippet,
            )],
        )

    def _make_edge(self, src: str, dst: str, kind: EdgeKind, chunk: Chunk,
                   confidence: float, provenance_override: tuple[int, int] | None = None) -> Edge:
        if provenance_override:
            start, end = provenance_override
            snippet = chunk.content[start:end] if end <= len(chunk.content) else chunk.content
            doc_start = chunk.char_start + start
            doc_end = chunk.char_start + end
        else:
            doc_start = chunk.char_start
            doc_end = chunk.char_end
            snippet = chunk.content

        return Edge(
            src=src,
            dst=dst,
            kind=kind,
            confidence=confidence,
            provenance=[Provenance(
                document_id=chunk.document_id,
                chunk_id=chunk.id,
                char_start=doc_start,
                char_end=doc_end,
                snippet=snippet,
            )],
        )

    def _register(self, node: Node, registry: dict[str, Node], nodes: list[Node]) -> None:
        key = node.label.lower()
        if key in registry:
            # Merge: add provenance from this occurrence
            existing = registry[key]
            for p in node.provenance:
                existing.add_provenance(p)
            # Boost confidence slightly (more mentions = more confident)
            existing.confidence = min(1.0, existing.confidence + 0.05)
        else:
            registry[key] = node
            nodes.append(node)

    def _find_or_create(self, label: str, kind: NodeKind, chunk: Chunk,
                        registry: dict[str, Node], nodes: list[Node]) -> Node:
        key = label.lower().strip()
        if key in registry:
            # Add provenance
            for p in self._make_node(label, kind, chunk, 0.5).provenance:
                registry[key].add_provenance(p)
            return registry[key]
        node = self._make_node(label, kind, chunk, 0.5)
        self._register(node, registry, nodes)
        return node

    def _extract_entities(self, chunk: Chunk) -> list[tuple[str, NodeKind, int, int]]:
        """Extract technical entities from a chunk. Returns all occurrences."""
        results: list[tuple[str, NodeKind, int, int]] = []

        # Versioned names (YOLO11, CoreML, GPT-4)
        for m in _VERSIONED_NAME.finditer(chunk.content):
            label = m.group(1)
            results.append((label, NodeKind.tool, m.start(), m.end()))

        # CamelCase (CoreML, TensorFlow)
        for m in _CAMEL_CASE.finditer(chunk.content):
            label = m.group(1)
            if len(label) > 3:
                results.append((label, NodeKind.entity, m.start(), m.end()))

        # ALL_CAPS (API, SDK, GPU) — only if 3+ chars and not common words
        for m in _ALL_CAPS.finditer(chunk.content):
            label = m.group(1)
            if len(label) >= 3 and label not in {"THE", "AND", "FOR", "NOT", "BUT", "ALL", "NEW", "USE", "CAN", "MAY"}:
                results.append((label, NodeKind.entity, m.start(), m.end()))

        return results

    def _extract_metrics(self, chunk: Chunk) -> list[tuple[str, str, str, int, int]]:
        """Extract metric mentions with values."""
        results: list[tuple[str, str, str, int, int]] = []
        seen: set[str] = set()

        for m in _METRIC_PATTERN.finditer(chunk.content):
            label = m.group(1).lower()
            if label not in seen:
                seen.add(label)
                # Try to find a number near this metric
                value, unit = "", ""
                nearby = chunk.content[max(0, m.start()-30):min(len(chunk.content), m.end()+30)]
                num_match = _NUMBER_METRIC.search(nearby)
                if num_match:
                    value = num_match.group(1)
                    unit = num_match.group(2)
                results.append((label, value, unit, m.start(), m.end()))

        return results

    def _extract_relations(self, chunk: Chunk) -> list[tuple[str, str, EdgeKind, int, int]]:
        """Extract dependency and implementation relations."""
        results: list[tuple[str, str, EdgeKind, int, int]] = []

        for pattern in _DEPENDS_PATTERNS:
            for m in pattern.finditer(chunk.content):
                src = m.group(1).strip()
                dst = m.group(2).strip()
                # Clean up trailing words
                dst = re.sub(r"\s+(?:for|to|in|on|with|by|the|a|an)\s.*", "", dst, flags=re.IGNORECASE)
                if src and dst and len(src) > 2 and len(dst) > 2:
                    results.append((src, dst, EdgeKind.depends_on, m.start(), m.end()))

        for pattern in _IMPLEMENTS_PATTERNS:
            for m in pattern.finditer(chunk.content):
                src = m.group(1).strip()
                dst = m.group(2).strip()
                dst = re.sub(r"\s+(?:for|to|in|on|with|by|the|a|an)\s.*", "", dst, flags=re.IGNORECASE)
                if src and dst and len(src) > 2 and len(dst) > 2:
                    results.append((src, dst, EdgeKind.implements, m.start(), m.end()))

        return results

    def _looks_like_claim(self, text: str) -> bool:
        """Heuristic: does this text look like a claim/assertion?"""
        claim_indicators = [" is ", " are ", " means ", " shows ", " demonstrates ",
                          " proves ", " suggests ", " indicates ", " represents ",
                          " enables ", " allows ", " provides ", " optimizes "]
        text_lower = text.lower()
        return any(ind in text_lower for ind in claim_indicators) and len(text) > 30

    def _link_headings_to_entities(self, document: Document,
                                   registry: dict[str, Node],
                                   nodes: list[Node], edges: list[Edge]) -> None:
        """Link heading nodes to entities mentioned in their sections.

        Optimized: pre-builds a section→chunks index and an edge dedup set
        to avoid O(n²) scans on large documents.
        """
        # Pre-build section → chunks index
        section_index: dict[str, list[Chunk]] = {}
        heading_chunks: list[Chunk] = []
        for chunk in document.chunks:
            if chunk.section:
                section_index.setdefault(chunk.section, []).append(chunk)
            if chunk.kind == ChunkKind.heading:
                heading_chunks.append(chunk)

        # Pre-build edge dedup set: (src, dst, kind) → True
        existing_edges: set[tuple[str, str, str]] = set()
        for e in edges:
            existing_edges.add((e.src, e.dst, e.kind.value))

        for chunk in heading_chunks:
            heading_node = registry.get(chunk.content.lower())
            if not heading_node:
                continue

            # Find entities in chunks under this heading (using index)
            section_chunks = section_index.get(chunk.section, [])
            for sc in section_chunks:
                if sc.id == chunk.id:
                    continue
                entities = self._extract_entities(sc)
                for label, kind, start, end in entities:
                    entity_node = registry.get(label.lower())
                    if entity_node and entity_node.id != heading_node.id:
                        # Check dedup set instead of scanning all edges
                        edge_key = (entity_node.id, heading_node.id, EdgeKind.relates_to.value)
                        if edge_key not in existing_edges:
                            existing_edges.add(edge_key)
                            edges.append(self._make_edge(
                                src=entity_node.id, dst=heading_node.id,
                                kind=EdgeKind.relates_to,
                                chunk=sc,
                                confidence=0.4,
                                provenance_override=(start, end),
                            ))


def extract_document(document: Document, project_id: str | None = None) -> CogGraph:
    """Convenience function: extract a CogGraph from a Document."""
    pid = project_id or document.project_id
    extractor = DeterministicExtractor(pid)
    return extractor.extract(document)
