"""Belief revision system — automatically supersedes contradicted beliefs.

When a contradiction is detected between two active beliefs, the system
should be able to:
1. Determine which belief is better supported (higher confidence, more evidence)
2. Supersede the weaker belief (mark as superseded, set valid_until, superseded_by)
3. Publish a belief_revised event
4. Create a GraphPatch documenting the revision

This is the "self-correction" mechanism. Without it, contradictions
accumulate and the graph becomes unreliable.

Design principles:
- Never supersede without evidence (the contradiction IS the evidence)
- Always document why (the contradiction reason)
- The superseded belief is not deleted — it's marked (preserving history)
- Confidence thresholds prevent superseding well-supported beliefs too easily
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from jarvis_core.events import Event, EventBus, EventKind, get_bus
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    GraphPatch,
    Node,
)
from jarvis_core.graph.patch import PatchRejectedError, apply_patch
from jarvis_core.providers import Contradiction, ContradictionProvider


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class BeliefRevisionResult:
    """The result of a belief revision cycle."""
    original_graph_id: str
    new_graph_id: str | None = None
    new_graph: CogGraph | None = None  # the actual graph object (for chaining)
    patch_id: str | None = None
    beliefs_superseded: int = 0
    contradictions_processed: int = 0
    accepted: bool = False
    rejection_reasons: list[str] = field(default_factory=list)
    revisions: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "original_graph_id": self.original_graph_id,
            "new_graph_id": self.new_graph_id,
            "patch_id": self.patch_id,
            "beliefs_superseded": self.beliefs_superseded,
            "contradictions_processed": self.contradictions_processed,
            "accepted": self.accepted,
            "rejection_reasons": self.rejection_reasons,
            "revisions": self.revisions,
        }


class BeliefRevisionEngine:
    """Automatically supersedes contradicted beliefs.

    Usage:
        engine = BeliefRevisionEngine(bus=get_bus())
        result = engine.revise(graph, contradiction_provider=provider)
        # result.new_graph_id is the revised graph
    """

    def __init__(
        self,
        bus: EventBus | None = None,
        min_confidence_gap: float = 0.2,
        min_winner_confidence: float = 0.5,
    ) -> None:
        """
        Args:
            bus: Event bus for publishing revision events.
            min_confidence_gap: Minimum confidence difference to supersede.
                If two beliefs have confidence 0.7 and 0.6, the gap is 0.1
                which is below 0.2, so neither is superseded.
            min_winner_confidence: The winning belief must have at least this
                confidence. If both beliefs are below this, neither is superseded.
        """
        self._bus = bus or get_bus()
        self._min_gap = min_confidence_gap
        self._min_winner = min_winner_confidence

    def revise(
        self,
        graph: CogGraph,
        contradiction_provider: ContradictionProvider,
        author: str = "belief_revision",
    ) -> BeliefRevisionResult:
        """Run a belief revision cycle on the graph.

        1. Detect contradictions using the provider
        2. For each contradiction, determine the winner (higher confidence)
        3. Supersede the loser
        4. Create and apply a GraphPatch
        5. Publish events
        """
        result = BeliefRevisionResult(original_graph_id=graph.id)

        # Step 1: Detect contradictions
        contradictions = contradiction_provider.detect(graph)
        result.contradictions_processed = len(contradictions)

        if not contradictions:
            return result

        # Step 2: Determine revisions
        update_nodes: list[Node] = []
        revisions: list[dict] = []

        for contra in contradictions:
            node_a = graph.node_by_id(contra.node_a_id)
            node_b = graph.node_by_id(contra.node_b_id)

            if not node_a or not node_b:
                continue
            if not node_a.is_active or not node_b.is_active:
                continue  # already superseded/retracted

            # Determine winner (higher confidence)
            if node_a.confidence > node_b.confidence:
                winner, loser = node_a, node_b
            elif node_b.confidence > node_a.confidence:
                winner, loser = node_b, node_a
            else:
                # Equal confidence — don't supersede either
                continue

            # Check thresholds
            gap = winner.confidence - loser.confidence
            if gap < self._min_gap:
                continue  # not enough difference to supersede
            if winner.confidence < self._min_winner:
                continue  # winner isn't confident enough

            # Supersede the loser
            revised_loser = loser.model_copy()
            revised_loser.epistemic_state = EpistemicState.superseded
            revised_loser.valid_until = _utcnow()
            revised_loser.superseded_by = winner.id
            revised_loser.updated_at = _utcnow()

            update_nodes.append(revised_loser)
            result.beliefs_superseded += 1
            revisions.append({
                "superseded": loser.id,
                "superseded_by": winner.id,
                "reason": contra.reason,
                "gap": gap,
                "winner_confidence": winner.confidence,
                "loser_confidence": loser.confidence,
            })

        if not update_nodes:
            return result  # nothing to revise

        # Step 3: Create GraphPatch
        patch = GraphPatch(
            base_id=graph.id,
            author=author,
            intent=f"Revise {len(update_nodes)} contradicted beliefs",
            reason=f"Contradiction provider detected {len(contradictions)} contradictions; "
                   f"{len(update_nodes)} beliefs superseded based on confidence gap",
            verification=f"min_gap={self._min_gap}, min_winner={self._min_winner}; "
                        f"contradiction provider: {contradiction_provider.name}",
            update_nodes=update_nodes,
        )
        result.patch_id = patch.patch_id

        # Step 4: Apply patch
        try:
            new_graph, record = apply_patch(graph, patch)
            result.new_graph_id = new_graph.id
            result.new_graph = new_graph
            result.accepted = True
            result.revisions = revisions

            # Step 5: Publish events
            for rev in revisions:
                self._bus.publish(Event(
                    kind=EventKind.belief_revised,
                    payload={
                        "superseded_node_id": rev["superseded"],
                        "superseded_by": rev["superseded_by"],
                        "reason": rev["reason"],
                        "confidence_gap": rev["gap"],
                        "graph_id": new_graph.id,
                    },
                ))
                self._bus.publish(Event(
                    kind=EventKind.memory_superseded,
                    payload={
                        "node_id": rev["superseded"],
                        "by": rev["superseded_by"],
                        "graph_id": new_graph.id,
                    },
                ))

        except PatchRejectedError as e:
            result.accepted = False
            result.rejection_reasons = e.reasons
            self._bus.publish(Event(
                kind=EventKind.patch_rejected,
                payload={
                    "patch_id": patch.patch_id,
                    "reasons": e.reasons,
                    "graph_id": graph.id,
                },
            ))

        return result
