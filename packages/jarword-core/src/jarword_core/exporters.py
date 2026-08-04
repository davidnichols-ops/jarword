"""Export CogGraphs to multiple formats.

Each exporter takes a CogGraph (and optionally a Template) and returns a
string in the target format. The Template, when provided, organizes nodes
into named sections; otherwise nodes are grouped by their NodeKind.

Supported formats:
- Markdown (export_graph_to_markdown)
- LaTeX   (export_graph_to_latex)
- HTML    (export_graph_to_html)  — includes KaTeX for math rendering
- JSON    (export_graph_to_json)  — full graph serialization
- Mermaid (export_graph_to_mermaid) — flowchart diagram
- CSV     (export_graph_to_csv)   — flat node table
"""

from __future__ import annotations

import csv
import io
import re
from typing import TYPE_CHECKING, Protocol

from jarword_core.graph.models import CogGraph, Edge, EdgeKind, Node, NodeKind

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

# Template may live in jarword_core.templates in the future. Import it
# defensively so this module never hard-fails when templates don't exist yet.
try:  # pragma: no cover - optional dependency
    from jarword_core.templates import Template as _Template  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001 - any import failure is acceptable
    _Template = None  # type: ignore[assignment]


class Template(Protocol):
    """Structural protocol for a template object.

    A Template groups nodes into named sections. Concrete implementations
    may come from jarword_core.templates; this protocol lets the exporters
    work with any duck-typed template (or None).
    """

    sections: Sequence[TemplateSection]

    def nodes_for_section(self, section: str, nodes: Iterable[Node]) -> list[Node]:
        """Return the subset of nodes that belong to the named section."""
        ...


class TemplateSection(Protocol):
    """A single section within a template."""

    name: str
    kind: NodeKind | None


# ─── Helpers ─────────────────────────────────────────────────────────────


def _node_label(node: Node) -> str:
    return node.label or node.id


def _node_math(node: Node) -> str | None:
    """Return math content from node attributes, if present."""
    for key in ("math", "latex", "formula"):
        value = node.attributes.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _escape_latex(text: str) -> str:
    """Escape special LaTeX characters in plain text."""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _escape_csv(text: str) -> str:
    return text


def _section_groups(graph: CogGraph, template: Template | None) -> list[tuple[str, list[Node]]]:
    """Group nodes into (section_name, nodes) pairs.

    If a template is provided, use its sections (in order) and place each
    node into the first section that claims it. Nodes not claimed by any
    section go into an "Other" bucket. If no template, group by NodeKind.
    """
    if template is not None:
        groups: list[tuple[str, list[Node]]] = []
        claimed: set[str] = set()
        for section in template.sections:
            name = getattr(section, "name", str(section))
            try:
                members = template.nodes_for_section(name, graph.nodes)
            except Exception:  # noqa: BLE001 - fall back to kind matching
                kind = getattr(section, "kind", None)
                members = [n for n in graph.nodes if kind is not None and n.kind == kind]
            ids = {n.id for n in members}
            claimed |= ids
            groups.append((name, list(members)))
        leftover = [n for n in graph.nodes if n.id not in claimed]
        if leftover:
            groups.append(("Other", leftover))
        return groups

    # No template: group by NodeKind, preserving enum declaration order.
    by_kind: dict[NodeKind, list[Node]] = {}
    for node in graph.nodes:
        by_kind.setdefault(node.kind, []).append(node)
    return [(kind.value, by_kind[kind]) for kind in NodeKind if kind in by_kind]


def _edge_label(graph: CogGraph, edge: Edge) -> str:
    src = graph.node_by_id(edge.src)
    dst = graph.node_by_id(edge.dst)
    src_label = _node_label(src) if src else edge.src
    dst_label = _node_label(dst) if dst else edge.dst
    return f"{src_label} → {dst_label}"


# ─── Markdown ────────────────────────────────────────────────────────────


def export_graph_to_markdown(graph: CogGraph, template: Template | None = None) -> str:
    """Export the graph as a Markdown document."""
    lines: list[str] = []
    lines.append(f"# CogGraph: {graph.id}")
    lines.append("")

    groups = _section_groups(graph, template)
    for section_name, nodes in groups:
        lines.append(f"## {section_name}")
        lines.append("")
        for node in nodes:
            lines.append(f"**{_node_label(node)}**")
            lines.append("")
            if node.content:
                lines.append(node.content)
                lines.append("")
            math = _node_math(node)
            if math:
                lines.append(f"${math}$")
                lines.append("")
            # outgoing "depends on" edges
            deps = [
                e for e in graph.edges
                if e.src == node.id and e.kind == EdgeKind.depends_on
            ]
            for edge in deps:
                dst = graph.node_by_id(edge.dst)
                dst_label = _node_label(dst) if dst else edge.dst
                lines.append(f"→ depends on → {dst_label}")
            if deps:
                lines.append("")

    # All edges summary at the bottom
    if graph.edges:
        lines.append("## Edges")
        lines.append("")
        for edge in graph.edges:
            lines.append(f"- {_edge_label(graph, edge)} (depends_on)")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


# ─── LaTeX ───────────────────────────────────────────────────────────────


def export_graph_to_latex(graph: CogGraph, template: Template | None = None) -> str:
    """Export the graph as a LaTeX document."""
    lines: list[str] = []
    lines.append(r"\documentclass{article}")
    lines.append(r"\usepackage{amsmath}")
    lines.append(r"\usepackage{hyperref}")
    lines.append(r"\title{CogGraph: " + _escape_latex(graph.id) + "}")
    lines.append(r"\begin{document}")
    lines.append(r"\maketitle")
    lines.append("")

    groups = _section_groups(graph, template)
    for section_name, nodes in groups:
        lines.append(r"\section{" + _escape_latex(section_name) + "}")
        for node in nodes:
            lines.append(r"\subsection{" + _escape_latex(_node_label(node)) + "}")
            lines.append("")
            if node.content:
                lines.append(_escape_latex(node.content))
                lines.append("")
            math = _node_math(node)
            if math:
                lines.append("\\begin{equation}")
                lines.append(math)
                lines.append(r"\end{equation}")
                lines.append("")

    # Edges
    if graph.edges:
        lines.append(r"\section{Edges}")
        lines.append("")
        for edge in graph.edges:
            src = graph.node_by_id(edge.src)
            dst = graph.node_by_id(edge.dst)
            src_label = _escape_latex(_node_label(src)) if src else _escape_latex(edge.src)
            dst_label = _escape_latex(_node_label(dst)) if dst else _escape_latex(edge.dst)
            lines.append(
                f"{src_label} $\\rightarrow$ {dst_label} (depends\\_on)"
            )
        lines.append("")

    lines.append(r"\end{document}")
    return "\n".join(lines) + "\n"


# ─── HTML ────────────────────────────────────────────────────────────────


_KATEX_CSS = "https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.css"
_KATEX_JS = "https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.js"
_KATEX_AUTORENDER = "https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/contrib/auto-render.min.js"


def export_graph_to_html(graph: CogGraph, template: Template | None = None) -> str:
    """Export the graph as a standalone HTML document with KaTeX for math."""
    lines: list[str] = []
    lines.append("<!DOCTYPE html>")
    lines.append("<html lang=\"en\">")
    lines.append("<head>")
    lines.append("<meta charset=\"utf-8\" />")
    lines.append(f"<title>CogGraph: {_escape_html(graph.id)}</title>")
    lines.append(f"<link rel=\"stylesheet\" href=\"{_KATEX_CSS}\" />")
    lines.append(f"<script defer src=\"{_KATEX_JS}\"></script>")
    lines.append(f"<script defer src=\"{_KATEX_AUTORENDER}\"></script>")
    lines.append(
        "<script defer>document.addEventListener('DOMContentLoaded',function()"
        "{if(window.renderMathInElement){renderMathInElement(document.body,"
        "{delimiters:[{left:'$$',right:'$$',display:true},"
        "{left:'$',right:'$',display:false}]})}});</script>"
    )
    lines.append("</head>")
    lines.append("<body>")
    lines.append(f"<h1>CogGraph: {_escape_html(graph.id)}</h1>")

    groups = _section_groups(graph, template)
    for section_name, nodes in groups:
        lines.append(f"<h2>{_escape_html(section_name)}</h2>")
        for node in nodes:
            lines.append("<section>")
            lines.append(f"<h3>{_escape_html(_node_label(node))}</h3>")
            if node.content:
                lines.append(f"<p>{_escape_html(node.content)}</p>")
            math = _node_math(node)
            if math:
                lines.append(f"<p>${_escape_html(math)}$</p>")
            lines.append("</section>")

    # Edges as a list at the bottom
    if graph.edges:
        lines.append("<h2>Edges</h2>")
        lines.append("<ul>")
        for edge in graph.edges:
            lines.append(f"<li>{_escape_html(_edge_label(graph, edge))} (depends_on)</li>")
        lines.append("</ul>")

    lines.append("</body>")
    lines.append("</html>")
    return "\n".join(lines) + "\n"


# ─── JSON ────────────────────────────────────────────────────────────────


def export_graph_to_json(graph: CogGraph) -> str:
    """Export the full graph as JSON using Pydantic serialization."""
    return graph.model_dump_json(indent=2)


# ─── Mermaid ─────────────────────────────────────────────────────────────


_MERMAID_ID_RE = re.compile(r"[^A-Za-z0-9]")


def _mermaid_id(node: Node) -> str:
    """Return a Mermaid-safe node identifier."""
    safe = _MERMAID_ID_RE.sub("_", node.id)
    return safe or "node"


def export_graph_to_mermaid(graph: CogGraph) -> str:
    """Export the graph as a Mermaid flowchart diagram."""
    lines: list[str] = []
    lines.append("flowchart TD")
    for node in graph.nodes:
        nid = _mermaid_id(node)
        label = _node_label(node).replace('"', "'")
        lines.append(f'    {nid}["{label}"]')
    for edge in graph.edges:
        src = graph.node_by_id(edge.src)
        dst = graph.node_by_id(edge.dst)
        src_id = _mermaid_id(src) if src else edge.src
        dst_id = _mermaid_id(dst) if dst else edge.dst
        label = edge.kind.value.replace("_", " ")
        lines.append(f"    {src_id} -->|{label}| {dst_id}")
    return "\n".join(lines) + "\n"


# ─── CSV ─────────────────────────────────────────────────────────────────


def export_graph_to_csv(graph: CogGraph) -> str:
    """Export nodes as CSV with columns: id, label, kind, content, confidence."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "label", "kind", "content", "confidence"])
    for node in graph.nodes:
        writer.writerow([
            node.id,
            node.label,
            node.kind.value,
            _escape_csv(node.content),
            f"{node.confidence}",
        ])
    return buffer.getvalue()


__all__ = [
    "Template",
    "TemplateSection",
    "export_graph_to_csv",
    "export_graph_to_html",
    "export_graph_to_json",
    "export_graph_to_latex",
    "export_graph_to_markdown",
    "export_graph_to_mermaid",
]
