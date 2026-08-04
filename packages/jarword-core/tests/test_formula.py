"""Tests for the formula engine."""

from __future__ import annotations

import pytest
from jarword_core.formula import (
    FormulaEngine,
    evaluate_formula,
    make_cell_id,
    parse_cell_id,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
)


@pytest.fixture
def sample_graph() -> CogGraph:
    nodes = [
        Node(id="n1", label="Neural Networks", kind=NodeKind.concept, content="AI models"),
        Node(id="n2", label="Backpropagation", kind=NodeKind.method, content="Training algo"),
    ]
    edges = [Edge(id="e1", src="n1", dst="n2", kind=EdgeKind.depends_on)]
    return CogGraph(
        project_id="p", document_ids=[], nodes=nodes, edges=edges, meta=ExtractionMeta(),
    )


class TestCellIdParsing:
    def test_parse_a1(self):
        assert parse_cell_id("A1") == (1, 0)

    def test_parse_b3(self):
        assert parse_cell_id("B3") == (3, 1)

    def test_parse_aa1(self):
        assert parse_cell_id("AA1") == (1, 26)

    def test_parse_invalid(self):
        assert parse_cell_id("invalid") is None

    def test_make_cell_id_a1(self):
        assert make_cell_id(1, 0) == "A1"

    def test_make_cell_id_b3(self):
        assert make_cell_id(3, 1) == "B3"

    def test_roundtrip(self):
        for row, col in [(1, 0), (5, 3), (10, 25)]:
            cid = make_cell_id(row, col)
            assert parse_cell_id(cid) == (row, col)


class TestArithmeticFormulas:
    def test_simple_addition(self):
        result = evaluate_formula("=1 + 2")
        assert result.value == 3
        assert not result.is_error

    def test_multiplication(self):
        result = evaluate_formula("=3 * 4")
        assert result.value == 12

    def test_complex_arithmetic(self):
        result = evaluate_formula("=(2 + 3) * 4")
        assert result.value == 20

    def test_division(self):
        result = evaluate_formula("=10 / 2")
        assert result.value == 5

    def test_percentage(self):
        result = evaluate_formula("=50%")
        assert result.value == 0.5

    def test_cell_reference(self):
        engine = FormulaEngine(cells={"A1": 10, "B1": 20})
        result = engine.evaluate("=A1 + B1")
        assert result.value == 30

    def test_dependencies_extracted(self):
        engine = FormulaEngine(cells={"A1": 10, "B1": 20})
        result = engine.evaluate("=A1 + B1")
        assert "A1" in result.dependencies
        assert "B1" in result.dependencies


class TestBuiltInFunctions:
    def test_sum(self):
        result = evaluate_formula("=SUM(1, 2, 3)")
        assert result.value == 6

    def test_sum_with_list(self):
        result = evaluate_formula("=SUM([1, 2, 3])")
        assert result.value == 6

    def test_avg(self):
        result = evaluate_formula("=AVG(10, 20, 30)")
        assert result.value == 20

    def test_max(self):
        result = evaluate_formula("=MAX(1, 5, 3)")
        assert result.value == 5

    def test_min(self):
        result = evaluate_formula("=MIN(1, 5, 3)")
        assert result.value == 1

    def test_concat(self):
        result = evaluate_formula('=CONCAT("Hello", " ", "World")')
        assert result.value == "Hello World"

    def test_upper(self):
        result = evaluate_formula('=UPPER("hello")')
        assert result.value == "HELLO"

    def test_lower(self):
        result = evaluate_formula('=LOWER("HELLO")')
        assert result.value == "hello"

    def test_len(self):
        result = evaluate_formula('=LEN("hello")')
        assert result.value == 5

    def test_count(self):
        result = evaluate_formula("=COUNT(1, 2, 3)")
        assert result.value == 3

    def test_if_true(self):
        result = evaluate_formula('=IF(1, "yes", "no")')
        assert result.value == "yes"

    def test_if_false(self):
        result = evaluate_formula('=IF(0, "yes", "no")')
        assert result.value == "no"


class TestGraphFormulas:
    def test_graph_query(self, sample_graph):
        result = evaluate_formula('=GRAPH("kind:concept")', graph=sample_graph)
        assert not result.is_error
        assert isinstance(result.value, list)
        assert "Neural Networks" in result.value

    def test_graph_without_graph(self):
        result = evaluate_formula('=GRAPH("kind:concept")')
        assert result.is_error
        assert "No graph" in result.error

    def test_node_reference(self, sample_graph):
        result = evaluate_formula('=NODE("Neural Networks")', graph=sample_graph)
        assert result.value == "AI models"

    def test_node_not_found(self, sample_graph):
        result = evaluate_formula('=NODE("Nonexistent")', graph=sample_graph)
        assert result.is_error


class TestLLMFormulas:
    def test_llm_without_provider(self):
        result = evaluate_formula('=LLM("summarize", "text")')
        assert result.is_error
        assert "LLM provider" in result.error
        assert result.is_lazy

    def test_llm_with_mock_provider(self):
        class MockProvider:
            def generate(self, prompt: str) -> str:
                return f"Response to: {prompt[:20]}"

        result = evaluate_formula('=LLM("summarize", "some text")', llm_provider=MockProvider())
        assert not result.is_error
        assert "Response to" in result.value


class TestErrorHandling:
    def test_empty_formula(self):
        result = evaluate_formula("=")
        assert result.is_error

    def test_invalid_function(self):
        result = evaluate_formula("=UNKNOWN(1, 2)")
        assert result.is_error

    def test_non_formula_returns_literal(self):
        result = evaluate_formula("just text")
        assert result.value == "just text"
        assert not result.is_error

    def test_division_by_zero(self):
        result = evaluate_formula("=1/0")
        assert result.is_error


class TestCellUpdates:
    def test_set_cell_updates_value(self):
        engine = FormulaEngine(cells={"A1": 10})
        assert engine.evaluate("=A1 * 2").value == 20
        engine.set_cell("A1", 20)
        assert engine.evaluate("=A1 * 2").value == 40

    def test_cache_invalidation(self):
        engine = FormulaEngine(cells={"A1": 10})
        engine.evaluate("=A1 + 1")
        engine.set_cell("A1", 20)
        result = engine.evaluate("=A1 + 1")
        assert result.value == 21
