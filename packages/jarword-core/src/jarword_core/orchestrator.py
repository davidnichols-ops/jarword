"""Cognitive orchestrator — coordinates the full cognitive cycle.

The orchestrator runs the complete cycle:
1. Reason (produce inferences)
2. Detect contradictions
3. Revise beliefs (supersede contradicted)
4. Verify inferences (check against evidence)
5. Record lessons (learn from failures)

This is the "cognitive clock" — each tick produces a new graph version
with potentially improved understanding.

The orchestrator is stateless — it operates on a graph and produces a
new graph. State lives in the graph and event log.

Usage:
    orchestrator = CognitiveOrchestrator()
    result = orchestrator.cycle(graph)
    # result.new_graph is the updated graph after a full cognitive cycle
"""

from __future__ import annotations

from dataclasses import dataclass, field

from jarword_core.belief import BeliefRevisionEngine, BeliefRevisionResult
from jarword_core.deterministic_providers import (
    DeterministicContradictionProvider,
    DeterministicReasoningProvider,
    DeterministicVerificationProvider,
)
from jarword_core.events import EventBus, get_bus
from jarword_core.graph.models import CogGraph
from jarword_core.lessons import FailureRecorder, LessonStore
from jarword_core.providers import (
    ContradictionProvider,
    ReasoningProvider,
    VerificationProvider,
)
from jarword_core.reasoning import ReasoningEngine, ReasoningResult


@dataclass
class CognitiveCycleResult:
    """The result of a complete cognitive cycle."""
    input_graph_id: str
    final_graph_id: str | None = None
    final_graph: CogGraph | None = None
    reasoning_results: list[ReasoningResult] = field(default_factory=list)
    revision_results: list[BeliefRevisionResult] = field(default_factory=list)
    total_nodes_added: int = 0
    total_edges_added: int = 0
    total_beliefs_revised: int = 0
    total_contradictions_found: int = 0
    total_events_published: int = 0
    cycles_completed: int = 0

    def to_dict(self) -> dict:
        return {
            "input_graph_id": self.input_graph_id,
            "final_graph_id": self.final_graph_id,
            "total_nodes_added": self.total_nodes_added,
            "total_edges_added": self.total_edges_added,
            "total_beliefs_revised": self.total_beliefs_revised,
            "total_contradictions_found": self.total_contradictions_found,
            "total_events_published": self.total_events_published,
            "cycles_completed": self.cycles_completed,
        }


class CognitiveOrchestrator:
    """Coordinates the full cognitive cycle.

    The cycle is:
    1. Reason → produce inferences (new graph version)
    2. Detect contradictions on the new graph
    3. Revise beliefs based on contradictions (new graph version)
    4. Verify inferences against evidence
    5. Record lessons from failures

    The orchestrator can run multiple cycles (each producing a new graph version)
    until no more improvements are made (diminishing returns).
    """

    def __init__(
        self,
        bus: EventBus | None = None,
        reasoning_provider: ReasoningProvider | None = None,
        contradiction_provider: ContradictionProvider | None = None,
        verification_provider: VerificationProvider | None = None,
        max_cycles: int = 3,
        lesson_store: LessonStore | None = None,
    ) -> None:
        self._bus = bus or get_bus()
        self._reasoning_provider = reasoning_provider or DeterministicReasoningProvider()
        self._contradiction_provider = contradiction_provider or DeterministicContradictionProvider()
        self._verification_provider = verification_provider or DeterministicVerificationProvider()
        self._max_cycles = max_cycles

        self._reasoning_engine = ReasoningEngine(bus=self._bus)
        self._revision_engine = BeliefRevisionEngine(bus=self._bus)

        # Self-improvement: if a lesson store is provided, set up a failure recorder
        # that listens to events on the bus
        self._lesson_store = lesson_store
        self._failure_recorder: FailureRecorder | None = None
        if lesson_store:
            self._failure_recorder = FailureRecorder(lesson_store, bus=self._bus)

    def cycle(self, graph: CogGraph, max_cycles: int | None = None) -> CognitiveCycleResult:
        """Run a complete cognitive cycle on the graph.

        Each cycle:
        1. Run reasoning (produces inferences)
        2. If reasoning produced a new graph, run belief revision on it
        3. If neither produced changes, stop (convergence)

        Args:
            graph: The input CogGraph.
            max_cycles: Override max cycles for this run.

        Returns:
            CognitiveCycleResult with the final graph and statistics.
        """
        max_cycles = max_cycles or self._max_cycles
        result = CognitiveCycleResult(input_graph_id=graph.id)
        current_graph = graph

        for cycle_num in range(max_cycles):
            changed = False

            # Step 1: Reason
            reasoning_result = self._reasoning_engine.reason(
                current_graph,
                self._reasoning_provider,
                contradiction_provider=self._contradiction_provider,
                verification_provider=self._verification_provider,
            )
            result.reasoning_results.append(reasoning_result)

            result.total_nodes_added += reasoning_result.nodes_added
            result.total_edges_added += reasoning_result.edges_added
            result.total_contradictions_found += reasoning_result.contradictions_found
            result.total_beliefs_revised += reasoning_result.beliefs_revised
            result.total_events_published += len(reasoning_result.events_published)

            if reasoning_result.accepted and reasoning_result.new_graph:
                current_graph = reasoning_result.new_graph
                changed = True

            # Step 2: Revise beliefs
            revision_result = self._revision_engine.revise(
                current_graph,
                self._contradiction_provider,
            )
            result.revision_results.append(revision_result)

            result.total_beliefs_revised += revision_result.beliefs_superseded
            result.total_contradictions_found += revision_result.contradictions_processed
            result.total_events_published += len(revision_result.revisions) * 2  # 2 events per revision

            if revision_result.accepted and revision_result.new_graph:
                current_graph = revision_result.new_graph
                changed = True

            result.cycles_completed += 1

            # If nothing changed, we've converged
            if not changed:
                break

        result.final_graph_id = current_graph.id
        result.final_graph = current_graph

        # Self-improvement: derive lessons from this cycle
        if self._failure_recorder and self._lesson_store:
            self._derive_lessons(result)

        return result

    def _derive_lessons(self, result: CognitiveCycleResult) -> None:
        """Derive lessons from the cognitive cycle results."""
        # Lesson from patch rejections
        for rr in result.reasoning_results:
            if not rr.accepted and rr.rejection_reasons:
                self._failure_recorder.derive_lesson(
                    slug=f"patch_rejected_{rr.patch_id[:8] if rr.patch_id else 'unknown'}",
                    text=f"Patch rejected: {'; '.join(rr.rejection_reasons)}",
                    category="reasoning",
                    source="incident",
                )

        # Lesson from contradictions
        if result.total_contradictions_found > 0:
            self._failure_recorder.derive_lesson(
                slug=f"contradictions_found_{result.input_graph_id[:8]}",
                text=f"Found {result.total_contradictions_found} contradictions in graph {result.input_graph_id}. "
                     f"Revised {result.total_beliefs_revised} beliefs.",
                category="contradiction",
                source="observed",
            )

        # Lesson from successful reasoning
        if result.total_edges_added > 0 and result.total_contradictions_found == 0:
            self._failure_recorder.derive_lesson(
                slug=f"successful_reasoning_{result.input_graph_id[:8]}",
                text=f"Reasoning added {result.total_edges_added} edges with no contradictions. "
                     f"Graph is consistent.",
                category="reasoning",
                source="observed",
            )
