"""Template System — document scaffolds for CogGraph projection.

A Template describes how a CogGraph should be organized into sections for a
particular output genre (academic paper, technical report, learning notes,
blog post, or free-form). Each section declares which NodeKinds it collects
and which EdgeKinds it highlights. The `project_graph_to_template` function
maps a CogGraph onto a Template, producing a {section_title: [node_ids]}
dict that downstream renderers (markdown/latex/html) consume.

Templates are Pydantic models so they serialize cleanly to JSON for storage
and UI editing. A `TemplateRegistry` holds named templates; the default
registry ships with five built-in templates.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from jarword_core.graph.models import CogGraph, EdgeKind, NodeKind

# ─── Models ─────────────────────────────────────────────────────────────


class TemplateSection(BaseModel):
    """A single section within a Template.

    Attributes:
        title: Human-readable section heading.
        node_kinds: Which NodeKinds belong in this section (ordered).
        edge_kinds: Which EdgeKinds to highlight when rendering this section.
        order: Sort position relative to other sections (ascending).
        required: Whether the section must appear even if empty.
    """

    title: str
    node_kinds: list[NodeKind] = Field(default_factory=list)
    edge_kinds: list[EdgeKind] = Field(default_factory=list)
    order: int = 0
    required: bool = False


class Template(BaseModel):
    """A document template: ordered sections + rendering style.

    Attributes:
        id: Stable identifier (e.g. "academic").
        name: Display name.
        description: Short human description.
        sections: Ordered list of TemplateSection (sorted by `order` on access).
        style: Prose style hint — academic, technical, casual, or learning.
        export_format: Default render target — markdown, latex, or html.
        category: Display category for grouping in the UI (e.g. Academic,
            Business, Creative, Minimal). Defaults to "Custom" for
            user-defined templates.
        custom: True for user-defined templates (as opposed to built-ins).
    """

    id: str
    name: str
    description: str = ""
    sections: list[TemplateSection] = Field(default_factory=list)
    style: str = "academic"
    export_format: str = "markdown"
    category: str = "Custom"
    custom: bool = False

    def ordered_sections(self) -> list[TemplateSection]:
        """Return sections sorted by `order` (stable on insertion for ties)."""
        return sorted(self.sections, key=lambda s: s.order)


# ─── Built-in templates ─────────────────────────────────────────────────


def _academic_template() -> Template:
    return Template(
        id="academic",
        name="Academic Paper",
        description="IMRaD-style academic paper with references.",
        style="academic",
        export_format="latex",
        category="Academic",
        sections=[
            TemplateSection(
                title="Abstract",
                node_kinds=[NodeKind.claim, NodeKind.topic],
                edge_kinds=[EdgeKind.supports],
                order=0,
                required=True,
            ),
            TemplateSection(
                title="Introduction",
                node_kinds=[NodeKind.topic, NodeKind.concept, NodeKind.question],
                edge_kinds=[EdgeKind.relates_to],
                order=1,
                required=True,
            ),
            TemplateSection(
                title="Methods",
                node_kinds=[NodeKind.method, NodeKind.tool],
                edge_kinds=[EdgeKind.implements, EdgeKind.requires],
                order=2,
                required=True,
            ),
            TemplateSection(
                title="Results",
                node_kinds=[NodeKind.evidence, NodeKind.metric],
                edge_kinds=[EdgeKind.produces, EdgeKind.supports],
                order=3,
                required=True,
            ),
            TemplateSection(
                title="Discussion",
                node_kinds=[NodeKind.claim, NodeKind.assumption, NodeKind.tradeoff],
                edge_kinds=[EdgeKind.contradicts, EdgeKind.supports, EdgeKind.relates_to],
                order=4,
                required=False,
            ),
            TemplateSection(
                title="References",
                node_kinds=[NodeKind.entity],
                edge_kinds=[EdgeKind.derives_from],
                order=5,
                required=False,
            ),
        ],
    )


def _technical_template() -> Template:
    return Template(
        id="technical",
        name="Technical Report",
        description="Architecture-focused technical report.",
        style="technical",
        export_format="markdown",
        category="Business",
        sections=[
            TemplateSection(
                title="Overview",
                node_kinds=[NodeKind.topic, NodeKind.concept],
                edge_kinds=[EdgeKind.relates_to],
                order=0,
                required=True,
            ),
            TemplateSection(
                title="Architecture",
                node_kinds=[NodeKind.system, NodeKind.component],
                edge_kinds=[EdgeKind.part_of, EdgeKind.implements],
                order=1,
                required=True,
            ),
            TemplateSection(
                title="Components",
                node_kinds=[NodeKind.component, NodeKind.tool],
                edge_kinds=[EdgeKind.implements, EdgeKind.enables],
                order=2,
                required=False,
            ),
            TemplateSection(
                title="Dependencies",
                node_kinds=[NodeKind.component, NodeKind.tool, NodeKind.system],
                edge_kinds=[EdgeKind.depends_on, EdgeKind.requires],
                order=3,
                required=False,
            ),
            TemplateSection(
                title="Risks",
                node_kinds=[NodeKind.risk, NodeKind.assumption, NodeKind.tradeoff],
                edge_kinds=[EdgeKind.causes, EdgeKind.hinders],
                order=4,
                required=False,
            ),
            TemplateSection(
                title="Decisions",
                node_kinds=[NodeKind.decision, NodeKind.tradeoff],
                edge_kinds=[EdgeKind.alternative_to, EdgeKind.relates_to],
                order=5,
                required=False,
            ),
        ],
    )


def _learning_template() -> Template:
    return Template(
        id="learning",
        name="Learning Notes",
        description="Study notes organized around concepts and evidence.",
        style="learning",
        export_format="markdown",
        category="Academic",
        sections=[
            TemplateSection(
                title="Concepts",
                node_kinds=[NodeKind.concept, NodeKind.topic],
                edge_kinds=[EdgeKind.relates_to, EdgeKind.part_of],
                order=0,
                required=True,
            ),
            TemplateSection(
                title="Definitions",
                node_kinds=[NodeKind.entity, NodeKind.concept],
                edge_kinds=[EdgeKind.relates_to],
                order=1,
                required=False,
            ),
            TemplateSection(
                title="Examples",
                node_kinds=[NodeKind.evidence, NodeKind.method],
                edge_kinds=[EdgeKind.produces, EdgeKind.supports],
                order=2,
                required=False,
            ),
            TemplateSection(
                title="Questions",
                node_kinds=[NodeKind.question],
                edge_kinds=[EdgeKind.answers],
                order=3,
                required=False,
            ),
            TemplateSection(
                title="Evidence",
                node_kinds=[NodeKind.evidence, NodeKind.claim],
                edge_kinds=[EdgeKind.supports, EdgeKind.contradicts],
                order=4,
                required=False,
            ),
        ],
    )


def _blog_template() -> Template:
    return Template(
        id="blog",
        name="Blog Post",
        description="Narrative blog post with argument and evidence.",
        style="casual",
        export_format="html",
        category="Creative",
        sections=[
            TemplateSection(
                title="Hook",
                node_kinds=[NodeKind.claim, NodeKind.topic],
                edge_kinds=[EdgeKind.relates_to],
                order=0,
                required=True,
            ),
            TemplateSection(
                title="Context",
                node_kinds=[NodeKind.topic, NodeKind.concept, NodeKind.entity],
                edge_kinds=[EdgeKind.relates_to, EdgeKind.part_of],
                order=1,
                required=False,
            ),
            TemplateSection(
                title="Argument",
                node_kinds=[NodeKind.claim, NodeKind.assumption, NodeKind.tradeoff],
                edge_kinds=[EdgeKind.supports, EdgeKind.contradicts],
                order=2,
                required=True,
            ),
            TemplateSection(
                title="Evidence",
                node_kinds=[NodeKind.evidence, NodeKind.metric],
                edge_kinds=[EdgeKind.supports, EdgeKind.produces],
                order=3,
                required=False,
            ),
            TemplateSection(
                title="Conclusion",
                node_kinds=[NodeKind.claim, NodeKind.decision],
                edge_kinds=[EdgeKind.relates_to],
                order=4,
                required=True,
            ),
        ],
    )


def _blank_template() -> Template:
    return Template(
        id="blank",
        name="Blank",
        description="Free-form single-section template.",
        style="casual",
        export_format="markdown",
        category="Minimal",
        sections=[
            TemplateSection(
                title="Content",
                node_kinds=list(NodeKind),
                edge_kinds=list(EdgeKind),
                order=0,
                required=False,
            ),
        ],
    )


def _builtin_templates() -> list[Template]:
    return [
        _academic_template(),
        _technical_template(),
        _learning_template(),
        _blog_template(),
        _blank_template(),
    ]


# ─── Registry ───────────────────────────────────────────────────────────


class TemplateRegistry:
    """A named collection of Templates.

    Templates are keyed by their `id`. Registering a template with a
    duplicate id overwrites the previous entry.
    """

    def __init__(self) -> None:
        self._templates: dict[str, Template] = {}

    def register(self, template: Template) -> None:
        """Add or replace a template in the registry."""
        self._templates[template.id] = template

    def get(self, template_id: str) -> Template | None:
        """Return the template with `template_id`, or None if absent."""
        return self._templates.get(template_id)

    def list_templates(self) -> list[Template]:
        """Return all registered templates (insertion order)."""
        return list(self._templates.values())

    def __len__(self) -> int:
        return len(self._templates)

    def __contains__(self, template_id: str) -> bool:
        return template_id in self._templates


def default_registry() -> TemplateRegistry:
    """Return a registry pre-loaded with all five built-in templates."""
    registry = TemplateRegistry()
    for template in _builtin_templates():
        registry.register(template)
    return registry


# ─── Graph projection ───────────────────────────────────────────────────


def project_graph_to_template(graph: CogGraph, template: Template) -> dict[str, list[str]]:
    """Map a CogGraph onto a Template's sections.

    Each node is placed into the first section (in `order` sequence) whose
    `node_kinds` includes the node's kind. Nodes whose kind matches no
    section are collected under a synthetic "Unsorted" key (only present
    when there are such nodes). Required sections always appear in the
    result, even when empty.

    Args:
        graph: The CogGraph to project.
        template: The Template defining section structure.

    Returns:
        A dict mapping section title to a list of node ids, in section order.
    """
    sections = template.ordered_sections()
    result: dict[str, list[str]] = {section.title: [] for section in sections}

    # Map each node kind to the first section that accepts it.
    kind_to_section: dict[NodeKind, str] = {}
    for section in sections:
        for kind in section.node_kinds:
            # First section (in order) wins; don't overwrite an earlier match.
            kind_to_section.setdefault(kind, section.title)

    unsorted: list[str] = []
    for node in graph.nodes:
        section_title = kind_to_section.get(node.kind)
        if section_title is not None:
            result[section_title].append(node.id)
        else:
            unsorted.append(node.id)

    # Drop empty optional sections but keep required ones.
    pruned: dict[str, list[str]] = {}
    for section in sections:
        if result[section.title] or section.required:
            pruned[section.title] = result[section.title]

    if unsorted:
        pruned["Unsorted"] = unsorted

    return pruned
