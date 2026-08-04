"""LLM-assisted template reorganization (task #541).

A ``TemplateReorganizer`` inspects a :class:`CogGraph` and proposes a
:class:`Template` (section organization) that best fits the content. When an
LLM provider is supplied the proposal is informed by a natural-language
analysis of the graph; otherwise a deterministic heuristic based on node-kind
distribution is used.

The reorganizer can also emit a :class:`GraphPatch` that restructures the graph
to mirror the proposed template: one ``topic`` node is added per section and
every content node is connected to its section node via a ``part_of`` edge.
Every added node and edge carries synthetic provenance so the patch satisfies
TD-11 (provenance is non-negotiable).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    GraphPatch,
    Node,
    NodeKind,
    Provenance,
    VerificationStatus,
)
from jarword_core.templates import (
    Template,
    TemplateRegistry,
    default_registry,
    project_graph_to_template,
)

logger = logging.getLogger(__name__)


# ─── LLM provider protocol ───────────────────────────────────────────────


@runtime_checkable
class ReorganizerLLMProvider(Protocol):
    """Minimal interface for an LLM that proposes template structure.

    Mirrors :class:`jarword_core.chat.ChatLLMProvider` so any chat-style
    provider can be reused here.
    """

    name: str
    model: str

    def is_available(self) -> bool: ...
    def generate(self, prompt: str, **kwargs: Any) -> str: ...


# ─── Result dataclasses ──────────────────────────────────────────────────


@dataclass
class GraphStructureAnalysis:
    """A structural summary of a CogGraph used to pick a template.

    Attributes:
        node_count / edge_count: basic size metrics.
        node_kind_distribution: count of nodes per :class:`NodeKind`.
        edge_kind_distribution: count of edges per :class:`EdgeKind`.
        topic_clusters: list of (topic_label, [neighbor_node_ids]) — nodes
            of kind ``topic`` and the nodes connected to them.
        density: edge_count / (node_count * (node_count-1) / 2), 0 for tiny
            graphs.
        avg_confidence: mean node confidence.
        dominant_kinds: node kinds sorted by frequency (descending).
    """

    node_count: int = 0
    edge_count: int = 0
    node_kind_distribution: dict[str, int] = field(default_factory=dict)
    edge_kind_distribution: dict[str, int] = field(default_factory=dict)
    topic_clusters: list[tuple[str, list[str]]] = field(default_factory=list)
    density: float = 0.0
    avg_confidence: float = 0.0
    dominant_kinds: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "node_kind_distribution": dict(self.node_kind_distribution),
            "edge_kind_distribution": dict(self.edge_kind_distribution),
            "topic_clusters": [
                {"topic": t, "neighbors": n} for t, n in self.topic_clusters
            ],
            "density": self.density,
            "avg_confidence": self.avg_confidence,
            "dominant_kinds": list(self.dominant_kinds),
        }


@dataclass
class TemplateProposal:
    """The result of :meth:`TemplateReorganizer.propose_template`."""

    template_id: str
    template: Template
    rationale: str = ""
    confidence: float = 1.0
    source: str = "heuristic"  # "heuristic" | "llm"

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "template": self.template.model_dump(),
            "rationale": self.rationale,
            "confidence": self.confidence,
            "source": self.source,
        }


# ─── Heuristic scoring ───────────────────────────────────────────────────


# Each built-in template is associated with the node kinds that signal it.
_HEURISTIC_KIND_WEIGHTS: dict[str, dict[NodeKind, int]] = {
    "academic": {
        NodeKind.method: 3,
        NodeKind.tool: 1,
        NodeKind.evidence: 3,
        NodeKind.metric: 3,
        NodeKind.claim: 2,
        NodeKind.assumption: 2,
        NodeKind.tradeoff: 2,
        NodeKind.question: 1,
    },
    "technical": {
        NodeKind.system: 3,
        NodeKind.component: 3,
        NodeKind.tool: 2,
        NodeKind.decision: 2,
        NodeKind.risk: 2,
        NodeKind.tradeoff: 1,
        NodeKind.metric: 1,
    },
    "learning": {
        NodeKind.concept: 3,
        NodeKind.topic: 2,
        NodeKind.question: 3,
        NodeKind.evidence: 2,
        NodeKind.entity: 1,
        NodeKind.method: 1,
    },
    "blog": {
        NodeKind.claim: 3,
        NodeKind.topic: 2,
        NodeKind.evidence: 1,
        NodeKind.decision: 1,
        NodeKind.assumption: 1,
        NodeKind.tradeoff: 1,
    },
}


def _heuristic_pick_template(
    analysis: GraphStructureAnalysis,
    registry: TemplateRegistry,
) -> TemplateProposal:
    """Pick the best template using node-kind distribution scoring."""
    if analysis.node_count == 0:
        template = registry.get("blank")
        assert template is not None
        return TemplateProposal(
            template_id="blank",
            template=template,
            rationale="Graph is empty; blank template selected.",
            confidence=1.0,
            source="heuristic",
        )

    counts: dict[NodeKind, int] = {}
    for kind_str, count in analysis.node_kind_distribution.items():
        try:
            counts[NodeKind(kind_str)] = count
        except ValueError:
            continue

    scores: dict[str, float] = {}
    for template_id, weights in _HEURISTIC_KIND_WEIGHTS.items():
        score = sum(counts.get(kind, 0) * weight for kind, weight in weights.items())
        # Normalize by total nodes so larger graphs don't dominate trivially.
        scores[template_id] = score / max(analysis.node_count, 1)

    best_id = max(scores, key=lambda k: scores[k])
    best_score = scores[best_id]

    # If nothing scored meaningfully, fall back to blank.
    if best_score <= 0:
        template = registry.get("blank")
        assert template is not None
        return TemplateProposal(
            template_id="blank",
            template=template,
            rationale="No strong academic/technical/learning/blog signal in node kinds; blank template selected.",
            confidence=0.5,
            source="heuristic",
        )

    template = registry.get(best_id)
    assert template is not None
    # Confidence: best score relative to the sum of all scores.
    total = sum(scores.values()) or 1.0
    confidence = round(best_score / total, 3)
    rationale = (
        f"Heuristic match: node-kind distribution favors '{best_id}' "
        f"(score={best_score:.3f}). Dominant kinds: {', '.join(analysis.dominant_kinds[:5])}."
    )
    return TemplateProposal(
        template_id=best_id,
        template=template,
        rationale=rationale,
        confidence=confidence,
        source="heuristic",
    )


# ─── LLM prompt + response parsing ───────────────────────────────────────


def _build_llm_prompt(graph: CogGraph, analysis: GraphStructureAnalysis) -> str:
    node_lines = [
        f"- id={n.id} kind={n.kind.value} label={n.label!r} confidence={n.confidence}"
        for n in graph.nodes[:60]  # cap to keep prompt small
    ]
    edge_lines = [
        f"- {e.src} --{e.kind.value}--> {e.dst}" for e in graph.edges[:60]
    ]
    available = ["academic", "technical", "learning", "blog", "blank"]
    return (
        "You are reorganizing a cognitive graph into a document template.\n"
        "Choose ONE template id and assign each node to a section of that template.\n\n"
        f"Available template ids: {available}\n\n"
        "Structural analysis:\n"
        f"{json.dumps(analysis.to_dict(), indent=2)}\n\n"
        f"Nodes ({len(graph.nodes)}):\n" + "\n".join(node_lines) + "\n\n"
        f"Edges ({len(graph.edges)}):\n" + "\n".join(edge_lines) + "\n\n"
        "Respond with ONLY a JSON object of the form:\n"
        '{"template_id": "<one of the ids>", "rationale": "<short reason>", '
        '"sections": {"<Section Title>": ["<node_id>", ...]}}\n'
        "Do not include any text outside the JSON."
    )


def _extract_json_object(text: str) -> str | None:
    """Pull the first {...} block out of an LLM response."""
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def _parse_llm_response(
    response: str,
    registry: TemplateRegistry,
) -> tuple[TemplateProposal, dict[str, list[str]]] | None:
    blob = _extract_json_object(response)
    if blob is None:
        return None
    try:
        data = json.loads(blob)
    except json.JSONDecodeError:
        return None
    template_id = data.get("template_id")
    if not isinstance(template_id, str):
        return None
    template = registry.get(template_id)
    if template is None:
        return None
    rationale = str(data.get("rationale", ""))
    sections_raw = data.get("sections", {})
    sections: dict[str, list[str]] = {}
    if isinstance(sections_raw, dict):
        for title, ids in sections_raw.items():
            if isinstance(ids, list):
                sections[str(title)] = [str(i) for i in ids]
    proposal = TemplateProposal(
        template_id=template_id,
        template=template,
        rationale=rationale or f"LLM selected template '{template_id}'.",
        confidence=0.8,
        source="llm",
    )
    return proposal, sections


# ─── Synthetic provenance ────────────────────────────────────────────────


def _synthetic_provenance(graph: CogGraph, snippet: str) -> Provenance:
    """Build a minimal provenance entry for synthesized reorganization nodes.

    TD-11 requires provenance on every added node/edge. Reorganization is a
    structural transform, not an extraction, so we record a synthetic span
    pointing at the graph's first document (or a placeholder).
    """
    document_id = graph.document_ids[0] if graph.document_ids else f"graph:{graph.id}"
    return Provenance(
        document_id=document_id,
        chunk_id="template_reorganizer",
        char_start=0,
        char_end=0,
        snippet=snippet,
    )


# ─── TemplateReorganizer ─────────────────────────────────────────────────


class TemplateReorganizer:
    """Analyze a CogGraph and propose a template + section organization.

    Usage::

        rz = TemplateReorganizer(graph, llm_provider=provider)
        analysis = rz.analyze_graph_structure()
        proposal = rz.propose_template()
        mapping = rz.propose_section_mapping(proposal)
        patch = rz.generate_reorganization_patch(proposal, mapping)
    """

    def __init__(
        self,
        graph: CogGraph,
        llm_provider: ReorganizerLLMProvider | None = None,
        registry: TemplateRegistry | None = None,
    ) -> None:
        self.graph = graph
        self.llm_provider = llm_provider
        self.registry = registry or default_registry()
        # Cache the last LLM section mapping so propose_template /
        # propose_section_mapping stay consistent when both are called.
        self._llm_sections: dict[str, list[str]] | None = None

    # ── Structure analysis ───────────────────────────────────────────

    def analyze_graph_structure(self) -> GraphStructureAnalysis:
        """Summarize the graph's structure for template selection."""
        node_kind_dist: dict[str, int] = {}
        for node in self.graph.nodes:
            node_kind_dist[node.kind.value] = node_kind_dist.get(node.kind.value, 0) + 1

        edge_kind_dist: dict[str, int] = {}
        for edge in self.graph.edges:
            edge_kind_dist[edge.kind.value] = edge_kind_dist.get(edge.kind.value, 0) + 1

        # Topic clusters: each topic node + its neighbor ids.
        topic_clusters: list[tuple[str, list[str]]] = []
        for node in self.graph.nodes:
            if node.kind == NodeKind.topic:
                neighbors = self.graph.neighbors(node.id)
                topic_clusters.append((node.label, [n.id for n in neighbors]))

        n = len(self.graph.nodes)
        max_edges = n * (n - 1) / 2 if n > 1 else 0
        density = (len(self.graph.edges) / max_edges) if max_edges > 0 else 0.0

        avg_conf = 0.0
        if self.graph.nodes:
            avg_conf = round(
                sum(node.confidence for node in self.graph.nodes) / len(self.graph.nodes),
                4,
            )

        dominant = sorted(node_kind_dist, key=lambda k: node_kind_dist[k], reverse=True)

        return GraphStructureAnalysis(
            node_count=n,
            edge_count=len(self.graph.edges),
            node_kind_distribution=node_kind_dist,
            edge_kind_distribution=edge_kind_dist,
            topic_clusters=topic_clusters,
            density=round(density, 4),
            avg_confidence=avg_conf,
            dominant_kinds=dominant,
        )

    # ── Template proposal ────────────────────────────────────────────

    def propose_template(self) -> TemplateProposal:
        """Propose the best template, using the LLM if available."""
        analysis = self.analyze_graph_structure()

        if self.llm_provider is not None and self.llm_provider.is_available():
            try:
                response = self.llm_provider.generate(
                    _build_llm_prompt(self.graph, analysis)
                )
                parsed = _parse_llm_response(response, self.registry)
                if parsed is not None:
                    proposal, sections = parsed
                    self._llm_sections = sections
                    return proposal
            except Exception:  # noqa: BLE001 - LLM failures fall back to heuristic
                logger.warning("LLM template proposal failed; using heuristic", exc_info=True)

        return _heuristic_pick_template(analysis, self.registry)

    # ── Section mapping ──────────────────────────────────────────────

    def propose_section_mapping(
        self,
        proposal: TemplateProposal | None = None,
    ) -> dict[str, list[str]]:
        """Map graph nodes to template sections.

        Uses the LLM-provided mapping when available; otherwise falls back to
        :func:`project_graph_to_template`.
        """
        if proposal is None:
            proposal = self.propose_template()

        # Prefer an LLM-provided mapping if we have one for this proposal.
        if proposal.source == "llm" and self._llm_sections:
            return self._normalize_llm_mapping(proposal.template, self._llm_sections)

        return project_graph_to_template(self.graph, proposal.template)

    def _normalize_llm_mapping(
        self,
        template: Template,
        llm_sections: dict[str, list[str]],
    ) -> dict[str, list[str]]:
        """Validate an LLM section mapping against the template + graph."""
        valid_node_ids = {n.id for n in self.graph.nodes}
        section_titles = {s.title for s in template.ordered_sections()}

        result: dict[str, list[str]] = {}
        assigned: set[str] = set()
        for title, ids in llm_sections.items():
            # Accept exact section titles; ignore unknown ones.
            if title not in section_titles:
                continue
            clean = [nid for nid in ids if nid in valid_node_ids]
            result[title] = clean
            assigned.update(clean)

        # Ensure required sections appear and unassigned nodes get placed.
        for section in template.ordered_sections():
            result.setdefault(section.title, [])
        unsorted = [n.id for n in self.graph.nodes if n.id not in assigned]
        if unsorted:
            # Place leftovers via the template's kind rules.
            fallback = project_graph_to_template(self.graph, template)
            for title, ids in fallback.items():
                if title in result:
                    extras = [nid for nid in ids if nid not in assigned]
                    result[title].extend(extras)
                    assigned.update(extras)
                else:
                    result[title] = list(ids)
            still_unsorted = [nid for nid in unsorted if nid not in assigned]
            if still_unsorted:
                result["Unsorted"] = still_unsorted
        return result

    # ── Reorganization patch ─────────────────────────────────────────

    def generate_reorganization_patch(
        self,
        proposal: TemplateProposal | None = None,
        section_mapping: dict[str, list[str]] | None = None,
        author: str = "template_reorganizer",
    ) -> GraphPatch:
        """Create a GraphPatch that restructures the graph to match a template.

        For every section in the proposed template a new ``topic`` node is
        added (label = section title) and every content node mapped to that
        section is connected to it via a ``part_of`` edge. All added nodes
        and edges carry synthetic provenance so the patch is TD-11 compliant.
        """
        if proposal is None:
            proposal = self.propose_template()
        if section_mapping is None:
            section_mapping = self.propose_section_mapping(proposal)

        add_nodes: list[Node] = []
        add_edges: list[Edge] = []
        section_node_ids: dict[str, str] = {}

        for section in proposal.template.ordered_sections():
            section_node = Node(
                label=section.title,
                kind=NodeKind.topic,
                content=f"Template section: {section.title}",
                confidence=proposal.confidence,
                provenance=[
                    _synthetic_provenance(
                        self.graph, f"section node for '{section.title}'"
                    )
                ],
                attributes={
                    "template_section": section.title,
                    "template_id": proposal.template_id,
                    "required": section.required,
                },
            )
            add_nodes.append(section_node)
            section_node_ids[section.title] = section_node.id

        # Connect each mapped content node to its section node.
        for section_title, node_ids in section_mapping.items():
            section_node_id = section_node_ids.get(section_title)
            if section_node_id is None:
                # Unknown section (e.g. "Unsorted") — create a node for it.
                section_node = Node(
                    label=section_title,
                    kind=NodeKind.topic,
                    content=f"Template section: {section_title}",
                    confidence=proposal.confidence,
                    provenance=[
                        _synthetic_provenance(
                            self.graph, f"section node for '{section_title}'"
                        )
                    ],
                    attributes={
                        "template_section": section_title,
                        "template_id": proposal.template_id,
                        "required": False,
                    },
                )
                add_nodes.append(section_node)
                section_node_ids[section_title] = section_node.id
                section_node_id = section_node.id

            for node_id in node_ids:
                # Don't add edges between two section nodes or self-loops.
                if node_id == section_node_id:
                    continue
                if not self.graph.has_node(node_id):
                    continue
                add_edges.append(
                    Edge(
                        src=node_id,
                        dst=section_node_id,
                        kind=EdgeKind.part_of,
                        confidence=proposal.confidence,
                        provenance=[
                            _synthetic_provenance(
                                self.graph,
                                f"part_of edge: {node_id} -> {section_title}",
                            )
                        ],
                        attributes={
                            "template_section": section_title,
                            "template_id": proposal.template_id,
                        },
                    )
                )

        return GraphPatch(
            base_id=self.graph.id,
            author=author,
            intent=(
                f"Reorganize graph into '{proposal.template_id}' template structure"
            ),
            reason=(
                f"Template reorganization: {proposal.rationale or 'no rationale provided'}"
            ),
            verification=(
                f"Synthetic provenance attached to {len(add_nodes)} section nodes "
                f"and {len(add_edges)} part_of edges; template={proposal.template_id}."
            ),
            add_nodes=add_nodes,
            add_edges=add_edges,
            verification_status=VerificationStatus.pending,
        )


__all__ = [
    "GraphStructureAnalysis",
    "ReorganizerLLMProvider",
    "TemplateProposal",
    "TemplateReorganizer",
]
