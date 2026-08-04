"""Tests for the widget framework."""

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)
from jarword_widgets import (
    ArchitectureWidget,
    DecisionWidget,
    PuzzleWidget,
    TimelineWidget,
    WidgetRegistry,
    default_registry,
)


@pytest.fixture
def sample_graph():
    """A sample CogGraph with diverse node/edge kinds."""
    prov = [Provenance(
        document_id="doc1", chunk_id="c1",
        char_start=0, char_end=10, snippet="test",
    )]
    meta = ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")

    nodes = [
        Node(id="n1", label="Detection System", kind=NodeKind.system, content="", provenance=prov, confidence=0.9),
        Node(id="n2", label="YOLO11", kind=NodeKind.tool, content="object detector", provenance=prov, confidence=0.85),
        Node(id="n3", label="CoreML", kind=NodeKind.tool, content="inference engine", provenance=prov, confidence=0.8),
        Node(id="n4", label="Detector Component", kind=NodeKind.component, content="", provenance=prov, confidence=0.7),
        Node(id="n5", label="Use YOLO vs EfficientNet", kind=NodeKind.decision, content="", provenance=prov, confidence=0.6),
        Node(id="n6", label="Speed-accuracy tradeoff", kind=NodeKind.tradeoff, content="", provenance=prov, confidence=0.7),
        Node(id="n7", label="Real-time requirement", kind=NodeKind.risk, content="", provenance=prov, confidence=0.5),
        Node(id="n8", label="What model to use?", kind=NodeKind.question, content="", provenance=prov, confidence=0.5),
        Node(id="n9", label="We assume GPU available", kind=NodeKind.assumption, content="", provenance=prov, confidence=0.4),
        Node(id="n10", label="Computer Vision", kind=NodeKind.topic, content="", provenance=prov, confidence=0.9),
    ]

    edges = [
        Edge(id="e1", src="n2", dst="n4", kind=EdgeKind.part_of, provenance=prov, confidence=0.8),
        Edge(id="e2", src="n4", dst="n1", kind=EdgeKind.part_of, provenance=prov, confidence=0.8),
        Edge(id="e3", src="n2", dst="n3", kind=EdgeKind.depends_on, provenance=prov, confidence=0.7),
        Edge(id="e4", src="n5", dst="n6", kind=EdgeKind.relates_to, provenance=prov, confidence=0.6),
        Edge(id="e5", src="n5", dst="n7", kind=EdgeKind.relates_to, provenance=prov, confidence=0.5),
        Edge(id="e6", src="n2", dst="n1", kind=EdgeKind.depends_on, provenance=prov, confidence=0.7),
    ]

    return CogGraph(
        id="g1",
        project_id="p1",
        parent_id=None,
        document_ids=["doc1"],
        nodes=nodes,
        edges=edges,
        meta=meta,
    )


class TestWidgetRegistry:
    def test_register_and_get(self):
        reg = WidgetRegistry()
        widget = DecisionWidget()
        reg.register(widget)
        assert reg.get("decision") is widget
        assert "decision" in reg.names()

    def test_unregister(self):
        reg = WidgetRegistry()
        reg.register(DecisionWidget())
        reg.unregister("decision")
        assert reg.get("decision") is None

    def test_all(self):
        reg = default_registry()
        widgets = reg.all()
        assert len(widgets) == 4
        names = {w.name for w in widgets}
        assert names == {"decision", "timeline", "architecture", "puzzle"}

    def test_render_unknown_widget(self, sample_graph):
        reg = WidgetRegistry()
        assert reg.render("nonexistent", sample_graph) is None

    def test_render_all(self, sample_graph):
        reg = default_registry()
        results = reg.render_all(sample_graph)
        assert len(results) == 4
        for r in results:
            assert r.widget_name
            assert r.render_type
            assert r.title
            assert isinstance(r.data, dict)


class TestDecisionWidget:
    def test_render(self, sample_graph):
        widget = DecisionWidget()
        result = widget.render(sample_graph)
        assert result.widget_name == "decision"
        assert result.render_type == "list"
        assert len(result.data["decisions"]) == 1
        assert result.data["decisions"][0]["decision"] == "Use YOLO vs EfficientNet"
        assert "Speed-accuracy tradeoff" in result.data["tradeoffs"]
        assert len(result.data["risks"]) == 1

    def test_empty_graph(self):
        meta = ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")
        graph = CogGraph(id="g", project_id="p", parent_id=None, document_ids=[], nodes=[], edges=[], meta=meta)
        widget = DecisionWidget()
        result = widget.render(graph)
        assert result.data["decisions"] == []
        assert result.data["tradeoffs"] == []


class TestTimelineWidget:
    def test_render_dag(self, sample_graph):
        widget = TimelineWidget()
        result = widget.render(sample_graph)
        assert result.widget_name == "timeline"
        assert result.render_type == "timeline"
        assert len(result.data["events"]) > 0
        assert "is_dag" in result.data

    def test_render_empty(self):
        meta = ExtractionMeta(model="test", prompt_id="p1", extracted_at="2026-01-01", provider="local", method="deterministic")
        graph = CogGraph(id="g", project_id="p", parent_id=None, document_ids=[], nodes=[], edges=[], meta=meta)
        widget = TimelineWidget()
        result = widget.render(graph)
        assert result.data["events"] == []


class TestArchitectureWidget:
    def test_render(self, sample_graph):
        widget = ArchitectureWidget()
        result = widget.render(sample_graph)
        assert result.widget_name == "architecture"
        assert result.render_type == "tree"
        assert len(result.data["hierarchy"]) == 1
        assert result.data["hierarchy"][0]["system"] == "Detection System"

    def test_bottlenecks(self, sample_graph):
        widget = ArchitectureWidget()
        result = widget.render(sample_graph)
        assert "bottlenecks" in result.data


class TestPuzzleWidget:
    def test_render(self, sample_graph):
        widget = PuzzleWidget()
        result = widget.render(sample_graph)
        assert result.widget_name == "puzzle"
        assert result.render_type == "custom"
        assert result.data["difficulty"] in {"beginner", "intermediate", "advanced", "expert"}
        assert "Computer Vision" in result.data["domains"]
        assert len(result.data["questions"]) == 1
        assert len(result.data["assumptions"]) == 1

    def test_complexity_score(self, sample_graph):
        widget = PuzzleWidget()
        result = widget.render(sample_graph)
        assert result.data["complexity_score"] > 0
        assert "graph_stats" in result.data


class TestWidgetProtocol:
    def test_widgets_implement_protocol(self):
        from jarword_widgets.registry import Widget
        widgets = [DecisionWidget(), TimelineWidget(), ArchitectureWidget(), PuzzleWidget()]
        for w in widgets:
            assert isinstance(w, Widget)
            assert hasattr(w, "name")
            assert hasattr(w, "display_name")
            assert hasattr(w, "description")
            assert hasattr(w, "node_kinds")
            assert hasattr(w, "edge_kinds")
            assert hasattr(w, "render")
