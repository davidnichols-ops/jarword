"""Cognitive agents — GraphPatch proposers that analyze a CogGraph.

Agents are consumers/producers of the same IR. They never mutate a graph
directly: every agent emits GraphPatch proposals (as dicts) for the user
(or runtime) to review and apply. This keeps TD-11 (GraphPatch is the only
mutation path) intact even when "autonomous" agents are involved.

Four cognitive agents ship out of the box:

- ``CriticAgent``       — reviews claims for contradictions, missing evidence,
                          low confidence, and missing provenance.
- ``ResearchAgent``     — identifies unsupported claims and proposes
                          placeholder evidence nodes + search queries.
- ``ArchitectureAgent`` — analyzes dependency structure (bottlenecks,
                          orphans, cycles) and documents findings.
- ``TeacherAgent``      — generates explanations, summaries, and learning
                          materials from the graph.

Each agent returns an :class:`AgentReport` from :meth:`Agent.analyze` and a
list of GraphPatch-shaped dicts from :meth:`Agent.propose_patches`. The
dicts mirror the fields of :class:`~jarword_core.graph.models.GraphPatch` so
they can be constructed into real patches by the caller.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Provenance,
)
from jarword_core.graph.view import GraphView

# ─── LLM provider protocol ────────────────────────────────────────────────


class LLMProvider(Protocol):
    """Minimal interface for an LLM-backed agent provider.

    Agents are deterministic by default. When an LLM is available, an agent
    may use it to enrich findings or generate natural-language summaries.
    The protocol is intentionally tiny so any chat-style provider can adapt.
    """

    name: str
    model: str

    def complete(self, prompt: str) -> str:  # pragma: no cover - protocol
        ...


# ─── Report ───────────────────────────────────────────────────────────────


@dataclass
class AgentReport:
    """The result of an agent analyzing a graph.

    ``findings`` is a list of dicts, each with the keys:
    ``severity`` (one of ``"info" | "warning" | "critical"``),
    ``description`` (human-readable), and ``node_ids`` (list of node ids the
    finding concerns).

    ``proposed_patches`` is a list of GraphPatch-shaped dicts, each with the
    keys: ``intent``, ``reason``, ``verification``, ``add_nodes``,
    ``add_edges``. These are proposals — they are NOT applied.
    """

    agent_name: str
    findings: list[dict[str, Any]] = field(default_factory=list)
    proposed_patches: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""


# ─── Helpers ──────────────────────────────────────────────────────────────


_SEVERITY_INFO = "info"
_SEVERITY_WARNING = "warning"
_SEVERITY_CRITICAL = "critical"

# Confidence threshold below which a node is considered "low confidence".
_LOW_CONFIDENCE_THRESHOLD = 0.5
# In-degree at which a node is considered a bottleneck.
_BOTTLENECK_INDEGREE = 3


def _placeholder_provenance() -> Provenance:
    """A minimal provenance stub for agent-proposed nodes.

    Real agents would attach the source span that motivated the proposal.
    For deterministic proposals we record an agent-attributed placeholder
    so the node still carries non-empty provenance (TD-11 requirement).
    """

    return Provenance(
        document_id="agent",
        chunk_id="agent",
        char_start=0,
        char_end=0,
        snippet="[agent-proposed placeholder]",
    )


def _patch_dict(
    *,
    intent: str,
    reason: str,
    verification: str,
    add_nodes: list[Node] | None = None,
    add_edges: list[Edge] | None = None,
) -> dict[str, Any]:
    """Build a GraphPatch-shaped proposal dict."""
    return {
        "intent": intent,
        "reason": reason,
        "verification": verification,
        "add_nodes": add_nodes or [],
        "add_edges": add_edges or [],
    }


def _has_evidence_edge(graph: CogGraph, node_id: str) -> bool:
    """True if `node_id` has any incoming `supports` edge from an evidence node."""
    for edge in graph.edges:
        if edge.dst != node_id:
            continue
        if edge.kind != EdgeKind.supports:
            continue
        src = graph.node_by_id(edge.src)
        if src is not None and src.kind == NodeKind.evidence:
            return True
    return False


# ─── Base agent ───────────────────────────────────────────────────────────


class Agent:
    """Base class for all cognitive agents.

    Subclasses implement :meth:`analyze` (produce findings) and
    :meth:`propose_patches` (turn findings into GraphPatch proposals). The
    base :meth:`run` convenience composes the two into an
    :class:`AgentReport`.
    """

    name: str = "agent"
    description: str = ""

    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider

    # ── API ──────────────────────────────────────────────────────────

    def analyze(self, graph: CogGraph) -> AgentReport:
        raise NotImplementedError

    def propose_patches(self, graph: CogGraph) -> list[dict[str, Any]]:
        raise NotImplementedError

    # ── Convenience ──────────────────────────────────────────────────

    def run(self, graph: CogGraph) -> AgentReport:
        """Analyze then propose patches, merging both into one report."""
        report = self.analyze(graph)
        report.proposed_patches = self.propose_patches(graph)
        return report

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name!r}>"


# ─── CriticAgent ──────────────────────────────────────────────────────────


class CriticAgent(Agent):
    """Reviews a graph for epistemic problems.

    Looks for:
    - contradictions (via :meth:`GraphView.detect_contradictions`)
    - claim nodes with no supporting evidence edges
    - low-confidence nodes
    - nodes missing provenance

    Proposes patches to flag contradictions, add evidence placeholders, and
    mark low-confidence claims.
    """

    name = "critic"
    description = (
        "Reviews the graph for contradictions, unsupported claims, "
        "low-confidence nodes, and missing provenance."
    )

    def analyze(self, graph: CogGraph) -> AgentReport:
        view = GraphView(graph)
        findings: list[dict[str, Any]] = []

        # Contradictions
        for node_a, node_b, score in view.detect_contradictions():
            findings.append(
                {
                    "severity": _SEVERITY_CRITICAL,
                    "description": (
                        f"Contradiction detected between '{node_a.label}' "
                        f"and '{node_b.label}' (conflict score {score:.2f})."
                    ),
                    "node_ids": [node_a.id, node_b.id],
                }
            )

        # Claims without evidence
        for node in graph.nodes_by_kind(NodeKind.claim):
            if not _has_evidence_edge(graph, node.id):
                findings.append(
                    {
                        "severity": _SEVERITY_WARNING,
                        "description": (
                            f"Claim '{node.label}' has no supporting evidence."
                        ),
                        "node_ids": [node.id],
                    }
                )

        # Low-confidence nodes
        for node in graph.nodes:
            if node.confidence < _LOW_CONFIDENCE_THRESHOLD:
                findings.append(
                    {
                        "severity": _SEVERITY_WARNING,
                        "description": (
                            f"Node '{node.label}' has low confidence "
                            f"({node.confidence:.2f})."
                        ),
                        "node_ids": [node.id],
                    }
                )

        # Missing provenance
        for node in graph.nodes:
            if not node.provenance:
                findings.append(
                    {
                        "severity": _SEVERITY_WARNING,
                        "description": (
                            f"Node '{node.label}' has no provenance."
                        ),
                        "node_ids": [node.id],
                    }
                )

        summary = (
            f"CriticAgent found {len(findings)} issue(s): "
            f"{sum(1 for f in findings if f['severity'] == _SEVERITY_CRITICAL)} "
            f"critical, {sum(1 for f in findings if f['severity'] == _SEVERITY_WARNING)} "
            f"warning."
        )
        return AgentReport(agent_name=self.name, findings=findings, summary=summary)

    def propose_patches(self, graph: CogGraph) -> list[dict[str, Any]]:
        view = GraphView(graph)
        patches: list[dict[str, Any]] = []

        # Patch: flag contradictions with an explicit contradicts edge.
        for node_a, node_b, _score in view.detect_contradictions():
            edge = Edge(
                src=node_a.id,
                dst=node_b.id,
                kind=EdgeKind.contradicts,
                confidence=0.8,
                provenance=[_placeholder_provenance()],
            )
            patches.append(
                _patch_dict(
                    intent="Flag detected contradiction between two claims.",
                    reason=(
                        f"'{node_a.label}' and '{node_b.label}' appear to "
                        "contradict each other."
                    ),
                    verification=(
                        "Contradiction surfaced by GraphView.detect_contradictions "
                        "heuristic; pending human confirmation."
                    ),
                    add_edges=[edge],
                )
            )

        # Patch: add placeholder evidence nodes for unsupported claims.
        for node in graph.nodes_by_kind(NodeKind.claim):
            if _has_evidence_edge(graph, node.id):
                continue
            evidence = Node(
                label=f"Evidence for {node.label}",
                kind=NodeKind.evidence,
                content="Placeholder evidence — to be filled by citation retrieval.",
                confidence=0.0,
                provenance=[_placeholder_provenance()],
            )
            support = Edge(
                src=evidence.id,
                dst=node.id,
                kind=EdgeKind.supports,
                confidence=0.0,
                provenance=[_placeholder_provenance()],
            )
            patches.append(
                _patch_dict(
                    intent="Add placeholder evidence for an unsupported claim.",
                    reason=f"Claim '{node.label}' currently has no supporting evidence.",
                    verification=(
                        "Placeholder node carries agent provenance; citation "
                        "retrieval must replace it with real sources."
                    ),
                    add_nodes=[evidence],
                    add_edges=[support],
                )
            )

        return patches


# ─── ResearchAgent ────────────────────────────────────────────────────────


class ResearchAgent(Agent):
    """Identifies claims that need citations and proposes evidence placeholders.

    For each claim node with no incoming ``supports`` edge from an evidence
    node, the ResearchAgent:
    - records a finding
    - generates a search query derived from the claim text/label
    - proposes a patch adding a placeholder evidence node + supports edge
    """

    name = "research"
    description = (
        "Identifies claims that need citations and proposes placeholder "
        "evidence nodes plus search queries."
    )

    @staticmethod
    def _search_query_for(node: Node) -> str:
        """Derive a simple search query from a claim node."""
        text = (node.content or node.label).strip()
        # Keep queries short: first sentence or 120 chars.
        if "." in text:
            text = text.split(".")[0]
        return text[:120]

    def analyze(self, graph: CogGraph) -> AgentReport:
        findings: list[dict[str, Any]] = []
        queries: list[str] = []

        for node in graph.nodes_by_kind(NodeKind.claim):
            if _has_evidence_edge(graph, node.id):
                continue
            query = self._search_query_for(node)
            queries.append(query)
            findings.append(
                {
                    "severity": _SEVERITY_WARNING,
                    "description": (
                        f"Claim '{node.label}' needs a citation. "
                        f"Suggested search query: \"{query}\"."
                    ),
                    "node_ids": [node.id],
                }
            )

        summary = (
            f"ResearchAgent identified {len(findings)} unsupported claim(s) "
            f"and generated {len(queries)} search query/queries."
        )
        return AgentReport(agent_name=self.name, findings=findings, summary=summary)

    def propose_patches(self, graph: CogGraph) -> list[dict[str, Any]]:
        patches: list[dict[str, Any]] = []

        for node in graph.nodes_by_kind(NodeKind.claim):
            if _has_evidence_edge(graph, node.id):
                continue
            query = self._search_query_for(node)
            evidence = Node(
                label=f"Citation needed: {node.label}",
                kind=NodeKind.evidence,
                content=f"Placeholder evidence. Search query: \"{query}\".",
                confidence=0.0,
                provenance=[_placeholder_provenance()],
                attributes={"search_query": query, "needs_citation": True},
            )
            support = Edge(
                src=evidence.id,
                dst=node.id,
                kind=EdgeKind.supports,
                confidence=0.0,
                provenance=[_placeholder_provenance()],
            )
            patches.append(
                _patch_dict(
                    intent="Add placeholder evidence node for an unsupported claim.",
                    reason=(
                        f"Claim '{node.label}' has no evidence edges; a citation "
                        "is required."
                    ),
                    verification=(
                        f"Search query generated: \"{query}\". Placeholder must "
                        "be replaced with retrieved citations."
                    ),
                    add_nodes=[evidence],
                    add_edges=[support],
                )
            )

        return patches


# ─── ArchitectureAgent ────────────────────────────────────────────────────


class ArchitectureAgent(Agent):
    """Analyzes the dependency structure of a graph.

    Identifies:
    - bottleneck nodes (in-degree >= ``bottleneck_threshold``)
    - orphan nodes (no edges at all)
    - circular dependencies (cycles)

    Proposes patches that add analysis nodes documenting the bottlenecks.
    """

    name = "architecture"
    description = (
        "Analyzes dependency structure: bottlenecks, orphans, and cycles."
    )

    def __init__(
        self,
        provider: LLMProvider | None = None,
        bottleneck_threshold: int = _BOTTLENECK_INDEGREE,
    ) -> None:
        super().__init__(provider=provider)
        self.bottleneck_threshold = bottleneck_threshold

    def analyze(self, graph: CogGraph) -> AgentReport:
        view = GraphView(graph)
        findings: list[dict[str, Any]] = []

        # Bottlenecks: high in-degree.
        for node in graph.nodes:
            in_degree = view.nx.in_degree(node.id)
            if in_degree >= self.bottleneck_threshold:
                findings.append(
                    {
                        "severity": _SEVERITY_WARNING,
                        "description": (
                            f"Node '{node.label}' is a bottleneck with "
                            f"in-degree {in_degree}."
                        ),
                        "node_ids": [node.id],
                    }
                )

        # Orphans: no edges.
        for node in graph.nodes:
            degree = view.nx.degree(node.id)
            if degree == 0:
                findings.append(
                    {
                        "severity": _SEVERITY_INFO,
                        "description": (
                            f"Node '{node.label}' is an orphan (no edges)."
                        ),
                        "node_ids": [node.id],
                    }
                )

        # Cycles.
        for cycle in view.cycles():
            findings.append(
                {
                    "severity": _SEVERITY_CRITICAL,
                    "description": (
                        f"Circular dependency detected: {' -> '.join(cycle)}."
                    ),
                    "node_ids": list(cycle),
                }
            )

        summary = (
            f"ArchitectureAgent found {len(findings)} structural issue(s) "
            f"across {graph.node_count()} node(s) and {graph.edge_count()} edge(s)."
        )
        return AgentReport(agent_name=self.name, findings=findings, summary=summary)

    def propose_patches(self, graph: CogGraph) -> list[dict[str, Any]]:
        view = GraphView(graph)
        patches: list[dict[str, Any]] = []

        bottlenecks = [
            node
            for node in graph.nodes
            if view.nx.in_degree(node.id) >= self.bottleneck_threshold
        ]
        if not bottlenecks:
            return patches

        labels = ", ".join(n.label for n in bottlenecks)
        analysis = Node(
            label="Bottleneck analysis",
            kind=NodeKind.decision,
            content=(
                f"Identified {len(bottlenecks)} bottleneck node(s): {labels}. "
                "These nodes have high in-degree and may warrant refactoring."
            ),
            confidence=0.9,
            provenance=[_placeholder_provenance()],
            attributes={
                "analysis_type": "bottleneck",
                "bottleneck_ids": [n.id for n in bottlenecks],
            },
        )
        # Link the analysis node to each bottleneck with a relates_to edge.
        links = [
            Edge(
                src=analysis.id,
                dst=bn.id,
                kind=EdgeKind.relates_to,
                confidence=0.9,
                provenance=[_placeholder_provenance()],
            )
            for bn in bottlenecks
        ]
        patches.append(
            _patch_dict(
                intent="Document identified bottleneck nodes.",
                reason=(
                    f"{len(bottlenecks)} node(s) have in-degree >= "
                    f"{self.bottleneck_threshold}, indicating potential bottlenecks."
                ),
                verification=(
                    "In-degree computed via NetworkX projection of the CogGraph."
                ),
                add_nodes=[analysis],
                add_edges=links,
            )
        )

        return patches


# ─── TeacherAgent ─────────────────────────────────────────────────────────


class TeacherAgent(Agent):
    """Generates explanations and learning materials from the graph.

    Produces:
    - a concept summary (one line per concept node)
    - dependency chains (topological order when the graph is a DAG)
    - a key-terms glossary (entity/concept labels)

    Proposes patches that add explanation nodes capturing these materials.
    """

    name = "teacher"
    description = (
        "Generates explanations, summaries, and learning materials from the graph."
    )

    def analyze(self, graph: CogGraph) -> AgentReport:
        view = GraphView(graph)
        findings: list[dict[str, Any]] = []

        concepts = graph.nodes_by_kind(NodeKind.concept)
        if concepts:
            findings.append(
                {
                    "severity": _SEVERITY_INFO,
                    "description": (
                        f"Found {len(concepts)} concept(s): "
                        + ", ".join(c.label for c in concepts)
                        + "."
                    ),
                    "node_ids": [c.id for c in concepts],
                }
            )

        # Dependency chain (topological order) when the graph is a DAG.
        if view.is_dag() and graph.nodes:
            order = view.topological_sort()
            labels = []
            for nid in order:
                n = graph.node_by_id(nid)
                if n is not None:
                    labels.append(n.label)
            if labels:
                findings.append(
                    {
                        "severity": _SEVERITY_INFO,
                        "description": (
                            "Dependency chain (topological order): "
                            + " -> ".join(labels)
                            + "."
                        ),
                        "node_ids": list(order),
                    }
                )
        elif graph.edges:
            findings.append(
                {
                    "severity": _SEVERITY_INFO,
                    "description": "Graph contains cycles; no topological order.",
                    "node_ids": [],
                }
            )

        # Key terms glossary.
        key_terms = [
            n for n in graph.nodes if n.kind in (NodeKind.entity, NodeKind.concept)
        ]
        if key_terms:
            findings.append(
                {
                    "severity": _SEVERITY_INFO,
                    "description": (
                        f"Key terms ({len(key_terms)}): "
                        + ", ".join(t.label for t in key_terms)
                        + "."
                    ),
                    "node_ids": [t.id for t in key_terms],
                }
            )

        summary = (
            f"TeacherAgent generated {len(findings)} learning material finding(s) "
            f"from {graph.node_count()} node(s)."
        )
        return AgentReport(agent_name=self.name, findings=findings, summary=summary)

    def propose_patches(self, graph: CogGraph) -> list[dict[str, Any]]:
        patches: list[dict[str, Any]] = []

        # Concept summary explanation node.
        concepts = graph.nodes_by_kind(NodeKind.concept)
        if concepts:
            lines = [f"- {c.label}: {c.content}" for c in concepts if c.content]
            if not lines:
                lines = [f"- {c.label}" for c in concepts]
            summary_node = Node(
                label="Concept summary",
                kind=NodeKind.topic,
                content="Concept summary:\n" + "\n".join(lines),
                confidence=0.9,
                provenance=[_placeholder_provenance()],
                attributes={"material_type": "concept_summary"},
            )
            patches.append(
                _patch_dict(
                    intent="Add a concept summary explanation node.",
                    reason="Learning materials help users grasp the graph's core ideas.",
                    verification=(
                        "Summary derived directly from concept nodes present in the graph."
                    ),
                    add_nodes=[summary_node],
                )
            )

        # Dependency chain explanation node (DAG only).
        view = GraphView(graph)
        if view.is_dag() and graph.edges:
            order = view.topological_sort()
            chain: list[str] = []
            for nid in order:
                n = graph.node_by_id(nid)
                if n is not None:
                    chain.append(n.label)
            if chain:
                chain_node = Node(
                    label="Dependency chain",
                    kind=NodeKind.topic,
                    content="Dependency chain: " + " -> ".join(chain),
                    confidence=0.9,
                    provenance=[_placeholder_provenance()],
                    attributes={"material_type": "dependency_chain"},
                )
                patches.append(
                    _patch_dict(
                        intent="Add a dependency chain explanation node.",
                        reason=(
                            "Showing the topological order aids understanding of "
                            "how components depend on each other."
                        ),
                        verification=(
                            "Order computed via NetworkX topological_sort on a DAG."
                        ),
                        add_nodes=[chain_node],
                    )
                )

        # Key terms glossary node.
        key_terms = [
            n for n in graph.nodes if n.kind in (NodeKind.entity, NodeKind.concept)
        ]
        if key_terms:
            glossary = "\n".join(f"- {t.label}" for t in key_terms)
            glossary_node = Node(
                label="Key terms glossary",
                kind=NodeKind.topic,
                content="Key terms:\n" + glossary,
                confidence=0.9,
                provenance=[_placeholder_provenance()],
                attributes={"material_type": "glossary"},
            )
            patches.append(
                _patch_dict(
                    intent="Add a key terms glossary explanation node.",
                    reason="A glossary helps learners look up unfamiliar terms.",
                    verification=(
                        "Terms collected from entity and concept nodes in the graph."
                    ),
                    add_nodes=[glossary_node],
                )
            )

        return patches


# ─── Registry ─────────────────────────────────────────────────────────────


class AgentRegistry:
    """Registry of available cognitive agents.

    Use :meth:`default_registry` to get a registry pre-populated with the
    four built-in agents.
    """

    def __init__(self) -> None:
        self._agents: dict[str, Agent] = {}

    def register(self, agent: Agent) -> None:
        """Register an agent by its ``name``."""
        self._agents[agent.name] = agent

    def get(self, name: str) -> Agent | None:
        """Look up an agent by name, or return ``None``."""
        return self._agents.get(name)

    def list_agents(self) -> list[str]:
        """Return the names of all registered agents."""
        return list(self._agents.keys())

    def run_all(self, graph: CogGraph) -> list[AgentReport]:
        """Run every registered agent against `graph` and return their reports."""
        return [agent.analyze(graph) for agent in self._agents.values()]


def default_registry() -> AgentRegistry:
    """Return a registry pre-populated with the four built-in agents."""
    registry = AgentRegistry()
    registry.register(CriticAgent())
    registry.register(ResearchAgent())
    registry.register(ArchitectureAgent())
    registry.register(TeacherAgent())
    return registry


__all__ = [
    "Agent",
    "AgentReport",
    "AgentRegistry",
    "ArchitectureAgent",
    "CriticAgent",
    "ResearchAgent",
    "TeacherAgent",
    "LLMProvider",
    "default_registry",
]
