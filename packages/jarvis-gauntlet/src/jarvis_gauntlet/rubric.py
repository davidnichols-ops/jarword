"""Operator Gauntlet rubric — scoring criteria for cognitive extraction quality.

Each criterion is scored 0-5:
  0 = complete failure
  1 = minimal coverage
  2 = partial coverage
  3 = adequate coverage
  4 = strong coverage
  5 = excellent coverage

The rubric is the contract between the gauntlet and the evaluator (human or LLM).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RubricCriterion:
    """A single scoring criterion."""
    id: str
    name: str
    description: str
    weight: float = 1.0
    max_score: int = 5

    def score(self, value: int) -> CriterionScore:
        clamped = max(0, min(self.max_score, value))
        return CriterionScore(
            criterion_id=self.id,
            criterion_name=self.name,
            raw_score=clamped,
            weighted_score=clamped * self.weight,
            max_weighted=self.max_score * self.weight,
        )


@dataclass
class CriterionScore:
    """The score for a single criterion."""
    criterion_id: str
    criterion_name: str
    raw_score: int
    weighted_score: float
    max_weighted: float
    notes: str = ""

    @property
    def ratio(self) -> float:
        return self.weighted_score / self.max_weighted if self.max_weighted > 0 else 0.0


@dataclass
class Rubric:
    """A collection of scoring criteria."""
    name: str
    description: str
    criteria: list[RubricCriterion] = field(default_factory=list)

    def add(self, criterion: RubricCriterion) -> None:
        self.criteria.append(criterion)

    def total_max(self) -> float:
        return sum(c.max_score * c.weight for c in self.criteria)

    def score_all(self, scores: dict[str, int]) -> list[CriterionScore]:
        results = []
        for criterion in self.criteria:
            value = scores.get(criterion.id, 0)
            results.append(criterion.score(value))
        return results

    def final_score(self, scores: dict[str, int]) -> GauntletScore:
        criterion_scores = self.score_all(scores)
        total_weighted = sum(cs.weighted_score for cs in criterion_scores)
        total_max = self.total_max()
        return GauntletScore(
            rubric_name=self.name,
            criterion_scores=criterion_scores,
            total_weighted=total_weighted,
            total_max=total_max,
            percentage=(total_weighted / total_max * 100) if total_max > 0 else 0.0,
        )


@dataclass
class GauntletScore:
    """The final score for a gauntlet run."""
    rubric_name: str
    criterion_scores: list[CriterionScore]
    total_weighted: float
    total_max: float
    percentage: float

    @property
    def grade(self) -> str:
        if self.percentage >= 90:
            return "A"
        elif self.percentage >= 80:
            return "B"
        elif self.percentage >= 70:
            return "C"
        elif self.percentage >= 60:
            return "D"
        else:
            return "F"

    def to_dict(self) -> dict:
        return {
            "rubric_name": self.rubric_name,
            "total_weighted": self.total_weighted,
            "total_max": self.total_max,
            "percentage": round(self.percentage, 2),
            "grade": self.grade,
            "criteria": [
                {
                    "id": cs.criterion_id,
                    "name": cs.criterion_name,
                    "raw_score": cs.raw_score,
                    "weighted_score": cs.weighted_score,
                    "max_weighted": cs.max_weighted,
                    "ratio": round(cs.ratio, 3),
                    "notes": cs.notes,
                }
                for cs in self.criterion_scores
            ],
        }


def default_rubric() -> Rubric:
    """The default Operator Gauntlet rubric — 10 criteria covering the full pipeline."""
    rubric = Rubric(
        name="Operator Gauntlet v1",
        description="Evaluates cognitive extraction quality across 10 dimensions.",
    )

    rubric.add(RubricCriterion(
        id="entity_coverage",
        name="Entity Coverage",
        description="Are all significant entities (tools, systems, methods) extracted from the source?",
        weight=1.5,
    ))
    rubric.add(RubricCriterion(
        id="relation_accuracy",
        name="Relation Accuracy",
        description="Are the relationships between entities correct? (depends_on, implements, etc.)",
        weight=1.5,
    ))
    rubric.add(RubricCriterion(
        id="provenance_completeness",
        name="Provenance Completeness",
        description="Does every node have provenance pointing to the source text?",
        weight=2.0,
    ))
    rubric.add(RubricCriterion(
        id="provenance_precision",
        name="Provenance Precision",
        description="Does the provenance span the correct text, not just approximately?",
        weight=1.5,
    ))
    rubric.add(RubricCriterion(
        id="graph_structure",
        name="Graph Structure",
        description="Is the graph well-structured? (DAG, no orphan nodes unless intentional, reasonable density)",
        weight=1.0,
    ))
    rubric.add(RubricCriterion(
        id="confidence_calibration",
        name="Confidence Calibration",
        description="Are confidence scores reasonable? High for clear extractions, low for ambiguous ones?",
        weight=1.0,
    ))
    rubric.add(RubricCriterion(
        id="no_hallucination",
        name="No Hallucination",
        description="Are there any nodes or edges not supported by the source text? (5 = none, 0 = many)",
        weight=2.0,
    ))
    rubric.add(RubricCriterion(
        id="chunk_quality",
        name="Chunk Quality",
        description="Are the document chunks well-formed? (reasonable boundaries, no lossy splits)",
        weight=0.5,
    ))
    rubric.add(RubricCriterion(
        id="kind_correctness",
        name="Node Kind Correctness",
        description="Are node kinds (concept, tool, method, etc.) correctly assigned?",
        weight=1.0,
    ))
    rubric.add(RubricCriterion(
        id="completeness_vs_human",
        name="Completeness vs Human Baseline",
        description="Compared to a human-extracted graph, what fraction of nodes/edges are captured?",
        weight=1.5,
    ))

    return rubric
