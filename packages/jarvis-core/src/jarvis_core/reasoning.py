"""Reasoning engine — applies inferences to the cognitive graph.

The reasoning engine is the bridge between providers and the graph:
1. Runs a ReasoningProvider on the current graph
2. Creates a GraphPatch with the inferred nodes/edges
3. Applies the patch to produce a new graph version
4. Publishes cognitive events (reasoning_completed, memory_created, etc.)
5. Optionally runs contradiction detection and belief revision

This is the "thinking" loop: graph state → reasoning → hypothesis →
verification → graph update.

Design principles:
- The engine is stateless — state lives in the graph and event log
- Every inference goes through GraphPatch (no bypassing the mutation gate)
- Inferred nodes get epistemic_state=inferred, hypotheses get hypothesized
- All reasoning produces events for audit and replay
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarvis_core.events import Event, EventBus, EventKind, get_bus
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EpistemicState,
    GraphPatch,
    Node,
    VerificationStatus,
)
from jarvis_core.graph.patch import PatchRejectedError, apply_patch
from jarvis_core.providers import (
    ContradictionProvider,
    ReasoningProvider,
    VerificationProvider,
)


@dataclass
class ReasoningResult:
    """The result of a reasoning cycle."""
    original_graph_id: str
    new_graph_id: str | None = None
    new_graph: CogGraph | None = None  # the actual graph object (for chaining)
    patch_id: str | None = None
    nodes_added: int = 0
    edges_added: int = 0
    contradictions_found: int = 0
    beliefs_revised: int = 0
    accepted: bool = False
    rejection_reasons: list[str] = field(default_factory=list)
    events_published: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "original_graph_id": self.original_graph_id,
            "new_graph_id": self.new_graph_id,
            "patch_id": self.patch_id,
            "nodes_added": self.nodes_added,
            "edges_added": self.edges_added,
            "contradictions_found": self.contradictions_found,
            "beliefs_revised": self.beliefs_revised,
            "accepted": self.accepted,
            "rejection_reasons": self.rejection_reasons,
            "events_published": self.events_published,
        }


class ReasoningEngine:
    """Applies reasoning providers to the cognitive graph.

    Usage:
        engine = ReasoningEngine(bus=get_bus())
        result = engine.reason(graph, reasoning_provider=provider)
        # result.new_graph_id is the updated graph
    """

    def __init__(self, bus: EventBus | None = None) -> None:
        self._bus = bus or get_bus()

    def reason(
        self,
        graph: CogGraph,
        reasoning_provider: ReasoningProvider,
        author: str = "reasoning_engine",
        contradiction_provider: ContradictionProvider | None = None,
        verification_provider: VerificationProvider | None = None,
    ) -> ReasoningResult:
        """Run a reasoning cycle on the graph.

        1. Run the reasoning provider to get new nodes/edges
        2. Mark inferred nodes with epistemic_state=inferred
        3. Create and apply a GraphPatch
        4. Publish cognitive events
        5. Optionally run contradiction detection

        Args:
            graph: The current cognitive graph.
            reasoning_provider: The provider to use for reasoning.
            author: Who is doing the reasoning (for patch attribution).
            contradiction_provider: Optional provider for post-reasoning contradiction check.
            verification_provider: Optional provider for verifying inferences.

        Returns:
            ReasoningResult with the outcome.
        """
        result = ReasoningResult(original_graph_id=graph.id)

        # Step 1: Run reasoning
        new_nodes, new_edges = reasoning_provider.reason(graph)
        result.nodes_added = len(new_nodes)
        result.edges_added = len(new_edges)

        if not new_nodes and not new_edges:
            # Nothing to infer
            self._publish(EventKind.reasoning_completed, {
                "graph_id": graph.id,
                "inferences": 0,
            }, result)
            return result

        # Step 2: Mark epistemic state on inferred nodes
        for node in new_nodes:
            if node.epistemic_state == EpistemicState.observed:
                node.epistemic_state = EpistemicState.inferred
                node.valid_from = node.created_at

        # Step 3: Create GraphPatch
        patch = GraphPatch(
            base_id=graph.id,
            author=author,
            intent=f"Apply {reasoning_provider.name} reasoning: {len(new_nodes)} nodes, {len(new_edges)} edges",
            reason=f"Reasoning provider '{reasoning_provider.name}' produced inferences from graph {graph.id}",
            verification=f"Provider: {reasoning_provider.model}, method: {reasoning_provider.name}",
            add_nodes=new_nodes,
            add_edges=new_edges,
        )
        result.patch_id = patch.patch_id

        # Step 4: Apply patch
        try:
            new_graph, record = apply_patch(graph, patch)
            result.new_graph_id = new_graph.id
            result.new_graph = new_graph
            result.accepted = True

            # Publish events
            self._publish(EventKind.reasoning_completed, {
                "graph_id": graph.id,
                "new_graph_id": new_graph.id,
                "inferences": len(new_nodes) + len(new_edges),
                "provider": reasoning_provider.name,
            }, result)

            for node in new_nodes:
                self._publish(EventKind.memory_created, {
                    "node_id": node.id,
                    "label": node.label,
                    "epistemic_state": node.epistemic_state.value,
                    "graph_id": new_graph.id,
                }, result)

            # Step 5: Optional contradiction detection
            if contradiction_provider:
                contradictions = contradiction_provider.detect(new_graph)
                result.contradictions_found = len(contradictions)
                for c in contradictions:
                    self._publish(EventKind.contradiction_detected, {
                        "node_a": c.node_a_id,
                        "node_b": c.node_b_id,
                        "score": c.conflict_score,
                        "reason": c.reason,
                        "graph_id": new_graph.id,
                    }, result)

            # Step 6: Optional verification
            if verification_provider:
                for node in new_nodes:
                    vr = verification_provider.verify(node.content or node.label, new_graph)
                    if vr.verdict == "refuted":
                        # Mark as hypothesis, not inference
                        node.epistemic_state = EpistemicState.hypothesized
                        self._publish(EventKind.belief_revised, {
                            "node_id": node.id,
                            "verdict": vr.verdict,
                            "confidence": vr.confidence,
                            "reasoning": vr.reasoning,
                        }, result)
                        result.beliefs_revised += 1

        except PatchRejectedError as e:
            result.accepted = False
            result.rejection_reasons = e.reasons
            self._publish(EventKind.patch_rejected, {
                "patch_id": patch.patch_id,
                "reasons": e.reasons,
                "graph_id": graph.id,
            }, result)

        return result

    def _publish(self, kind: EventKind, payload: dict, result: ReasoningResult) -> None:
        """Publish an event and track it in the result."""
        event = Event(kind=kind, payload=payload)
        self._bus.publish(event)
        result.events_published.append(kind.value)
