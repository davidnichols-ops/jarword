"""Gauntlet generator — creates test scenarios from seed documents.

Each scenario is a (document, expected_graph_properties) pair. The expected
properties are deterministic — they describe what a correct extraction should
find, without requiring an LLM to produce them.

The generator produces:
1. Seed documents (deterministic, embedded in the package)
2. Expected extraction properties (entity counts, relation types, key labels)
3. Eval placeholders (score slots to be filled by human or LLM judge)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarword_gauntlet.rubric import Rubric, default_rubric


@dataclass
class ExpectedProperty:
    """A property that the extracted graph should have."""
    name: str
    description: str
    check_type: str  # "count_min" | "count_max" | "contains_label" | "contains_kind" | "is_dag" | "has_edge_kind"
    expected: Any
    actual: Any | None = None
    passed: bool | None = None


@dataclass
class GauntletScenario:
    """A single test scenario in the gauntlet."""
    id: str
    name: str
    description: str
    document_content: str
    document_format: str
    difficulty: str  # "easy" | "medium" | "hard"
    expected_properties: list[ExpectedProperty] = field(default_factory=list)
    expected_scores: dict[str, int] = field(default_factory=dict)

    def check_properties(self, graph_data: dict[str, Any]) -> list[ExpectedProperty]:
        """Check expected properties against an extracted graph."""
        results = []
        for prop in self.expected_properties:
            checked = ExpectedProperty(
                name=prop.name,
                description=prop.description,
                check_type=prop.check_type,
                expected=prop.expected,
            )

            if prop.check_type == "count_min":
                actual = graph_data.get("node_count", 0)
                checked.actual = actual
                checked.passed = actual >= prop.expected

            elif prop.check_type == "count_max":
                actual = graph_data.get("node_count", 0)
                checked.actual = actual
                checked.passed = actual <= prop.expected

            elif prop.check_type == "contains_label":
                labels = [n["label"] for n in graph_data.get("nodes", [])]
                checked.actual = prop.expected in labels
                checked.passed = prop.expected in labels

            elif prop.check_type == "contains_kind":
                kinds = [n["kind"] for n in graph_data.get("nodes", [])]
                checked.actual = prop.expected in kinds
                checked.passed = prop.expected in kinds

            elif prop.check_type == "is_dag":
                actual = graph_data.get("is_dag", False)
                checked.actual = actual
                checked.passed = actual == prop.expected

            elif prop.check_type == "has_edge_kind":
                edge_kinds = [e["kind"] for e in graph_data.get("edges", [])]
                checked.actual = prop.expected in edge_kinds
                checked.passed = prop.expected in edge_kinds

            results.append(checked)

        return results


@dataclass
class GauntletRun:
    """A complete gauntlet run — all scenarios + scores."""
    id: str
    scenarios: list[GauntletScenario] = field(default_factory=list)
    rubric: Rubric = field(default_factory=default_rubric)
    results: list[dict[str, Any]] = field(default_factory=list)

    def add_scenario(self, scenario: GauntletScenario) -> None:
        self.scenarios.append(scenario)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rubric": self.rubric.name,
            "scenario_count": len(self.scenarios),
            "scenarios": [
                {
                    "id": s.id,
                    "name": s.name,
                    "difficulty": s.difficulty,
                    "description": s.description,
                    "expected_properties": [
                        {
                            "name": p.name,
                            "check_type": p.check_type,
                            "expected": p.expected,
                        }
                        for p in s.expected_properties
                    ],
                    "expected_scores": s.expected_scores,
                }
                for s in self.scenarios
            ],
        }


def seed_scenarios() -> list[GauntletScenario]:
    """Generate the seed scenarios for the Operator Gauntlet.

    These are deterministic test documents with known expected properties.
    They range from easy (simple technical text) to hard (dense academic prose).
    """
    scenarios = []

    # Scenario 1: Easy — simple tool description
    scenarios.append(GauntletScenario(
        id="scenario_01_easy_tools",
        name="Simple Tool Description",
        description="A short text mentioning tools and their dependencies. Easy to extract.",
        difficulty="easy",
        document_format="md",
        document_content="""# Object Detection Pipeline

We use YOLO11 for real-time object detection. The model runs on CoreML
for inference on Apple Silicon. OpenCV handles image preprocessing.
The pipeline depends on PyTorch for model training.
""",
        expected_properties=[
            ExpectedProperty("min_nodes", "At least 4 tool entities", "count_min", 4),
            ExpectedProperty("has_yolo", "Contains YOLO11", "contains_label", "YOLO11"),
            ExpectedProperty("has_coreml", "Contains CoreML", "contains_label", "CoreML"),
            ExpectedProperty("has_tool_kind", "Has tool nodes", "contains_kind", "tool"),
            ExpectedProperty("has_dependency", "Has dependency edges", "has_edge_kind", "depends_on"),
        ],
        expected_scores={
            "entity_coverage": 5,
            "relation_accuracy": 4,
            "provenance_completeness": 4,
            "no_hallucination": 5,
            "kind_correctness": 5,
        },
    ))

    # Scenario 2: Medium — system architecture
    scenarios.append(GauntletScenario(
        id="scenario_02_medium_arch",
        name="System Architecture",
        description="A system architecture description with components, tradeoffs, and decisions.",
        difficulty="medium",
        document_format="md",
        document_content="""# System Architecture

The detection system consists of three components: preprocessing,
inference, and postprocessing. Preprocessing uses OpenCV for image
normalization. Inference uses YOLO11 running on CoreML. Postprocessing
applies non-maximum suppression.

We chose YOLO11 over EfficientNet due to the speed-accuracy tradeoff.
YOLO11 provides 45 FPS while EfficientNet only reaches 12 FPS on the
same hardware. The main risk is real-time requirement: if FPS drops
below 30, the pipeline fails.

The system assumes a GPU is available for inference.
""",
        expected_properties=[
            ExpectedProperty("min_nodes", "At least 6 nodes", "count_min", 6),
            ExpectedProperty("has_system", "Contains a system node", "contains_kind", "system"),
            ExpectedProperty("has_component", "Contains component nodes", "contains_kind", "component"),
            ExpectedProperty("has_decision", "Contains a decision node", "contains_kind", "decision"),
            ExpectedProperty("has_tradeoff", "Contains a tradeoff node", "contains_kind", "tradeoff"),
            ExpectedProperty("has_risk", "Contains a risk node", "contains_kind", "risk"),
            ExpectedProperty("has_assumption", "Contains an assumption", "contains_kind", "assumption"),
        ],
        expected_scores={
            "entity_coverage": 4,
            "relation_accuracy": 4,
            "provenance_completeness": 4,
            "no_hallucination": 4,
            "kind_correctness": 4,
            "completeness_vs_human": 4,
        },
    ))

    # Scenario 3: Hard — dense academic
    scenarios.append(GauntletScenario(
        id="scenario_03_hard_academic",
        name="Dense Academic Text",
        description="Dense academic prose with embedded claims, evidence, and reasoning chains.",
        difficulty="hard",
        document_format="md",
        document_content="""# On the Efficiency of Transformer-Based Object Detection

Recent work by Carion et al. (2020) introduced DETR, an end-to-end
object detection model that eliminates the need for hand-crafted
components like anchor boxes and non-maximum suppression. This
represents a paradigm shift from traditional two-stage detectors
like Faster R-CNN.

However, DETR requires significantly more training epochs (500 vs 12
for Faster R-CNN) to converge. This tradeoff between training cost
and architectural simplicity remains an open question.

The DETR architecture consists of a CNN backbone (typically ResNet-50),
a transformer encoder, and a transformer decoder. The backbone extracts
feature maps, which are processed by the encoder. The decoder takes
object queries and produces final detections.

We hypothesize that the convergence issue stems from the bipartite
matching loss, which creates a non-monotonic optimization landscape.
Evidence for this comes from the observation that removing the Hungarian
matching and using standard loss leads to faster convergence but
degraded performance.
""",
        expected_properties=[
            ExpectedProperty("min_nodes", "At least 8 nodes", "count_min", 8),
            ExpectedProperty("has_claim", "Contains claim nodes", "contains_kind", "claim"),
            ExpectedProperty("has_evidence", "Contains evidence nodes", "contains_kind", "evidence"),
            ExpectedProperty("has_method", "Contains method nodes", "contains_kind", "method"),
            ExpectedProperty("has_tradeoff", "Contains tradeoff", "contains_kind", "tradeoff"),
            ExpectedProperty("has_question", "Contains a question", "contains_kind", "question"),
        ],
        expected_scores={
            "entity_coverage": 3,
            "relation_accuracy": 3,
            "provenance_completeness": 3,
            "no_hallucination": 4,
            "kind_correctness": 3,
            "completeness_vs_human": 3,
        },
    ))

    return scenarios


def generate_gauntlet() -> GauntletRun:
    """Generate a complete Operator Gauntlet run with all seed scenarios."""
    run = GauntletRun(id="gauntlet_v1")
    for scenario in seed_scenarios():
        run.add_scenario(scenario)
    return run


def generate_eval_placeholders(run: GauntletRun) -> dict[str, Any]:
    """Generate eval placeholders for each scenario.

    These are empty score slots that can be filled by a human operator
    or an LLM judge. The structure matches the rubric criteria.
    """
    rubric = run.rubric
    placeholders = {
        "gauntlet_id": run.id,
        "rubric_name": rubric.name,
        "scenarios": [],
    }

    for scenario in run.scenarios:
        placeholder = {
            "scenario_id": scenario.id,
            "scenario_name": scenario.name,
            "difficulty": scenario.difficulty,
            "scores": {},
            "notes": "",
        }
        for criterion in rubric.criteria:
            placeholder["scores"][criterion.id] = {
                "score": None,  # 0-5, to be filled
                "notes": "",
            }
        placeholders["scenarios"].append(placeholder)

    return placeholders
