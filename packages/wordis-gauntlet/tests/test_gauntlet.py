"""Tests for the Operator Gauntlet."""

from wordis_gauntlet import (
    ExpectedProperty,
    RubricCriterion,
    default_rubric,
    generate_eval_placeholders,
    generate_gauntlet,
    run_gauntlet,
    seed_scenarios,
)


class TestRubric:
    def test_default_rubric_has_criteria(self):
        rubric = default_rubric()
        assert len(rubric.criteria) == 10
        assert rubric.name == "Operator Gauntlet v1"

    def test_criterion_scoring(self):
        criterion = RubricCriterion(id="test", name="Test", description="desc", weight=2.0)
        score = criterion.score(4)
        assert score.raw_score == 4
        assert score.weighted_score == 8.0
        assert score.max_weighted == 10.0

    def test_criterion_score_clamping(self):
        criterion = RubricCriterion(id="test", name="Test", description="desc")
        score = criterion.score(10)  # Above max
        assert score.raw_score == 5  # Clamped to max
        score = criterion.score(-1)  # Below min
        assert score.raw_score == 0  # Clamped to min

    def test_rubric_final_score(self):
        rubric = default_rubric()
        scores = {c.id: 5 for c in rubric.criteria}
        result = rubric.final_score(scores)
        assert result.percentage == 100.0
        assert result.grade == "A"

    def test_rubric_partial_score(self):
        rubric = default_rubric()
        scores = {c.id: 3 for c in rubric.criteria}
        result = rubric.final_score(scores)
        assert 50 < result.percentage < 70
        assert result.grade in {"C", "D"}

    def test_rubric_zero_score(self):
        rubric = default_rubric()
        scores = {c.id: 0 for c in rubric.criteria}
        result = rubric.final_score(scores)
        assert result.percentage == 0.0
        assert result.grade == "F"

    def test_score_to_dict(self):
        rubric = default_rubric()
        scores = {c.id: 4 for c in rubric.criteria}
        result = rubric.final_score(scores)
        d = result.to_dict()
        assert "criteria" in d
        assert len(d["criteria"]) == 10
        assert d["percentage"] > 0


class TestGenerator:
    def test_seed_scenarios(self):
        scenarios = seed_scenarios()
        assert len(scenarios) == 3
        assert scenarios[0].difficulty == "easy"
        assert scenarios[1].difficulty == "medium"
        assert scenarios[2].difficulty == "hard"

    def test_scenario_has_expected_properties(self):
        scenarios = seed_scenarios()
        for s in scenarios:
            assert len(s.expected_properties) > 0
            for prop in s.expected_properties:
                assert prop.name
                assert prop.check_type
                assert prop.expected is not None

    def test_generate_gauntlet(self):
        run = generate_gauntlet()
        assert run.id == "gauntlet_v1"
        assert len(run.scenarios) == 3

    def test_gauntlet_to_dict(self):
        run = generate_gauntlet()
        d = run.to_dict()
        assert d["scenario_count"] == 3
        assert "scenarios" in d

    def test_eval_placeholders(self):
        run = generate_gauntlet()
        placeholders = generate_eval_placeholders(run)
        assert placeholders["gauntlet_id"] == "gauntlet_v1"
        assert len(placeholders["scenarios"]) == 3
        for s in placeholders["scenarios"]:
            assert "scores" in s
            # Each score should be None (unfilled)
            for criterion_id, score_data in s["scores"].items():
                assert score_data["score"] is None


class TestPropertyChecks:
    def test_check_count_min(self):
        prop = ExpectedProperty("min", "desc", "count_min", 4)
        scenario = type("S", (), {
            "id": "s1", "name": "test", "description": "",
            "document_content": "", "document_format": "md",
            "difficulty": "easy", "expected_properties": [prop],
            "expected_scores": {},
            "check_properties": lambda self, gd: [prop],
        })()
        # Directly test the property check logic
        graph_data = {"node_count": 5}
        from wordis_gauntlet.generator import GauntletScenario
        real_scenario = GauntletScenario(
            id="s1", name="test", description="",
            document_content="", document_format="md",
            difficulty="easy",
            expected_properties=[prop],
        )
        results = real_scenario.check_properties(graph_data)
        assert results[0].passed is True
        assert results[0].actual == 5

    def test_check_contains_label(self):
        prop = ExpectedProperty("has_x", "desc", "contains_label", "YOLO11")
        from wordis_gauntlet.generator import GauntletScenario
        scenario = GauntletScenario(
            id="s1", name="test", description="",
            document_content="", document_format="md",
            difficulty="easy",
            expected_properties=[prop],
        )
        graph_data = {"nodes": [{"label": "YOLO11", "kind": "tool"}]}
        results = scenario.check_properties(graph_data)
        assert results[0].passed is True

    def test_check_contains_label_missing(self):
        prop = ExpectedProperty("has_x", "desc", "contains_label", "Missing")
        from wordis_gauntlet.generator import GauntletScenario
        scenario = GauntletScenario(
            id="s1", name="test", description="",
            document_content="", document_format="md",
            difficulty="easy",
            expected_properties=[prop],
        )
        graph_data = {"nodes": [{"label": "YOLO11", "kind": "tool"}]}
        results = scenario.check_properties(graph_data)
        assert results[0].passed is False


class TestRunner:
    def test_run_gauntlet(self):
        run = generate_gauntlet()
        report = run_gauntlet(run)
        assert report.total_scenarios == 3
        assert report.total_properties > 0
        # At least the easy scenario should pass most properties
        assert report.total_properties_passed > 0

    def test_report_to_dict(self):
        run = generate_gauntlet()
        report = run_gauntlet(run)
        d = report.to_dict()
        assert "scenario_results" in d
        assert len(d["scenario_results"]) == 3
        assert "pass_rate" in d
        assert "property_pass_rate" in d

    def test_easy_scenario_passes(self):
        """The easy scenario should pass most property checks."""
        run = generate_gauntlet()
        report = run_gauntlet(run)
        easy_result = report.scenario_results[0]
        assert easy_result.difficulty == "easy"
        assert easy_result.error is None
        assert easy_result.node_count > 0
