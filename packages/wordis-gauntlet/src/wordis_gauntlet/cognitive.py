"""Cognitive gauntlet — tests reasoning, contradiction detection, and belief revision.

This extends the Operator Gauntlet from measuring only extraction to measuring
the full cognitive cycle:
- Memory: can it remember important information?
- Reasoning: can it infer relationships?
- Contradiction: can it detect conflicting beliefs?
- Planning: can it produce multi-step strategies?
- Learning: can it improve after feedback?
- Recovery: can it learn from failure?

Each cognitive scenario tests a specific cognitive capability, not just
extraction accuracy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from wordis_core.graph.models import CogGraph, Edge, EdgeKind, EpistemicState, GraphPatch, Node, NodeKind, Provenance
from wordis_core.graph.patch import apply_patch
from wordis_core.graph.view import GraphView
from wordis_core.orchestrator import CognitiveOrchestrator
from wordis_core.deterministic_providers import (
    DeterministicContradictionProvider,
    DeterministicReasoningProvider,
    DeterministicVerificationProvider,
)

from wordis_gauntlet.generator import GauntletScenario, ExpectedProperty


@dataclass
class CognitiveScenario:
    """A cognitive test scenario that tests a specific capability."""
    id: str
    name: str
    description: str
    capability: str  # "memory" | "reasoning" | "contradiction" | "planning" | "learning" | "recovery"
    document_content: str
    document_format: str = "md"
    difficulty: str = "medium"
    # Cognitive-specific checks (beyond extraction)
    cognitive_checks: list[CognitiveCheck] = field(default_factory=list)
    # Optional: functions that create patches to inject after extraction
    # Each function takes the ingested graph and returns a GraphPatch
    patch_factories: list[Callable[[CogGraph], GraphPatch]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "capability": self.capability,
            "difficulty": self.difficulty,
            "cognitive_checks": [c.to_dict() for c in self.cognitive_checks],
        }


@dataclass
class CognitiveCheck:
    """A check for a cognitive capability."""
    name: str
    description: str
    check_type: str  # "has_inferred_edges" | "has_contradictions_detected" | "has_superseded" | "has_active_only" | "has_epistemic_state"
    expected: Any
    actual: Any | None = None
    passed: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "check_type": self.check_type,
            "expected": self.expected,
            "actual": self.actual,
            "passed": self.passed,
        }


@dataclass
class CognitiveScenarioResult:
    """The result of running a cognitive scenario."""
    scenario_id: str
    scenario_name: str
    capability: str
    difficulty: str
    input_graph_id: str | None = None
    output_graph_id: str | None = None
    nodes_before: int = 0
    nodes_after: int = 0
    edges_before: int = 0
    edges_after: int = 0
    cognitive_checks: list[CognitiveCheck] = field(default_factory=list)
    checks_passed: int = 0
    checks_total: int = 0
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and self.checks_passed == self.checks_total

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "scenario_name": self.scenario_name,
            "capability": self.capability,
            "difficulty": self.difficulty,
            "input_graph_id": self.input_graph_id,
            "output_graph_id": self.output_graph_id,
            "nodes_before": self.nodes_before,
            "nodes_after": self.nodes_after,
            "edges_before": self.edges_before,
            "edges_after": self.edges_after,
            "checks_passed": self.checks_passed,
            "checks_total": self.checks_total,
            "all_checks_passed": self.passed,
            "cognitive_checks": [c.to_dict() for c in self.cognitive_checks],
            "error": self.error,
        }


@dataclass
class CognitiveGauntletReport:
    """The full report from a cognitive gauntlet run."""
    total_scenarios: int = 0
    total_passed: int = 0
    total_checks: int = 0
    total_checks_passed: int = 0
    scenario_results: list[CognitiveScenarioResult] = field(default_factory=list)
    capability_scores: dict[str, float] = field(default_factory=dict)

    def add_result(self, result: CognitiveScenarioResult) -> None:
        self.scenario_results.append(result)
        self.total_scenarios += 1
        if result.passed:
            self.total_passed += 1
        self.total_checks += result.checks_total
        self.total_checks_passed += result.checks_passed

    def compute_capability_scores(self) -> None:
        """Compute pass rate per capability."""
        by_cap: dict[str, list[bool]] = {}
        for r in self.scenario_results:
            by_cap.setdefault(r.capability, []).append(r.passed)
        self.capability_scores = {
            cap: sum(1 for p in passed if p) / len(passed) * 100
            for cap, passed in by_cap.items()
            if passed
        }

    def to_dict(self) -> dict[str, Any]:
        self.compute_capability_scores()
        return {
            "total_scenarios": self.total_scenarios,
            "total_passed": self.total_passed,
            "total_checks": self.total_checks,
            "total_checks_passed": self.total_checks_passed,
            "check_pass_rate": round(self.total_checks_passed / self.total_checks * 100, 2) if self.total_checks > 0 else 0.0,
            "capability_scores": {k: round(v, 2) for k, v in self.capability_scores.items()},
            "scenario_results": [r.to_dict() for r in self.scenario_results],
        }


def seed_cognitive_scenarios() -> list[CognitiveScenario]:
    """Generate cognitive test scenarios."""
    scenarios: list[CognitiveScenario] = []

    # ── Reasoning: transitive inference ──────────────────────────────
    scenarios.append(CognitiveScenario(
        id="cog_01_reasoning_transitive",
        name="Transitive Inference",
        description="A→B→C dependency chain. Can the system infer A→C?",
        capability="reasoning",
        difficulty="easy",
        document_content="""# Dependency Chain

The frontend depends on the API gateway.
The API gateway depends on the database.
The database depends on the storage layer.
""",
        cognitive_checks=[
            CognitiveCheck(
                name="has_inferred_edges",
                description="Should have inferred transitive edges after reasoning",
                check_type="has_inferred_edges",
                expected=True,
            ),
            CognitiveCheck(
                name="more_edges_after",
                description="Should have more edges after reasoning than before",
                check_type="edge_count_increased",
                expected=True,
            ),
        ],
    ))

    # ── Contradiction: conflicting claims ────────────────────────────
    # We inject a contradictory claim via a patch because the deterministic
    # extractor doesn't produce same-label nodes from natural text.
    def _contradiction_factory(graph: CogGraph) -> GraphPatch:
        """Create a patch that adds a contradictory claim with the same label as an existing node."""
        prov = [Provenance(
            document_id="doc_synthetic", chunk_id="c_synth",
            char_start=0, char_end=50, snippet="synthetic contradiction",
        )]
        # Add a claim with the same label as "YOLO11" but different confidence
        contra_node = Node(
            label="YOLO11",
            kind=NodeKind.claim,
            content="YOLO11 is terrible with only 40% accuracy",
            confidence=0.3,
            provenance=prov,
        )
        return GraphPatch(
            base_id=graph.id,
            author="gauntlet",
            intent="Inject contradictory claim for testing",
            reason="Testing contradiction detection capability",
            verification="synthetic injection for cog_02",
            add_nodes=[contra_node],
        )

    scenarios.append(CognitiveScenario(
        id="cog_02_contradiction_claims",
        name="Contradiction Detection",
        description="Two claims with the same label but different confidence. Can the system detect and resolve?",
        capability="contradiction",
        difficulty="medium",
        document_content="""# Conflicting Information

YOLO11 is the best detector with 95% accuracy.
The first measurement was taken under optimal conditions.
""",
        cognitive_checks=[
            CognitiveCheck(
                name="has_contradictions",
                description="Should detect contradictions between same-label claims",
                check_type="has_contradictions_detected",
                expected=True,
            ),
            CognitiveCheck(
                name="has_superseded",
                description="Should supersede the lower-confidence belief",
                check_type="has_superseded",
                expected=True,
            ),
        ],
        patch_factories=[_contradiction_factory],
    ))

    # ── Memory: epistemic state preservation ─────────────────────────
    scenarios.append(CognitiveScenario(
        id="cog_03_memory_epistemic",
        name="Epistemic State Preservation",
        description="Can the system preserve epistemic states through the cognitive cycle?",
        capability="memory",
        difficulty="easy",
        document_content="""# System Overview

The system uses YOLO11 for detection.
The system depends on CoreML for inference.
The system requires a GPU for real-time processing.
""",
        cognitive_checks=[
            CognitiveCheck(
                name="all_observed",
                description="Extracted nodes should start as observed",
                check_type="all_epistemic_state",
                expected="observed",
            ),
            CognitiveCheck(
                name="active_after_cycle",
                description="Nodes should remain active after cognitive cycle",
                check_type="has_active_only",
                expected=True,
            ),
        ],
    ))

    # ── Recovery: belief revision from contradiction ─────────────────
    def _recovery_contradiction_factory(graph: CogGraph) -> GraphPatch:
        """Inject a low-confidence node with the same label as an existing node."""
        prov = [Provenance(
            document_id="doc_synthetic", chunk_id="c_synth",
            char_start=0, char_end=50, snippet="synthetic contradiction for recovery",
        )]
        # Find any existing node and create a contradictory one with same label
        if graph.nodes:
            target = graph.nodes[0]
            contra_node = Node(
                label=target.label,
                kind=target.kind,
                content=f"Contradiction: {target.label} is false",
                confidence=0.2,
                provenance=prov,
            )
        else:
            contra_node = Node(
                label="system",
                kind=NodeKind.claim,
                content="The system is broken",
                confidence=0.2,
                provenance=prov,
            )
        return GraphPatch(
            base_id=graph.id,
            author="gauntlet",
            intent="Inject contradiction for recovery testing",
            reason="Testing belief recovery capability",
            verification="synthetic injection for cog_04",
            add_nodes=[contra_node],
        )

    scenarios.append(CognitiveScenario(
        id="cog_04_recovery_revision",
        name="Belief Recovery",
        description="Can the system recover from contradictions by superseding beliefs?",
        capability="recovery",
        difficulty="medium",
        document_content="""# Performance Claims

The system achieves 100 FPS in production.
We trust the production measurement.
""",
        cognitive_checks=[
            CognitiveCheck(
                name="has_superseded",
                description="Should supersede at least one belief",
                check_type="has_superseded",
                expected=True,
            ),
            CognitiveCheck(
                name="superseded_marked",
                description="Superseded nodes should have epistemic_state=superseded",
                check_type="has_epistemic_state",
                expected="superseded",
            ),
        ],
        patch_factories=[_recovery_contradiction_factory],
    ))

    # ── Planning: multi-step dependency chain ────────────────────────
    scenarios.append(CognitiveScenario(
        id="cog_05_planning_chain",
        name="Multi-Step Dependency Planning",
        description="A 4-step dependency chain. Can reasoning infer the full transitive closure?",
        capability="planning",
        difficulty="hard",
        document_content="""# Build Pipeline

The build step depends on the compile step.
The compile step depends on the lint step.
The lint step depends on the parse step.
The parse step depends on the checkout step.
""",
        cognitive_checks=[
            CognitiveCheck(
                name="has_inferred_edges",
                description="Should infer transitive dependencies",
                check_type="has_inferred_edges",
                expected=True,
            ),
            CognitiveCheck(
                name="edge_count_increased",
                description="Should have significantly more edges after reasoning",
                check_type="edge_count_increased",
                expected=True,
            ),
        ],
    ))

    return scenarios


def run_cognitive_gauntlet(
    scenarios: list[CognitiveScenario] | None = None,
) -> CognitiveGauntletReport:
    """Run the cognitive gauntlet.

    For each scenario:
    1. Ingest the document to get an initial graph
    2. Run the cognitive orchestrator (reasoning + belief revision)
    3. Check cognitive properties on the result
    """
    import tempfile
    from pathlib import Path
    from wordis_core.project import create_project
    from wordis_ingest.pipeline import ingest_text

    if scenarios is None:
        scenarios = seed_cognitive_scenarios()

    report = CognitiveGauntletReport()

    for scenario in scenarios:
        result = CognitiveScenarioResult(
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            capability=scenario.capability,
            difficulty=scenario.difficulty,
        )

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                project = create_project(Path(tmpdir) / "proj")
                doc, graph = ingest_text(
                    scenario.document_content,
                    f"{scenario.id}.md",
                    project,
                    fmt=scenario.document_format,
                )

                result.input_graph_id = graph.id
                result.nodes_before = graph.node_count()
                result.edges_before = graph.edge_count()

                # Apply patch factories (e.g., inject contradictions)
                for factory in scenario.patch_factories:
                    patch = factory(graph)
                    graph, _ = apply_patch(graph, patch)

                # Run cognitive cycle
                orchestrator = CognitiveOrchestrator()
                cycle_result = orchestrator.cycle(graph)

                final_graph = cycle_result.final_graph or graph

                result.output_graph_id = final_graph.id
                result.nodes_after = final_graph.node_count()
                result.edges_after = final_graph.edge_count()

                # Check cognitive properties
                for check in scenario.cognitive_checks:
                    checked = CognitiveCheck(
                        name=check.name,
                        description=check.description,
                        check_type=check.check_type,
                        expected=check.expected,
                    )

                    if check.check_type == "has_inferred_edges":
                        # Check if any edge has inferred=True in attributes
                        inferred = any(
                            e.attributes.get("inferred") is True
                            for e in final_graph.edges
                        )
                        checked.actual = inferred
                        checked.passed = inferred == check.expected

                    elif check.check_type == "edge_count_increased":
                        increased = result.edges_after > result.edges_before
                        checked.actual = increased
                        checked.passed = increased == check.expected

                    elif check.check_type == "has_contradictions_detected":
                        # Check if contradictions were found during the cycle
                        # (not after — they're resolved by then)
                        total_contras = sum(
                            r.contradictions_found for r in cycle_result.reasoning_results
                        ) + sum(
                            r.contradictions_processed for r in cycle_result.revision_results
                        )
                        checked.actual = total_contras > 0
                        checked.passed = checked.actual == check.expected

                    elif check.check_type == "has_superseded":
                        # Check if any node has epistemic_state=superseded
                        has_superseded = any(
                            n.epistemic_state == EpistemicState.superseded
                            for n in final_graph.nodes
                        )
                        checked.actual = has_superseded
                        checked.passed = has_superseded == check.expected

                    elif check.check_type == "has_active_only":
                        # Check if all nodes are active (no superseded/retracted)
                        # This is True when there are no contradictions to resolve
                        view = GraphView(final_graph)
                        active = view.active_nodes()
                        checked.actual = len(active) == final_graph.node_count()
                        checked.passed = checked.actual == check.expected

                    elif check.check_type == "all_epistemic_state":
                        # Check if all nodes have the expected epistemic state
                        # (checking the input graph, not the output)
                        all_state = all(
                            n.epistemic_state.value == check.expected
                            for n in graph.nodes
                        )
                        checked.actual = all_state
                        checked.passed = all_state

                    elif check.check_type == "has_epistemic_state":
                        # Check if any node has the expected epistemic state
                        has_state = any(
                            n.epistemic_state.value == check.expected
                            for n in final_graph.nodes
                        )
                        checked.actual = has_state
                        checked.passed = has_state

                    result.cognitive_checks.append(checked)
                    result.checks_total += 1
                    if checked.passed:
                        result.checks_passed += 1

        except Exception as e:
            result.error = str(e)

        report.add_result(result)

    return report
