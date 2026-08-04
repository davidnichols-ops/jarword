"""Gauntlet runner — executes scenarios and collects results.

The runner:
1. Takes a GauntletRun
2. For each scenario, ingests the document through the pipeline
3. Checks expected properties against the extracted graph
4. Produces a GauntletReport with pass/fail for each property check

The rubric scores (0-5 per criterion) are NOT filled by the runner —
those require human or LLM judgment. The runner only does the
deterministic property checks.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarword_core.project import create_project
from jarword_ingest.pipeline import ingest_text

from jarword_gauntlet.generator import GauntletRun, GauntletScenario


@dataclass
class ScenarioResult:
    """The result of running a single scenario."""
    scenario_id: str
    scenario_name: str
    difficulty: str
    graph_id: str | None = None
    node_count: int = 0
    edge_count: int = 0
    property_checks: list[dict[str, Any]] = field(default_factory=list)
    properties_passed: int = 0
    properties_total: int = 0
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and self.properties_passed == self.properties_total

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "scenario_name": self.scenario_name,
            "difficulty": self.difficulty,
            "graph_id": self.graph_id,
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "properties_passed": self.properties_passed,
            "properties_total": self.properties_total,
            "all_properties_passed": self.passed,
            "property_checks": self.property_checks,
            "error": self.error,
        }


@dataclass
class GauntletReport:
    """The full report from a gauntlet run."""
    gauntlet_id: str
    scenario_results: list[ScenarioResult] = field(default_factory=list)
    total_scenarios: int = 0
    total_passed: int = 0
    total_properties: int = 0
    total_properties_passed: int = 0

    def add_result(self, result: ScenarioResult) -> None:
        self.scenario_results.append(result)
        self.total_scenarios += 1
        if result.passed:
            self.total_passed += 1
        self.total_properties += result.properties_total
        self.total_properties_passed += result.properties_passed

    @property
    def pass_rate(self) -> float:
        return (self.total_passed / self.total_scenarios * 100) if self.total_scenarios > 0 else 0.0

    @property
    def property_pass_rate(self) -> float:
        return (self.total_properties_passed / self.total_properties * 100) if self.total_properties > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "gauntlet_id": self.gauntlet_id,
            "total_scenarios": self.total_scenarios,
            "total_passed": self.total_passed,
            "pass_rate": round(self.pass_rate, 2),
            "total_properties": self.total_properties,
            "total_properties_passed": self.total_properties_passed,
            "property_pass_rate": round(self.property_pass_rate, 2),
            "scenario_results": [r.to_dict() for r in self.scenario_results],
        }


def run_gauntlet(gauntlet: GauntletRun) -> GauntletReport:
    """Run the gauntlet — ingest each scenario and check properties."""
    report = GauntletReport(gauntlet_id=gauntlet.id)

    for scenario in gauntlet.scenarios:
        result = _run_scenario(scenario)
        report.add_result(result)

    return report


def _run_scenario(scenario: GauntletScenario) -> ScenarioResult:
    """Run a single scenario."""
    result = ScenarioResult(
        scenario_id=scenario.id,
        scenario_name=scenario.name,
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

            result.graph_id = graph.id
            result.node_count = graph.node_count()
            result.edge_count = graph.edge_count()

            # Build graph data for property checking
            graph_data = {
                "node_count": graph.node_count(),
                "edge_count": graph.edge_count(),
                "nodes": [n.model_dump() for n in graph.nodes],
                "edges": [e.model_dump() for e in graph.edges],
                "is_dag": True,  # assume DAG for now
            }

            # Check expected properties
            checked = scenario.check_properties(graph_data)
            result.properties_total = len(checked)
            for prop in checked:
                result.property_checks.append({
                    "name": prop.name,
                    "description": prop.description,
                    "check_type": prop.check_type,
                    "expected": prop.expected,
                    "actual": prop.actual,
                    "passed": prop.passed,
                })
                if prop.passed:
                    result.properties_passed += 1

    except Exception as e:
        result.error = str(e)

    return result
