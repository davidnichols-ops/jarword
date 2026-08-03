"""Tests for the explanation system — tracing reasoning chains.

Iteration 13 — the system can explain why it believes what it believes.
"""

import pytest
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    EpistemicState,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarvis_core.explanation import (
    EvidenceItem,
    Explanation,
    ExplanationEngine,
    ReasoningStep,
)


@pytest.fixture
def prov():
    return [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test text",
    )]


@pytest.fixture
def meta():
    return ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")


@pytest.fixture
def supported_graph(prov, meta):
    """A graph with supporting edges and contradictions."""
    nodes = [
        Node(id="n1", label="YOLO11", kind=NodeKind.tool, provenance=prov, confidence=0.9),
        Node(id="n2", label="Detection System", kind=NodeKind.system, provenance=prov, confidence=0.8),
        Node(id="n3", label="YOLO11", kind=NodeKind.claim, provenance=prov, confidence=0.3,
             epistemic_state=EpistemicState.superseded, superseded_by="n1"),
    ]
    edges = [
        Edge(id="e1", src="n2", dst="n1", kind=EdgeKind.relates_to, provenance=prov, confidence=0.7),
        Edge(id="e2", src="n1", dst="n3", kind=EdgeKind.contradicts, provenance=prov, confidence=0.8),
    ]
    return CogGraph(id="g1", project_id="p1", nodes=nodes, edges=edges, meta=meta)


class TestExplanationEngine:
    def test_explain_observed_node(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")

        assert exp.node_label == "YOLO11"
        assert exp.epistemic_state == "observed"
        assert exp.confidence == 0.9
        assert len(exp.evidence) > 0

    def test_explain_nonexistent_node(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "nonexistent")

        assert exp.node_label == "unknown"
        assert "not found" in exp.summary

    def test_provenance_evidence(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")

        prov_evidence = [e for e in exp.evidence if e.source == "provenance"]
        assert len(prov_evidence) >= 1
        assert prov_evidence[0].document_id == "doc1"

    def test_supporting_edge_evidence(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")

        support_evidence = [e for e in exp.evidence if e.source == "supporting_edge"]
        assert len(support_evidence) >= 1
        assert support_evidence[0].supporting_node_label == "Detection System"

    def test_contradicting_evidence(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")

        contra_evidence = [e for e in exp.evidence if e.source == "contradiction"]
        assert len(contra_evidence) >= 1

    def test_superseded_node_explanation(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n3")

        assert exp.epistemic_state == "superseded"
        assert len(exp.reasoning_chain) >= 2  # extraction + belief_revision
        revision_steps = [r for r in exp.reasoning_chain if r.step_type == "belief_revision"]
        assert len(revision_steps) >= 1

    def test_supersession_history(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n3")

        assert len(exp.supersession_history) >= 1
        assert exp.supersession_history[0]["superseded_by"] == "n1"

    def test_summary_generated(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")

        assert exp.summary != ""
        assert "YOLO11" in exp.summary
        assert "observed" in exp.summary

    def test_explain_all_nodes(self, supported_graph):
        engine = ExplanationEngine()
        explanations = engine.explain_graph(supported_graph)

        assert len(explanations) == 3
        assert "n1" in explanations
        assert "n2" in explanations
        assert "n3" in explanations

    def test_explanation_to_dict(self, supported_graph):
        engine = ExplanationEngine()
        exp = engine.explain(supported_graph, "n1")
        d = exp.to_dict()

        assert "node_id" in d
        assert "evidence" in d
        assert "reasoning_chain" in d
        assert "summary" in d

    def test_corroboration_evidence(self, prov, meta):
        """Same-label nodes should show corroboration."""
        nodes = [
            Node(id="n1", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.9),
            Node(id="n2", label="Same", kind=NodeKind.claim, provenance=prov, confidence=0.5),
        ]
        graph = CogGraph(id="g", project_id="p", nodes=nodes, edges=[], meta=meta)

        engine = ExplanationEngine()
        exp = engine.explain(graph, "n2")

        corr_evidence = [e for e in exp.evidence if e.source == "corroboration"]
        assert len(corr_evidence) >= 1  # n1 corroborates n2

    def test_inferred_node_reasoning_chain(self, prov, meta):
        """Inferred nodes should have an inference step in the reasoning chain."""
        node = Node(
            id="n1", label="Inferred", kind=NodeKind.concept,
            provenance=prov, confidence=0.7,
            epistemic_state=EpistemicState.inferred,
        )
        graph = CogGraph(id="g", project_id="p", nodes=[node], edges=[], meta=meta)

        engine = ExplanationEngine()
        exp = engine.explain(graph, "n1")

        inference_steps = [r for r in exp.reasoning_chain if r.step_type == "inference"]
        assert len(inference_steps) >= 1
