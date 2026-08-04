"""Tests for the Template System (task #538)."""

from __future__ import annotations

import pytest
from jarword_core.graph.models import CogGraph, Edge, EdgeKind, Node, NodeKind
from jarword_core.templates import (
    Template,
    TemplateRegistry,
    TemplateSection,
    default_registry,
    project_graph_to_template,
)

# ─── Fixtures ───────────────────────────────────────────────────────────


def _node(kind: NodeKind, label: str | None = None) -> Node:
    return Node(label=label or f"{kind.value}_1", kind=kind)


def _graph(nodes: list[Node], edges: list[Edge] | None = None) -> CogGraph:
    return CogGraph(project_id="test-project", nodes=nodes, edges=edges or [])


@pytest.fixture
def registry() -> TemplateRegistry:
    return default_registry()


# ─── Template / TemplateSection creation & validation ───────────────────


class TestTemplateModel:
    def test_template_section_defaults(self):
        section = TemplateSection(title="Intro")
        assert section.title == "Intro"
        assert section.node_kinds == []
        assert section.edge_kinds == []
        assert section.order == 0
        assert section.required is False

    def test_template_creation(self):
        t = Template(
            id="custom",
            name="Custom",
            description="A custom template",
            sections=[TemplateSection(title="A", order=1)],
            style="casual",
            export_format="html",
        )
        assert t.id == "custom"
        assert t.name == "Custom"
        assert t.description == "A custom template"
        assert len(t.sections) == 1
        assert t.style == "casual"
        assert t.export_format == "html"

    def test_template_ordered_sections_sorts_by_order(self):
        t = Template(
            id="ordered",
            name="Ordered",
            sections=[
                TemplateSection(title="Third", order=3),
                TemplateSection(title="First", order=1),
                TemplateSection(title="Second", order=2),
            ],
        )
        titles = [s.title for s in t.ordered_sections()]
        assert titles == ["First", "Second", "Third"]

    def test_template_default_style_and_format(self):
        t = Template(id="x", name="X")
        assert t.style == "academic"
        assert t.export_format == "markdown"

    def test_template_section_accepts_node_and_edge_kinds(self):
        section = TemplateSection(
            title="Methods",
            node_kinds=[NodeKind.method, NodeKind.tool],
            edge_kinds=[EdgeKind.implements, EdgeKind.requires],
            order=2,
            required=True,
        )
        assert NodeKind.method in section.node_kinds
        assert EdgeKind.requires in section.edge_kinds
        assert section.required is True


# ─── Built-in templates ─────────────────────────────────────────────────


class TestBuiltinTemplates:
    def test_registry_has_five_builtins(self, registry):
        ids = {t.id for t in registry.list_templates()}
        assert ids == {"academic", "technical", "learning", "blog", "blank"}
        assert len(registry) == 5

    def test_academic_template_sections(self, registry):
        t = registry.get("academic")
        assert t is not None
        titles = [s.title for s in t.ordered_sections()]
        assert titles == [
            "Abstract",
            "Introduction",
            "Methods",
            "Results",
            "Discussion",
            "References",
        ]
        assert t.style == "academic"
        assert t.export_format == "latex"

    def test_technical_template_sections(self, registry):
        t = registry.get("technical")
        assert t is not None
        titles = [s.title for s in t.ordered_sections()]
        assert titles == [
            "Overview",
            "Architecture",
            "Components",
            "Dependencies",
            "Risks",
            "Decisions",
        ]
        assert t.style == "technical"

    def test_learning_template_sections(self, registry):
        t = registry.get("learning")
        assert t is not None
        titles = [s.title for s in t.ordered_sections()]
        assert titles == ["Concepts", "Definitions", "Examples", "Questions", "Evidence"]
        assert t.style == "learning"

    def test_blog_template_sections(self, registry):
        t = registry.get("blog")
        assert t is not None
        titles = [s.title for s in t.ordered_sections()]
        assert titles == ["Hook", "Context", "Argument", "Evidence", "Conclusion"]
        assert t.style == "casual"
        assert t.export_format == "html"

    def test_blank_template_single_section(self, registry):
        t = registry.get("blank")
        assert t is not None
        sections = t.ordered_sections()
        assert len(sections) == 1
        assert sections[0].title == "Content"
        # Blank accepts every node kind.
        assert NodeKind.concept in sections[0].node_kinds
        assert NodeKind.risk in sections[0].node_kinds


# ─── TemplateRegistry ───────────────────────────────────────────────────


class TestTemplateRegistry:
    def test_get_unknown_returns_none(self, registry):
        assert registry.get("does-not-exist") is None

    def test_register_and_get(self):
        reg = TemplateRegistry()
        custom = Template(id="custom", name="Custom", sections=[TemplateSection(title="S")])
        reg.register(custom)
        assert reg.get("custom") is custom
        assert len(reg) == 1
        assert "custom" in reg

    def test_register_overwrites_duplicate_id(self):
        reg = TemplateRegistry()
        reg.register(Template(id="dup", name="First"))
        reg.register(Template(id="dup", name="Second"))
        assert len(reg) == 1
        assert reg.get("dup").name == "Second"

    def test_list_templates_returns_all(self, registry):
        templates = registry.list_templates()
        assert len(templates) == 5
        assert all(isinstance(t, Template) for t in templates)

    def test_empty_registry(self):
        reg = TemplateRegistry()
        assert reg.list_templates() == []
        assert reg.get("anything") is None
        assert len(reg) == 0


# ─── project_graph_to_template ──────────────────────────────────────────


class TestProjectGraphToTemplate:
    def test_maps_nodes_to_correct_sections(self, registry):
        t = registry.get("academic")
        method_node = _node(NodeKind.method)
        evidence_node = _node(NodeKind.evidence)
        topic_node = _node(NodeKind.topic)
        graph = _graph([method_node, evidence_node, topic_node])

        result = project_graph_to_template(graph, t)

        assert result["Methods"] == [method_node.id]
        assert result["Results"] == [evidence_node.id]
        # topic maps to Abstract (first section accepting topic, order 0)
        assert result["Abstract"] == [topic_node.id]

    def test_required_sections_appear_even_when_empty(self, registry):
        t = registry.get("academic")
        graph = _graph([_node(NodeKind.method)])
        result = project_graph_to_template(graph, t)
        # Introduction is required but has no nodes -> still present and empty.
        assert "Introduction" in result
        assert result["Introduction"] == []
        assert "Methods" in result

    def test_optional_empty_sections_are_pruned(self, registry):
        t = registry.get("academic")
        graph = _graph([_node(NodeKind.method)])
        result = project_graph_to_template(graph, t)
        # Discussion is optional and empty -> should not appear.
        assert "Discussion" not in result

    def test_empty_graph_yields_only_required_sections(self, registry):
        t = registry.get("academic")
        graph = _graph([])
        result = project_graph_to_template(graph, t)
        required = {s.title for s in t.ordered_sections() if s.required}
        assert set(result.keys()) == required
        for node_ids in result.values():
            assert node_ids == []

    def test_unknown_node_kind_goes_to_unsorted(self, registry):
        """A template that doesn't accept a node kind collects it under Unsorted."""
        custom = Template(
            id="narrow",
            name="Narrow",
            sections=[
                TemplateSection(
                    title="OnlyConcepts",
                    node_kinds=[NodeKind.concept],
                    order=0,
                    required=True,
                )
            ],
        )
        graph = _graph([_node(NodeKind.concept), _node(NodeKind.risk)])
        result = project_graph_to_template(graph, custom)
        assert result["OnlyConcepts"] == [graph.nodes[0].id]
        assert result["Unsorted"] == [graph.nodes[1].id]

    def test_blank_template_collects_everything(self, registry):
        t = registry.get("blank")
        nodes = [_node(NodeKind.concept), _node(NodeKind.risk), _node(NodeKind.evidence)]
        graph = _graph(nodes)
        result = project_graph_to_template(graph, t)
        # Single "Content" section holds all node ids.
        assert list(result.keys()) == ["Content"]
        assert set(result["Content"]) == {n.id for n in nodes}

    def test_first_matching_section_wins(self):
        """When two sections accept the same kind, the earlier-ordered one wins."""
        custom = Template(
            id="dup-kind",
            name="Dup",
            sections=[
                TemplateSection(title="First", node_kinds=[NodeKind.concept], order=0, required=True),
                TemplateSection(title="Second", node_kinds=[NodeKind.concept], order=1, required=True),
            ],
        )
        graph = _graph([_node(NodeKind.concept)])
        result = project_graph_to_template(graph, custom)
        assert result["First"] == [graph.nodes[0].id]
        assert result["Second"] == []

    def test_result_values_are_node_ids_not_nodes(self, registry):
        t = registry.get("academic")
        node = _node(NodeKind.method)
        graph = _graph([node])
        result = project_graph_to_template(graph, t)
        assert result["Methods"] == [node.id]
        assert all(isinstance(v, list) for v in result.values())
        assert all(isinstance(nid, str) for v in result.values() for nid in v)
