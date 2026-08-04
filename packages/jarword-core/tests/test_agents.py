"""Tests for the cognitive agent system."""

from __future__ import annotations

import pytest
from jarword_core.agents import (
    Agent,
    AgentRegistry,
    ArchitectureAgent,
    CriticAgent,
    ResearchAgent,
    TeacherAgent,
    default_registry,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Provenance,
)

# ─── Fixtures ─────────────────────────────────────────────────────────────


def _prov(snippet: str = "text", start: int = 0, end: int = 4) -> Provenance:
    return Provenance(
        document_id="d1",
        chunk_id="c1",
        char_start=start,
        char_end=end,
        snippet=snippet,
    )


def _node(label: str, kind: NodeKind = NodeKind.concept, **kwargs) -> Node:
    defaults: dict = {"label": label, "kind": kind, "provenance": [_prov(label)]}
    defaults.update(kwargs)
    return Node(**defaults)


def _edge(src: str, dst: str, kind: EdgeKind = EdgeKind.depends_on) -> Edge:
    return Edge(src=src, dst=dst, kind=kind, provenance=[_prov()])


def _empty_graph() -> CogGraph:
    return CogGraph(project_id="p1")


def _single_node_graph() -> CogGraph:
    n = _node("Solo", NodeKind.concept)
    return CogGraph(project_id="p1", nodes=[n])


def _claim_with_evidence_graph() -> CogGraph:
    """A claim supported by an evidence node — healthy graph."""
    claim = _node("The sky is blue", NodeKind.claim)
    evidence = _node("Observation 2024", NodeKind.evidence)
    support = Edge(
        src=evidence.id,
        dst=claim.id,
        kind=EdgeKind.supports,
        provenance=[_prov()],
    )
    return CogGraph(project_id="p1", nodes=[claim, evidence], edges=[support])


def _unsupported_claims_graph() -> CogGraph:
    """Two claim nodes with no evidence edges."""
    c1 = _node("Dogs can fly", NodeKind.claim)
    c2 = _node("Cats can swim", NodeKind.claim)
    return CogGraph(project_id="p1", nodes=[c1, c2])


def _contradiction_graph() -> CogGraph:
    """Two claims with the same label but very different confidence."""
    a = _node("X is true", NodeKind.claim, confidence=0.9)
    b = _node("X is true", NodeKind.claim, confidence=0.1)
    return CogGraph(project_id="p1", nodes=[a, b])


def _explicit_contradiction_graph() -> CogGraph:
    """Two claims linked by an explicit contradicts edge."""
    a = _node("A", NodeKind.claim, confidence=0.9)
    b = _node("B", NodeKind.claim, confidence=0.9)
    contra = Edge(
        src=a.id,
        dst=b.id,
        kind=EdgeKind.contradicts,
        provenance=[_prov()],
    )
    return CogGraph(project_id="p1", nodes=[a, b], edges=[contra])


def _bottleneck_graph() -> CogGraph:
    """A central node with in-degree 3 (a bottleneck)."""
    hub = _node("Hub", NodeKind.component)
    a = _node("A", NodeKind.component)
    b = _node("B", NodeKind.component)
    c = _node("C", NodeKind.component)
    edges = [
        _edge(a.id, hub.id, EdgeKind.depends_on),
        _edge(b.id, hub.id, EdgeKind.depends_on),
        _edge(c.id, hub.id, EdgeKind.depends_on),
    ]
    return CogGraph(
        project_id="p1",
        nodes=[hub, a, b, c],
        edges=edges,
    )


def _orphan_graph() -> CogGraph:
    """A graph with an orphan node (no edges) plus a connected pair."""
    orphan = _node("Orphan", NodeKind.concept)
    a = _node("A", NodeKind.concept)
    b = _node("B", NodeKind.concept)
    e = _edge(a.id, b.id, EdgeKind.relates_to)
    return CogGraph(project_id="p1", nodes=[orphan, a, b], edges=[e])


def _cycle_graph() -> CogGraph:
    """A graph with a circular dependency A -> B -> A."""
    a = _node("A", NodeKind.component)
    b = _node("B", NodeKind.component)
    e1 = _edge(a.id, b.id, EdgeKind.depends_on)
    e2 = _edge(b.id, a.id, EdgeKind.depends_on)
    return CogGraph(project_id="p1", nodes=[a, b], edges=[e1, e2])


def _dag_graph() -> CogGraph:
    """A small DAG: A -> B -> C, A -> C."""
    a = _node("A", NodeKind.concept)
    b = _node("B", NodeKind.concept)
    c = _node("C", NodeKind.concept)
    e1 = _edge(a.id, b.id, EdgeKind.depends_on)
    e2 = _edge(b.id, c.id, EdgeKind.depends_on)
    e3 = _edge(a.id, c.id, EdgeKind.depends_on)
    return CogGraph(project_id="p1", nodes=[a, b, c], edges=[e1, e2, e3])


def _patch_keys(patch: dict) -> set[str]:
    return set(patch.keys())


# ─── Base Agent ───────────────────────────────────────────────────────────


class TestBaseAgent:
    def test_agent_has_name_and_description(self) -> None:
        agent = CriticAgent()
        assert agent.name == "critic"
        assert isinstance(agent.description, str) and agent.description

    def test_provider_is_optional(self) -> None:
        agent = CriticAgent()
        assert agent.provider is None

    def test_base_analyze_not_implemented(self) -> None:
        with pytest.raises(NotImplementedError):
            Agent().analyze(_empty_graph())

    def test_base_propose_patches_not_implemented(self) -> None:
        with pytest.raises(NotImplementedError):
            Agent().propose_patches(_empty_graph())


# ─── CriticAgent ──────────────────────────────────────────────────────────


class TestCriticAgent:
    def test_analyze_returns_report(self) -> None:
        report = CriticAgent().analyze(_unsupported_claims_graph())
        assert report.agent_name == "critic"
        assert isinstance(report.findings, list)
        assert isinstance(report.summary, str) and report.summary

    def test_finds_claims_without_evidence(self) -> None:
        report = CriticAgent().analyze(_unsupported_claims_graph())
        unsupported = [
            f for f in report.findings if "no supporting evidence" in f["description"]
        ]
        assert len(unsupported) == 2

    def test_does_not_flag_supported_claims(self) -> None:
        report = CriticAgent().analyze(_claim_with_evidence_graph())
        unsupported = [
            f for f in report.findings if "no supporting evidence" in f["description"]
        ]
        assert unsupported == []

    def test_detects_contradictions(self) -> None:
        report = CriticAgent().analyze(_contradiction_graph())
        contradictions = [
            f for f in report.findings if "Contradiction" in f["description"]
        ]
        assert len(contradictions) >= 1

    def test_detects_explicit_contradiction_edge(self) -> None:
        report = CriticAgent().analyze(_explicit_contradiction_graph())
        contradictions = [
            f for f in report.findings if "Contradiction" in f["description"]
        ]
        assert len(contradictions) >= 1

    def test_finds_low_confidence_nodes(self) -> None:
        g = CogGraph(
            project_id="p1",
            nodes=[_node("shaky", NodeKind.claim, confidence=0.2)],
        )
        report = CriticAgent().analyze(g)
        low = [f for f in report.findings if "low confidence" in f["description"]]
        assert len(low) == 1

    def test_finds_missing_provenance(self) -> None:
        n = Node(label="NoProv", kind=NodeKind.claim, provenance=[])
        g = CogGraph(project_id="p1", nodes=[n])
        report = CriticAgent().analyze(g)
        missing = [f for f in report.findings if "no provenance" in f["description"]]
        assert len(missing) == 1

    def test_proposes_patches_for_unsupported_claims(self) -> None:
        patches = CriticAgent().propose_patches(_unsupported_claims_graph())
        assert len(patches) == 2
        for patch in patches:
            assert {"intent", "reason", "verification", "add_nodes", "add_edges"} <= _patch_keys(patch)

    def test_proposes_contradiction_patch(self) -> None:
        patches = CriticAgent().propose_patches(_explicit_contradiction_graph())
        contra_patches = [
            p for p in patches if any(
                e.kind == EdgeKind.contradicts for e in p["add_edges"]
            )
        ]
        assert len(contra_patches) >= 1


# ─── ResearchAgent ────────────────────────────────────────────────────────


class TestResearchAgent:
    def test_identifies_unsupported_claims(self) -> None:
        report = ResearchAgent().analyze(_unsupported_claims_graph())
        assert all("needs a citation" in f["description"] for f in report.findings)
        assert len(report.findings) == 2

    def test_ignores_supported_claims(self) -> None:
        report = ResearchAgent().analyze(_claim_with_evidence_graph())
        assert report.findings == []

    def test_generates_search_queries(self) -> None:
        report = ResearchAgent().analyze(_unsupported_claims_graph())
        for finding in report.findings:
            assert "search query" in finding["description"].lower()

    def test_proposes_evidence_placeholders(self) -> None:
        patches = ResearchAgent().propose_patches(_unsupported_claims_graph())
        assert len(patches) == 2
        for patch in patches:
            assert patch["add_nodes"]
            assert patch["add_nodes"][0].kind == NodeKind.evidence
            assert patch["add_edges"]
            assert patch["add_edges"][0].kind == EdgeKind.supports
            assert "search_query" in patch["add_nodes"][0].attributes


# ─── ArchitectureAgent ────────────────────────────────────────────────────


class TestArchitectureAgent:
    def test_finds_bottlenecks(self) -> None:
        report = ArchitectureAgent().analyze(_bottleneck_graph())
        bottlenecks = [f for f in report.findings if "bottleneck" in f["description"]]
        assert len(bottlenecks) == 1
        assert "in-degree 3" in bottlenecks[0]["description"]

    def test_finds_orphan_nodes(self) -> None:
        graph = _orphan_graph()
        report = ArchitectureAgent().analyze(graph)
        orphans = [f for f in report.findings if "orphan" in f["description"]]
        assert len(orphans) == 1
        orphan_id = next(n.id for n in graph.nodes if n.label == "Orphan")
        assert orphans[0]["node_ids"] == [orphan_id]

    def test_finds_cycles(self) -> None:
        report = ArchitectureAgent().analyze(_cycle_graph())
        cycles = [f for f in report.findings if "Circular dependency" in f["description"]]
        assert len(cycles) >= 1

    def test_proposes_bottleneck_analysis_node(self) -> None:
        patches = ArchitectureAgent().propose_patches(_bottleneck_graph())
        assert len(patches) == 1
        patch = patches[0]
        assert patch["add_nodes"]
        analysis = patch["add_nodes"][0]
        assert analysis.attributes["analysis_type"] == "bottleneck"
        # One link from the analysis node to the single bottleneck (hub).
        assert len(patch["add_edges"]) == 1

    def test_no_patch_when_no_bottlenecks(self) -> None:
        patches = ArchitectureAgent().propose_patches(_dag_graph())
        assert patches == []

    def test_custom_bottleneck_threshold(self) -> None:
        # With threshold 2, the hub (in-degree 3) is still a bottleneck.
        agent = ArchitectureAgent(bottleneck_threshold=2)
        report = agent.analyze(_bottleneck_graph())
        bottlenecks = [f for f in report.findings if "bottleneck" in f["description"]]
        assert len(bottlenecks) == 1


# ─── TeacherAgent ─────────────────────────────────────────────────────────


class TestTeacherAgent:
    def test_generates_summary_from_concepts(self) -> None:
        report = TeacherAgent().analyze(_dag_graph())
        concept_findings = [f for f in report.findings if "concept(s)" in f["description"]]
        assert len(concept_findings) == 1
        assert "A" in concept_findings[0]["description"]

    def test_generates_dependency_chain_for_dag(self) -> None:
        report = TeacherAgent().analyze(_dag_graph())
        chain = [f for f in report.findings if "Dependency chain" in f["description"]]
        assert len(chain) == 1
        assert "A" in chain[0]["description"]

    def test_notes_cycles_when_not_dag(self) -> None:
        report = TeacherAgent().analyze(_cycle_graph())
        cycle_note = [f for f in report.findings if "cycles" in f["description"]]
        assert len(cycle_note) == 1

    def test_generates_key_terms(self) -> None:
        report = TeacherAgent().analyze(_dag_graph())
        terms = [f for f in report.findings if "Key terms" in f["description"]]
        assert len(terms) == 1

    def test_proposes_explanation_nodes(self) -> None:
        patches = TeacherAgent().propose_patches(_dag_graph())
        assert len(patches) >= 1
        for patch in patches:
            assert patch["add_nodes"]
            assert patch["add_nodes"][0].kind == NodeKind.topic
            assert "material_type" in patch["add_nodes"][0].attributes


# ─── AgentRegistry ────────────────────────────────────────────────────────


class TestAgentRegistry:
    def test_register_and_get(self) -> None:
        reg = AgentRegistry()
        agent = CriticAgent()
        reg.register(agent)
        assert reg.get("critic") is agent
        assert reg.get("missing") is None

    def test_list_agents(self) -> None:
        reg = AgentRegistry()
        reg.register(CriticAgent())
        reg.register(ResearchAgent())
        names = reg.list_agents()
        assert set(names) == {"critic", "research"}

    def test_run_all_returns_reports(self) -> None:
        reg = AgentRegistry()
        reg.register(CriticAgent())
        reg.register(ResearchAgent())
        reports = reg.run_all(_unsupported_claims_graph())
        assert len(reports) == 2
        assert all(r.agent_name in {"critic", "research"} for r in reports)

    def test_default_registry_has_four_agents(self) -> None:
        reg = default_registry()
        names = set(reg.list_agents())
        assert names == {"critic", "research", "architecture", "teacher"}

    def test_default_registry_run_all(self) -> None:
        reg = default_registry()
        reports = reg.run_all(_unsupported_claims_graph())
        assert len(reports) == 4
        assert {r.agent_name for r in reports} == {
            "critic",
            "research",
            "architecture",
            "teacher",
        }


# ─── Patch structure ──────────────────────────────────────────────────────


class TestPatchStructure:
    def test_all_patches_have_required_fields(self) -> None:
        reg = default_registry()
        graph = _bottleneck_graph()
        for agent_name in reg.list_agents():
            agent = reg.get(agent_name)
            assert agent is not None
            for patch in agent.propose_patches(graph):
                assert {"intent", "reason", "verification", "add_nodes", "add_edges"} <= _patch_keys(patch)
                assert patch["intent"]
                assert patch["reason"]
                assert patch["verification"]

    def test_proposed_nodes_carry_provenance(self) -> None:
        # TD-11: every added node must carry provenance.
        reg = default_registry()
        graph = _bottleneck_graph()
        for agent_name in reg.list_agents():
            agent = reg.get(agent_name)
            assert agent is not None
            for patch in agent.propose_patches(graph):
                for node in patch["add_nodes"]:
                    assert node.provenance, (
                        f"Agent {agent_name} proposed node {node.label} without provenance"
                    )


# ─── Edge cases ───────────────────────────────────────────────────────────


class TestEdgeCases:
    def test_empty_graph(self) -> None:
        reg = default_registry()
        reports = reg.run_all(_empty_graph())
        assert len(reports) == 4
        for report in reports:
            assert report.findings == []
            assert isinstance(report.summary, str)

    def test_single_node_no_edges(self) -> None:
        reg = default_registry()
        reports = reg.run_all(_single_node_graph())
        assert len(reports) == 4
        # ArchitectureAgent should flag the single node as an orphan.
        arch = next(r for r in reports if r.agent_name == "architecture")
        assert any("orphan" in f["description"] for f in arch.findings)

    def test_no_edges_graph(self) -> None:
        g = CogGraph(
            project_id="p1",
            nodes=[_node("A"), _node("B")],
        )
        arch_report = ArchitectureAgent().analyze(g)
        orphans = [f for f in arch_report.findings if "orphan" in f["description"]]
        assert len(orphans) == 2

    def test_critic_empty_graph_no_crash(self) -> None:
        report = CriticAgent().analyze(_empty_graph())
        assert report.findings == []

    def test_research_empty_graph_no_crash(self) -> None:
        report = ResearchAgent().analyze(_empty_graph())
        assert report.findings == []

    def test_teacher_empty_graph_no_crash(self) -> None:
        report = TeacherAgent().analyze(_empty_graph())
        assert report.findings == []
