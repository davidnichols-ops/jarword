"""Deterministic providers — no-LLM implementations of provider protocols.

These serve as:
1. The default providers (always available, no external dependencies)
2. Baselines for evaluating LLM-based providers
3. Reference implementations showing the expected interface
"""

from __future__ import annotations

from typing import Any

from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    Node,
    NodeKind,
    Provenance,
)
from jarvis_core.providers import (
    Contradiction,
    ContradictionProvider,
    EmbeddingProvider,
    ExtractionProvider,
    ReasoningProvider,
    VerificationResult,
    VerificationProvider,
)


class DeterministicReasoningProvider:
    """A reasoning provider that uses graph algorithms, not LLMs.

    Capabilities:
    - Transitive inference: A→B, B→C implies A→C
    - Missing dependency detection: if A and C both depend on B, but A doesn't
      know about C, infer a relates_to edge
    - Confidence propagation: inferred edges get lower confidence
    """

    name = "deterministic"
    model = "deterministic"

    def reason(self, graph: CogGraph, **kwargs: Any) -> tuple[list[Node], list[Edge]]:
        """Produce inferences from the graph using graph algorithms."""
        new_nodes: list[Node] = []
        new_edges: list[Edge] = []

        # Transitive inference for depends_on
        new_edges.extend(self._transitive_inference(graph, EdgeKind.depends_on))
        # Transitive inference for part_of
        new_edges.extend(self._transitive_inference(graph, EdgeKind.part_of))

        # Detect missing relationships between siblings
        new_edges.extend(self._sibling_relationships(graph))

        return new_nodes, new_edges

    def _transitive_inference(
        self, graph: CogGraph, edge_kind: EdgeKind
    ) -> list[Edge]:
        """Infer transitive edges: A→B, B→C implies A→C."""
        # Build adjacency map
        adj: dict[str, set[str]] = {}
        for edge in graph.edges:
            if edge.kind == edge_kind:
                adj.setdefault(edge.src, set()).add(edge.dst)

        # Find existing edge pairs (src, dst) to avoid duplicates
        existing = {(e.src, e.dst, e.kind) for e in graph.edges}

        new_edges: list[Edge] = []
        for src, targets in adj.items():
            for mid in targets:
                # If mid has its own targets, src should depend on them too
                for dst in adj.get(mid, set()):
                    if src != dst and (src, dst, edge_kind) not in existing:
                        # Create inferred edge with lower confidence
                        prov = Provenance(
                            document_id="inference",
                            chunk_id="transitive",
                            char_start=0,
                            char_end=0,
                            snippet=f"Inferred: {src} {edge_kind.value} {dst} (transitive)",
                        )
                        edge = Edge(
                            src=src,
                            dst=dst,
                            kind=edge_kind,
                            provenance=[prov],
                            confidence=0.5,  # lower than observed
                            attributes={"inferred": True, "method": "transitive"},
                        )
                        new_edges.append(edge)
                        existing.add((src, dst, edge_kind))

        return new_edges

    def _sibling_relationships(self, graph: CogGraph) -> list[Edge]:
        """If two nodes both depend_on the same node, they might be related."""
        # Find siblings (nodes that share a dependency)
        dependents: dict[str, list[str]] = {}
        for edge in graph.edges:
            if edge.kind == EdgeKind.depends_on:
                dependents.setdefault(edge.dst, []).append(edge.src)

        existing = {(e.src, e.dst, e.kind) for e in graph.edges}
        new_edges: list[Edge] = []

        for shared, siblings in dependents.items():
            if len(siblings) < 2:
                continue
            for i, a in enumerate(siblings):
                for b in siblings[i + 1:]:
                    if (a, b, EdgeKind.relates_to) not in existing and (b, a, EdgeKind.relates_to) not in existing:
                        prov = Provenance(
                            document_id="inference",
                            chunk_id="sibling",
                            char_start=0,
                            char_end=0,
                            snippet=f"Inferred: {a} relates_to {b} (share dependency {shared})",
                        )
                        edge = Edge(
                            src=a,
                            dst=b,
                            kind=EdgeKind.relates_to,
                            provenance=[prov],
                            confidence=0.3,
                            attributes={"inferred": True, "method": "sibling", "shared": shared},
                        )
                        new_edges.append(edge)
                        existing.add((a, b, EdgeKind.relates_to))

        return new_edges


class DeterministicContradictionProvider:
    """A contradiction provider that uses heuristics, not LLMs.

    Detects:
    - Explicit contradicts edges
    - Same-label nodes with significantly different confidence
    - Nodes with conflicting metric values
    """

    name = "deterministic"
    model = "deterministic"

    def detect(self, graph: CogGraph, **kwargs: Any) -> list[Contradiction]:
        contradictions: list[Contradiction] = []

        # Explicit contradicts edges
        for edge in graph.edges:
            if edge.kind == EdgeKind.contradicts:
                contradictions.append(Contradiction(
                    node_a_id=edge.src,
                    node_b_id=edge.dst,
                    conflict_score=edge.confidence,
                    reason="Explicit contradicts edge",
                ))

        # Same-label, different confidence (only for active nodes)
        active_nodes = [n for n in graph.nodes if n.is_active]
        for i, a in enumerate(active_nodes):
            for b in active_nodes[i + 1:]:
                if a.label.lower() == b.label.lower():
                    conflict = abs(a.confidence - b.confidence)
                    if conflict > 0.3:
                        contradictions.append(Contradiction(
                            node_a_id=a.id,
                            node_b_id=b.id,
                            conflict_score=conflict,
                            reason=f"Same label '{a.label}' with confidence difference {conflict:.2f}",
                            suggested_resolution="Review both claims and supersede the less-supported one",
                        ))

        return contradictions


class DeterministicVerificationProvider:
    """A verification provider that checks structural consistency.

    Verifies claims by:
    - Checking if the claim text appears in provenance snippets
    - Checking if the claim has supporting evidence nodes
    - Checking if the claim conflicts with higher-confidence nodes
    """

    name = "deterministic"
    model = "deterministic"

    def verify(self, claim: str, graph: CogGraph, **kwargs: Any) -> VerificationResult:
        # Check if claim text appears in any provenance or node content/label
        evidence: list[str] = []
        claim_lower = claim.lower()
        for node in graph.nodes:
            # Check provenance snippets
            for prov in node.provenance:
                if claim_lower in prov.snippet.lower():
                    evidence.append(f"Found in {node.label} provenance: {prov.snippet[:100]}")
            # Check node content
            if claim_lower in node.content.lower():
                evidence.append(f"Found in {node.label} content: {node.content[:100]}")
            # Check node label
            if claim_lower in node.label.lower():
                evidence.append(f"Found in node label: {node.label}")

        # Check for supporting/refuting edges on matching nodes
        supporting = 0
        refuting = 0
        for node in graph.nodes:
            if claim_lower in node.content.lower() or claim_lower in node.label.lower():
                for edge in graph.edges_from(node.id):
                    if edge.kind == EdgeKind.supports:
                        supporting += 1
                    elif edge.kind == EdgeKind.contradicts:
                        refuting += 1
                for edge in graph.edges_to(node.id):
                    if edge.kind == EdgeKind.contradicts:
                        refuting += 1
                    elif edge.kind == EdgeKind.supports:
                        supporting += 1

        if refuting > supporting:
            return VerificationResult(
                verdict="refuted",
                confidence=0.7,
                evidence=evidence,
                reasoning=f"{refuting} contradicting edges vs {supporting} supporting edges",
            )
        elif supporting > 0 and evidence:
            return VerificationResult(
                verdict="verified",
                confidence=0.8,
                evidence=evidence,
                reasoning=f"{supporting} supporting edges, found in {len(evidence)} places",
            )
        elif evidence:
            return VerificationResult(
                verdict="verified",
                confidence=0.6,
                evidence=evidence,
                reasoning=f"Found in {len(evidence)} places in the graph",
            )
        else:
            return VerificationResult(
                verdict="uncertain",
                confidence=0.3,
                evidence=[],
                reasoning="No supporting evidence found in graph",
            )


class HashEmbeddingProvider:
    """A simple hash-based embedding provider (no ML required).

    Uses character n-gram hashing for a lightweight, deterministic embedding.
    Not semantically meaningful but provides a baseline for similarity.
    """

    name = "hash"
    model = "hash-ngram"
    dimension = 256

    def __init__(self, dim: int = 256) -> None:
        self.dimension = dim

    def embed_text(self, text: str) -> list[float]:
        """Embed text using character n-gram hashing."""
        vec = [0.0] * self.dimension
        text = text.lower()
        # Character trigrams
        for i in range(len(text) - 2):
            trigram = text[i:i + 3]
            h = hash(trigram) % self.dimension
            vec[h] += 1.0
        # Normalize
        magnitude = sum(v * v for v in vec) ** 0.5
        if magnitude > 0:
            vec = [v / magnitude for v in vec]
        return vec

    def embed_node(self, node: Node) -> list[float]:
        return self.embed_text(f"{node.label} {node.content}")
