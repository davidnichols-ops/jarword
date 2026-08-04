"""Tests for graph-aware spell and grammar checker."""

from __future__ import annotations

import pytest
from jarword_core.graph.models import CogGraph, ExtractionMeta, Node, NodeKind
from jarword_core.spellcheck import (
    GraphSpellChecker,
    check_text,
)


@pytest.fixture
def sample_graph() -> CogGraph:
    nodes = [
        Node(id="n1", label="Neural Networks", kind=NodeKind.concept,
             content="Computational models inspired by biological neurons"),
        Node(id="n2", label="Backpropagation", kind=NodeKind.method,
             content="Training algorithm using gradient descent"),
        Node(id="n3", label="YOLO11", kind=NodeKind.tool,
             content="Object detection model"),
        Node(id="n4", label="Transformer", kind=NodeKind.concept,
             content="Attention-based neural network architecture"),
    ]
    return CogGraph(
        project_id="proj1", document_ids=["doc1"],
        nodes=nodes, edges=[], meta=ExtractionMeta(),
    )


class TestGraphSpellChecker:
    def test_graph_words_are_not_flagged(self, sample_graph):
        """Words from the graph dictionary should not be flagged as errors."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The Backpropagation algorithm is efficient.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert not any("Backpropagation" in e.word for e in errors)

    def test_unknown_words_are_flagged(self, sample_graph):
        """Unknown words should be flagged as potential errors."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The xyzqwerty function is broken.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert any("xyzqwerty" in e.word for e in errors)

    def test_common_english_not_flagged(self, sample_graph):
        """Common English words should not be flagged."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The quick brown fox jumps.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert len(errors) == 0

    def test_numbers_not_flagged(self, sample_graph):
        """Numbers should not be flagged."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The model achieved 95.5 accuracy.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert not any("95" in e.word for e in errors)

    def test_acronyms_not_flagged(self, sample_graph):
        """All-caps acronyms should not be flagged."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The API and SDK are ready.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert not any(e.word in ("API", "SDK") for e in errors)

    def test_hyphenated_terms_not_flagged(self, sample_graph):
        """Hyphenated technical terms should not be flagged."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("The state-of-the-art model works.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert not any("state-of-the-art" in e.word for e in errors)

    def test_graph_word_count(self, sample_graph):
        """Should count words extracted from graph."""
        checker = GraphSpellChecker(sample_graph)
        assert checker.graph_word_count > 0

    def test_update_graph(self, sample_graph):
        """Should update dictionary when graph changes."""
        checker = GraphSpellChecker(sample_graph)
        new_graph = CogGraph(
            project_id="p", document_ids=[],
            nodes=[Node(id="x", label="CompletelyNewTerm", kind=NodeKind.concept, content="new")],
            edges=[], meta=ExtractionMeta(),
        )
        checker.update_graph(new_graph)
        assert "completelynewterm" in checker._graph_words

    def test_double_space_detected(self, sample_graph):
        """Should detect double spaces as grammar errors."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("This  has a double space.")
        grammar_errors = [e for e in result.errors if e.is_grammar]
        assert any("  " in e.word for e in grammar_errors)

    def test_space_before_punctuation(self, sample_graph):
        """Should detect space before punctuation."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("This is wrong , see?")
        grammar_errors = [e for e in result.errors if e.is_grammar]
        assert any("," in e.word for e in grammar_errors)

    def test_missing_space_after_punctuation(self, sample_graph):
        """Should detect missing space after punctuation."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("This is wrong.the end.")
        grammar_errors = [e for e in result.errors if e.is_grammar]
        assert any(".t" in e.word for e in grammar_errors)

    def test_common_misspelling_suggestions(self, sample_graph):
        """Should suggest corrections for common misspellings."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("I recieve the data.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert any("recieve" in e.word for e in errors)
        assert any("receive" in e.suggestions for e in errors)

    def test_checked_words_count(self, sample_graph):
        """Should count the number of words checked."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("one two three four five")
        assert result.checked_words == 5

    def test_graph_words_ignored_count(self, sample_graph):
        """Should count how many graph words were ignored."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("Backpropagation Transformer")
        assert result.graph_words_ignored > 0

    def test_empty_text(self, sample_graph):
        """Empty text should produce no errors."""
        checker = GraphSpellChecker(sample_graph)
        result = checker.check("")
        assert len(result.errors) == 0

    def test_no_graph(self):
        """Should work without a graph (just common English)."""
        checker = GraphSpellChecker(None)
        result = checker.check("The quick brown fox.")
        errors = [e for e in result.errors if not e.is_grammar]
        assert len(errors) == 0

    def test_convenience_function(self, sample_graph):
        """check_text should work as a convenience function."""
        result = check_text("This is teh test.", sample_graph)
        errors = [e for e in result.errors if not e.is_grammar]
        assert any("teh" in e.word for e in errors)

    def test_edit_distance(self, sample_graph):
        """Edit distance should work correctly."""
        checker = GraphSpellChecker(sample_graph)
        assert checker._edit_distance("hello", "hello") == 0
        assert checker._edit_distance("hello", "hallo") == 1
        assert checker._edit_distance("hello", "world") == 4
