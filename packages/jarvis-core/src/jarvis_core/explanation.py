"""Explanation system — traces reasoning chains and evidence.

The system needs to answer:
- "Why do we believe X?"
- "What evidence supports this claim?"
- "How was this inference derived?"
- "What would change if we removed evidence E?"

This module provides:
- Explanation: a structured trace of why a belief exists
- ExplanationEngine: builds explanations from graph + event log
- EvidenceChain: traces provenance back to source documents
- ReasoningTrace: traces the reasoning steps that produced a belief

Explanations are NOT just provenance lists — they include:
1. Direct evidence (provenance snippets)
2. Supporting edges (what other nodes support this?)
3. Reasoning chain (was this inferred? from what?)
4. Epistemic history (has this belief been superseded? by what?)
5. Confidence analysis (why this confidence level?)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarvis_core.graph.models import CogGraph, Edge, EdgeKind, EpistemicState, Node
from jarvis_core.graph.view import GraphView


@dataclass
class EvidenceItem:
    """A single piece of evidence supporting a belief."""
    source: str  # "provenance" | "supporting_edge" | "inference" | "corroboration"
    description: str
    document_id: str | None = None
    snippet: str | None = None
    confidence: float = 0.0
    supporting_node_id: str | None = None
    supporting_node_label: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "description": self.description,
            "document_id": self.document_id,
            "snippet": self.snippet,
            "confidence": self.confidence,
            "supporting_node_id": self.supporting_node_id,
            "supporting_node_label": self.supporting_node_label,
        }


@dataclass
class ReasoningStep:
    """A single step in the reasoning chain."""
    step_type: str  # "extraction" | "inference" | "verification" | "belief_revision"
    description: str
    inputs: list[str] = field(default_factory=list)  # node ids that were inputs
    outputs: list[str] = field(default_factory=list)  # node ids that were outputs
    confidence_before: float = 0.0
    confidence_after: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_type": self.step_type,
            "description": self.description,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "confidence_before": self.confidence_before,
            "confidence_after": self.confidence_after,
        }


@dataclass
class Explanation:
    """A complete explanation of why a belief exists."""
    node_id: str
    node_label: str
    epistemic_state: str
    confidence: float
    evidence: list[EvidenceItem] = field(default_factory=list)
    reasoning_chain: list[ReasoningStep] = field(default_factory=list)
    supporting_nodes: list[str] = field(default_factory=list)
    contradicting_nodes: list[str] = field(default_factory=list)
    supersession_history: list[dict] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_label": self.node_label,
            "epistemic_state": self.epistemic_state,
            "confidence": self.confidence,
            "evidence": [e.to_dict() for e in self.evidence],
            "reasoning_chain": [r.to_dict() for r in self.reasoning_chain],
            "supporting_nodes": self.supporting_nodes,
            "contradicting_nodes": self.contradicting_nodes,
            "supersession_history": self.supersession_history,
            "summary": self.summary,
        }


class ExplanationEngine:
    """Builds explanations for why beliefs exist in the graph.

    Usage:
        engine = ExplanationEngine()
        explanation = engine.explain(graph, node_id)
        # explanation.summary = "This belief is supported by 3 pieces of evidence..."
    """

    def explain(self, graph: CogGraph, node_id: str) -> Explanation:
        """Build a complete explanation for a node."""
        node = graph.node_by_id(node_id)
        if not node:
            return Explanation(
                node_id=node_id,
                node_label="unknown",
                epistemic_state="unknown",
                confidence=0.0,
                summary=f"Node {node_id} not found in graph.",
            )

        view = GraphView(graph)
        explanation = Explanation(
            node_id=node.id,
            node_label=node.label,
            epistemic_state=node.epistemic_state.value,
            confidence=node.confidence,
        )

        # 1. Direct evidence (provenance)
        for p in node.provenance:
            explanation.evidence.append(EvidenceItem(
                source="provenance",
                description=f"Extracted from document {p.document_id}",
                document_id=p.document_id,
                snippet=p.snippet,
                confidence=node.confidence,
            ))

        # 2. Supporting edges (what other nodes relate to this?)
        for edge in graph.edges:
            if edge.dst == node.id and edge.kind in (EdgeKind.relates_to, EdgeKind.depends_on, EdgeKind.part_of):
                supporter = graph.node_by_id(edge.src)
                if supporter:
                    explanation.evidence.append(EvidenceItem(
                        source="supporting_edge",
                        description=f"Supported by '{supporter.label}' via {edge.kind.value}",
                        confidence=edge.confidence,
                        supporting_node_id=supporter.id,
                        supporting_node_label=supporter.label,
                    ))
                    explanation.supporting_nodes.append(supporter.id)

        # 3. Contradicting evidence
        for edge in graph.edges:
            if edge.kind == EdgeKind.contradicts:
                if edge.dst == node.id:
                    contra = graph.node_by_id(edge.src)
                elif edge.src == node.id:
                    contra = graph.node_by_id(edge.dst)
                else:
                    contra = None
                if contra:
                    explanation.contradicting_nodes.append(contra.id)
                    explanation.evidence.append(EvidenceItem(
                        source="contradiction",
                        description=f"Contradicted by '{contra.label}' (confidence {contra.confidence:.2f})",
                        confidence=contra.confidence,
                        supporting_node_id=contra.id,
                        supporting_node_label=contra.label,
                    ))

        # 4. Same-label nodes (corroboration or conflict)
        for other in graph.nodes:
            if other.id != node.id and other.label.lower() == node.label.lower():
                if other.confidence > node.confidence:
                    explanation.evidence.append(EvidenceItem(
                        source="corroboration",
                        description=f"Corroborated by higher-confidence '{other.label}' ({other.confidence:.2f})",
                        confidence=other.confidence,
                        supporting_node_id=other.id,
                        supporting_node_label=other.label,
                    ))
                elif other.confidence < node.confidence:
                    explanation.contradicting_nodes.append(other.id)

        # 5. Reasoning chain
        if node.epistemic_state == EpistemicState.inferred:
            explanation.reasoning_chain.append(ReasoningStep(
                step_type="inference",
                description="This node was inferred by the reasoning engine",
                outputs=[node.id],
                confidence_after=node.confidence,
            ))
        elif node.epistemic_state == EpistemicState.observed:
            explanation.reasoning_chain.append(ReasoningStep(
                step_type="extraction",
                description="This node was extracted from source documents",
                outputs=[node.id],
                confidence_after=node.confidence,
            ))
        elif node.epistemic_state == EpistemicState.superseded:
            explanation.reasoning_chain.append(ReasoningStep(
                step_type="extraction",
                description="This node was extracted from source documents",
                outputs=[node.id],
                confidence_after=node.confidence,
            ))
            explanation.reasoning_chain.append(ReasoningStep(
                step_type="belief_revision",
                description=f"This belief was superseded by node {node.superseded_by}",
                inputs=[node.id],
                confidence_before=node.confidence,
            ))

        # 6. Supersession history
        if node.superseded_by:
            replacement = graph.node_by_id(node.superseded_by)
            explanation.supersession_history.append({
                "superseded_by": node.superseded_by,
                "replacement_label": replacement.label if replacement else "unknown",
                "replacement_confidence": replacement.confidence if replacement else 0.0,
            })

        # Check if this node superseded others
        for other in graph.nodes:
            if other.superseded_by == node.id:
                explanation.supersession_history.append({
                    "superseded": other.id,
                    "superseded_label": other.label,
                    "superseded_confidence": other.confidence,
                })

        # 7. Generate summary
        explanation.summary = self._generate_summary(explanation)

        return explanation

    def _generate_summary(self, explanation: Explanation) -> str:
        """Generate a human-readable summary of the explanation."""
        parts = []
        parts.append(f"'{explanation.node_label}' is {explanation.epistemic_state} with confidence {explanation.confidence:.2f}.")

        if explanation.evidence:
            prov_count = sum(1 for e in explanation.evidence if e.source == "provenance")
            support_count = sum(1 for e in explanation.evidence if e.source == "supporting_edge")
            contra_count = sum(1 for e in explanation.evidence if e.source == "contradiction")
            corr_count = sum(1 for e in explanation.evidence if e.source == "corroboration")

            evidence_parts = []
            if prov_count:
                evidence_parts.append(f"{prov_count} provenance source(s)")
            if support_count:
                evidence_parts.append(f"{support_count} supporting node(s)")
            if corr_count:
                evidence_parts.append(f"{corr_count} corroborating node(s)")
            if contra_count:
                evidence_parts.append(f"{contra_count} contradicting node(s)")

            if evidence_parts:
                parts.append(f"Supported by: {', '.join(evidence_parts)}.")

        if explanation.contradicting_nodes:
            parts.append(f"Has {len(explanation.contradicting_nodes)} contradiction(s).")

        if explanation.supersession_history:
            parts.append(f"Has {len(explanation.supersession_history)} supersession event(s).")

        if explanation.reasoning_chain:
            steps = [r.step_type for r in explanation.reasoning_chain]
            parts.append(f"Reasoning chain: {' → '.join(steps)}.")

        return " ".join(parts)

    def explain_graph(self, graph: CogGraph) -> dict[str, Explanation]:
        """Build explanations for all nodes in the graph."""
        return {n.id: self.explain(graph, n.id) for n in graph.nodes}
