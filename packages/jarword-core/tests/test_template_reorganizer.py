"""Tests for LLM-assisted template reorganization (task #541)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
)
from jarword_core.graph.patch import apply_patch, validate_patch
from jarword_core.template_reorganizer import (
    TemplateReorganizer,
)

# ─── Fixtures ───────────────────────────────────────────────────────────


def _node(kind: NodeKind, label: str | None = None, content: str = "") -> Node:
    return Node(label=label or f"{kind.value}_1", kind=kind, content=content)


def _edge(src: str, dst: str, kind: EdgeKind = EdgeKind.relates_to) -> Edge:
    return Edge(src=src, dst=dst, kind=kind)


def _graph(nodes: list[Node], edges: list[Edge] | None = None) -> CogGraph:
    return CogGraph(
        project_id="test-project",
        document_ids=["doc_1"],
        nodes=nodes,
        edges=edges or [],
    )


@dataclass
class FakeLLMProvider:
    """A deterministic stand-in for an LLM provider."""
    name: str = "fake"
    model: str = "fake:test"
    available: bool = True
    response: str = ""

    def is_available(self) -> bool:
        return self.available

    def generate(self, prompt: str, **kwargs: Any) -> str:
        # Record the prompt so tests can inspect it.
        self.last_prompt = prompt
        return self.response


@pytest.fixture
def academic_graph() -> CogGraph:
    nodes = [
        _node(NodeKind.method, "Random Forest"),
        _node(NodeKind.evidence, "Trial A"),
        _node(NodeKind.metric, "F1=0.9"),
        _node(NodeKind.claim, "RF outperforms baseline"),
        _node(NodeKind.question, "Why?"),
    ]
    edges = [
        _edge(nodes[0].id, nodes[1].id, EdgeKind.produces),
        _edge(nodes[1].id, nodes[2].id, EdgeKind.supports),
    ]
    return _graph(nodes, edges)


@pytest.fixture
def technical_graph() -> CogGraph:
    nodes = [
        _node(NodeKind.system, "API Gateway"),
        _node(NodeKind.component, "Auth Service"),
        _node(NodeKind.component, "Rate Limiter"),
        _node(NodeKind.tool, "Redis"),
        _node(NodeKind.decision, "Use Redis for caching"),
    ]
    edges = [
        _edge(nodes[1].id, nodes[0].id, EdgeKind.part_of),
        _edge(nodes[1].id, nodes[3].id, EdgeKind.requires),
    ]
    return _graph(nodes, edges)


@pytest.fixture
def learning_graph() -> CogGraph:
    nodes = [
        _node(NodeKind.concept, "Gradient Descent"),
        _node(NodeKind.question, "What is a learning rate?"),
        _node(NodeKind.evidence, "Loss decreased"),
        _node(NodeKind.entity, "PyTorch"),
    ]
    return _graph(nodes)


@pytest.fixture
def blog_graph() -> CogGraph:
    nodes = [
        _node(NodeKind.claim, "Local-first is the future"),
        _node(NodeKind.topic, "Software"),
        _node(NodeKind.evidence, "User survey"),
        _node(NodeKind.decision, "Ship offline-first"),
    ]
    return _graph(nodes)


@pytest.fixture
def empty_graph() -> CogGraph:
    return _graph([])


# ─── analyze_graph_structure ────────────────────────────────────────────


class TestAnalyzeGraphStructure:
    def test_counts_nodes_and_edges(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        a = rz.analyze_graph_structure()
        assert a.node_count == 5
        assert a.edge_count == 2

    def test_node_kind_distribution(self, academic_graph):
        a = TemplateReorganizer(academic_graph).analyze_graph_structure()
        assert a.node_kind_distribution["method"] == 1
        assert a.node_kind_distribution["evidence"] == 1
        assert a.node_kind_distribution["metric"] == 1

    def test_edge_kind_distribution(self, academic_graph):
        a = TemplateReorganizer(academic_graph).analyze_graph_structure()
        assert a.edge_kind_distribution["produces"] == 1
        assert a.edge_kind_distribution["supports"] == 1

    def test_dominant_kinds_sorted_desc(self, technical_graph):
        a = TemplateReorganizer(technical_graph).analyze_graph_structure()
        # component appears twice, others once
        assert a.dominant_kinds[0] == "component"

    def test_density_for_empty_graph(self, empty_graph):
        a = TemplateReorganizer(empty_graph).analyze_graph_structure()
        assert a.density == 0.0
        assert a.node_count == 0

    def test_density_value(self, academic_graph):
        a = TemplateReorganizer(academic_graph).analyze_graph_structure()
        # 2 edges / (5*4/2 = 10) = 0.2
        assert a.density == pytest.approx(0.2, abs=0.01)

    def test_avg_confidence(self, academic_graph):
        a = TemplateReorganizer(academic_graph).analyze_graph_structure()
        assert a.avg_confidence == 1.0

    def test_topic_clusters(self, blog_graph):
        # Add an edge from the topic node so it has neighbors.
        topic = blog_graph.nodes[1]
        claim = blog_graph.nodes[0]
        blog_graph.edges.append(_edge(topic.id, claim.id, EdgeKind.relates_to))
        a = TemplateReorganizer(blog_graph).analyze_graph_structure()
        labels = [t for t, _ in a.topic_clusters]
        assert "Software" in labels

    def test_to_dict_roundtrips(self, academic_graph):
        a = TemplateReorganizer(academic_graph).analyze_graph_structure()
        d = a.to_dict()
        assert d["node_count"] == 5
        assert "node_kind_distribution" in d


# ─── propose_template (heuristic) ───────────────────────────────────────


class TestProposeTemplateHeuristic:
    def test_academic_graph_picks_academic(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        p = rz.propose_template()
        assert p.template_id == "academic"
        assert p.source == "heuristic"
        assert p.confidence > 0

    def test_technical_graph_picks_technical(self, technical_graph):
        rz = TemplateReorganizer(technical_graph)
        p = rz.propose_template()
        assert p.template_id == "technical"

    def test_learning_graph_picks_learning(self, learning_graph):
        rz = TemplateReorganizer(learning_graph)
        p = rz.propose_template()
        assert p.template_id == "learning"

    def test_blog_graph_picks_blog(self, blog_graph):
        rz = TemplateReorganizer(blog_graph)
        p = rz.propose_template()
        assert p.template_id == "blog"

    def test_empty_graph_picks_blank(self, empty_graph):
        rz = TemplateReorganizer(empty_graph)
        p = rz.propose_template()
        assert p.template_id == "blank"
        assert p.confidence == 1.0

    def test_unknown_kinds_fall_back_to_blank(self):
        nodes = [_node(NodeKind.other, "misc")]
        rz = TemplateReorganizer(_graph(nodes))
        p = rz.propose_template()
        assert p.template_id == "blank"

    def test_proposal_has_rationale(self, academic_graph):
        p = TemplateReorganizer(academic_graph).propose_template()
        assert isinstance(p.rationale, str) and p.rationale

    def test_proposal_to_dict(self, academic_graph):
        p = TemplateReorganizer(academic_graph).propose_template()
        d = p.to_dict()
        assert d["template_id"] == "academic"
        assert d["source"] == "heuristic"


# ─── propose_template (LLM) ─────────────────────────────────────────────


class TestProposeTemplateLLM:
    def test_llm_picks_template(self, technical_graph):
        resp = json.dumps({
            "template_id": "academic",
            "rationale": "LLM says academic fits",
            "sections": {"Methods": [technical_graph.nodes[0].id]},
        })
        provider = FakeLLMProvider(response=resp)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        assert p.template_id == "academic"
        assert p.source == "llm"
        assert "LLM says academic fits" in p.rationale

    def test_llm_unavailable_falls_back_to_heuristic(self, technical_graph):
        provider = FakeLLMProvider(available=False)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        assert p.source == "heuristic"
        assert p.template_id == "technical"

    def test_llm_invalid_json_falls_back(self, technical_graph):
        provider = FakeLLMProvider(response="not json at all")
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        assert p.source == "heuristic"

    def test_llm_unknown_template_id_falls_back(self, technical_graph):
        resp = json.dumps({"template_id": "nonexistent", "sections": {}})
        provider = FakeLLMProvider(response=resp)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        assert p.source == "heuristic"

    def test_llm_exception_falls_back(self, technical_graph):
        @dataclass
        class BoomProvider:
            name: str = "boom"
            model: str = "boom:1"
            def is_available(self) -> bool: return True
            def generate(self, prompt: str, **kwargs: Any) -> str:
                raise RuntimeError("boom")
        rz = TemplateReorganizer(technical_graph, llm_provider=BoomProvider())
        p = rz.propose_template()
        assert p.source == "heuristic"


# ─── propose_section_mapping ────────────────────────────────────────────


class TestProposeSectionMapping:
    def test_heuristic_mapping_uses_template_projection(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        p = rz.propose_template()
        mapping = rz.propose_section_mapping(p)
        # Methods section should contain the method node.
        all_ids = [nid for ids in mapping.values() for nid in ids]
        assert academic_graph.nodes[0].id in all_ids

    def test_mapping_default_proposes_template(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        mapping = rz.propose_section_mapping()  # no proposal arg
        assert isinstance(mapping, dict)
        assert any(academic_graph.nodes[0].id in v for v in mapping.values())

    def test_llm_mapping_is_used(self, technical_graph):
        node_id = technical_graph.nodes[0].id
        resp = json.dumps({
            "template_id": "technical",
            "rationale": "systems present",
            "sections": {"Overview": [node_id]},
        })
        provider = FakeLLMProvider(response=resp)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        mapping = rz.propose_section_mapping(p)
        assert node_id in mapping.get("Overview", [])

    def test_llm_mapping_drops_invalid_node_ids(self, technical_graph):
        resp = json.dumps({
            "template_id": "technical",
            "rationale": "x",
            "sections": {"Overview": ["does_not_exist"]},
        })
        provider = FakeLLMProvider(response=resp)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        mapping = rz.propose_section_mapping(p)
        assert "does_not_exist" not in mapping.get("Overview", [])

    def test_llm_mapping_unassigned_nodes_get_placed(self, technical_graph):
        # Only assign one node via LLM; the rest should still appear somewhere.
        assigned = technical_graph.nodes[0].id
        resp = json.dumps({
            "template_id": "technical",
            "rationale": "x",
            "sections": {"Overview": [assigned]},
        })
        provider = FakeLLMProvider(response=resp)
        rz = TemplateReorganizer(technical_graph, llm_provider=provider)
        p = rz.propose_template()
        mapping = rz.propose_section_mapping(p)
        placed = {nid for ids in mapping.values() for nid in ids}
        # Every graph node should end up placed somewhere.
        for n in technical_graph.nodes:
            assert n.id in placed


# ─── generate_reorganization_patch ──────────────────────────────────────


class TestGenerateReorganizationPatch:
    def test_patch_is_graphpatch(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        assert isinstance(patch, GraphPatch)
        assert patch.base_id == academic_graph.id

    def test_patch_adds_section_nodes(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        p = rz.propose_template()
        patch = rz.generate_reorganization_patch(p)
        # One section node per template section.
        assert len(patch.add_nodes) == len(p.template.ordered_sections())
        assert all(n.kind == NodeKind.topic for n in patch.add_nodes)

    def test_patch_adds_part_of_edges(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        assert len(patch.add_edges) > 0
        assert all(e.kind == EdgeKind.part_of for e in patch.add_edges)

    def test_patch_nodes_have_provenance(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        for n in patch.add_nodes:
            assert n.provenance, f"section node {n.label} missing provenance"

    def test_patch_edges_have_provenance(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        for e in patch.add_edges:
            assert e.provenance, f"edge {e.id} missing provenance"

    def test_patch_has_intent_reason_verification(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        assert patch.intent
        assert patch.reason
        assert patch.verification

    def test_patch_validates_against_base(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        result = validate_patch(patch, academic_graph)
        assert result.valid, f"patch rejected: {result.reasons}"

    def test_patch_applies_to_produce_new_graph(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        new_graph, record = apply_patch(academic_graph, patch)
        assert record.accepted
        assert new_graph.parent_id == academic_graph.id
        assert new_graph.node_count() > academic_graph.node_count()

    def test_patch_with_explicit_mapping(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        p = rz.propose_template()
        mapping = rz.propose_section_mapping(p)
        patch = rz.generate_reorganization_patch(p, mapping)
        assert len(patch.add_nodes) == len(p.template.ordered_sections())

    def test_patch_section_node_labels_match_template(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        p = rz.propose_template()
        patch = rz.generate_reorganization_patch(p)
        labels = {n.label for n in patch.add_nodes}
        section_titles = {s.title for s in p.template.ordered_sections()}
        assert labels == section_titles

    def test_patch_no_self_loops(self, academic_graph):
        rz = TemplateReorganizer(academic_graph)
        patch = rz.generate_reorganization_patch()
        for e in patch.add_edges:
            assert e.src != e.dst

    def test_empty_graph_patch_only_adds_section_nodes(self, empty_graph):
        rz = TemplateReorganizer(empty_graph)
        patch = rz.generate_reorganization_patch()
        # blank template has one section, no content nodes -> no edges.
        assert len(patch.add_nodes) == 1
        assert patch.add_edges == []
