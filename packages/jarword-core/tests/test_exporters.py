"""Tests for the CogGraph export system."""

from __future__ import annotations

import csv
import io
import json

import pytest
from jarword_core.exporters import (
    export_graph_to_csv,
    export_graph_to_html,
    export_graph_to_json,
    export_graph_to_latex,
    export_graph_to_markdown,
    export_graph_to_mermaid,
)
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
    Provenance,
)

# ─── Fixtures ────────────────────────────────────────────────────────────


def _prov(snippet: str = "snippet") -> Provenance:
    return Provenance(
        document_id="doc_1",
        chunk_id="c_1",
        char_start=0,
        char_end=len(snippet),
        snippet=snippet,
    )


def _node(
    label: str,
    kind: NodeKind = NodeKind.concept,
    content: str = "",
    attributes: dict | None = None,
    confidence: float = 1.0,
) -> Node:
    return Node(
        label=label,
        kind=kind,
        content=content,
        attributes=attributes or {},
        confidence=confidence,
        provenance=[_prov(label)],
    )


def _sample_graph() -> CogGraph:
    n1 = _node("Alpha", NodeKind.concept, "First concept", confidence=0.9)
    n2 = _node("Beta", NodeKind.claim, "Second claim", confidence=0.8)
    n3 = _node(
        "Gamma",
        NodeKind.method,
        "A method with math",
        attributes={"math": "E = mc^2"},
    )
    e = Edge(
        src=n1.id,
        dst=n2.id,
        kind=EdgeKind.depends_on,
        provenance=[_prov("edge")],
    )
    return CogGraph(
        project_id="proj_1",
        nodes=[n1, n2, n3],
        edges=[e],
    )


class FakeSection:
    def __init__(self, name: str, kind: NodeKind | None = None) -> None:
        self.name = name
        self.kind = kind


class FakeTemplate:
    """Minimal template duck-typed to satisfy the Template protocol."""

    def __init__(self, sections: list[FakeSection]) -> None:
        self.sections = sections

    def nodes_for_section(self, section: str, nodes):
        sec = next((s for s in self.sections if s.name == section), None)
        if sec is None or sec.kind is None:
            return []
        return [n for n in nodes if n.kind == sec.kind]


def _template() -> FakeTemplate:
    return FakeTemplate(
        [
            FakeSection("Concepts", NodeKind.concept),
            FakeSection("Claims", NodeKind.claim),
            FakeSection("Methods", NodeKind.method),
        ]
    )


# ─── Markdown ────────────────────────────────────────────────────────────


class TestMarkdown:
    def test_produces_string(self) -> None:
        out = export_graph_to_markdown(_sample_graph())
        assert isinstance(out, str)
        assert len(out) > 0

    def test_has_headings(self) -> None:
        out = export_graph_to_markdown(_sample_graph())
        assert "# CogGraph" in out
        assert "## concept" in out
        assert "## claim" in out

    def test_bold_labels(self) -> None:
        out = export_graph_to_markdown(_sample_graph())
        assert "**Alpha**" in out

    def test_math_rendered(self) -> None:
        out = export_graph_to_markdown(_sample_graph())
        assert "$E = mc^2$" in out

    def test_depends_on_notation(self) -> None:
        graph = _sample_graph()
        out = export_graph_to_markdown(graph)
        assert "→ depends on →" in out

    def test_template_sections(self) -> None:
        out = export_graph_to_markdown(_sample_graph(), template=_template())
        assert "## Concepts" in out
        assert "## Claims" in out
        assert "## Methods" in out


# ─── LaTeX ───────────────────────────────────────────────────────────────


class TestLatex:
    def test_has_documentclass(self) -> None:
        out = export_graph_to_latex(_sample_graph())
        assert r"\documentclass{article}" in out

    def test_has_preamble_packages(self) -> None:
        out = export_graph_to_latex(_sample_graph())
        assert r"\usepackage{amsmath}" in out
        assert r"\usepackage{hyperref}" in out

    def test_sections_and_textbf(self) -> None:
        out = export_graph_to_latex(_sample_graph())
        assert r"\section{concept}" in out
        assert r"\subsection{Alpha}" in out

    def test_edge_notation(self) -> None:
        out = export_graph_to_latex(_sample_graph())
        assert r"$\rightarrow$" in out
        assert r"depends\_on" in out


# ─── HTML ────────────────────────────────────────────────────────────────


class TestHtml:
    def test_has_katex_cdn(self) -> None:
        out = export_graph_to_html(_sample_graph())
        assert "cdn.jsdelivr.net/npm/katex" in out
        assert "katex.min.css" in out
        assert "katex.min.js" in out

    def test_section_elements(self) -> None:
        out = export_graph_to_html(_sample_graph())
        assert "<section>" in out
        assert "<h3>Alpha</h3>" in out

    def test_edges_list(self) -> None:
        out = export_graph_to_html(_sample_graph())
        assert "<ul>" in out
        assert "<li>" in out


# ─── JSON ────────────────────────────────────────────────────────────────


class TestJson:
    def test_valid_json(self) -> None:
        out = export_graph_to_json(_sample_graph())
        data = json.loads(out)
        assert isinstance(data, dict)
        assert "nodes" in data
        assert "edges" in data
        assert len(data["nodes"]) == 3
        assert len(data["edges"]) == 1

    def test_roundtrip(self) -> None:
        out = export_graph_to_json(_sample_graph())
        data = json.loads(out)
        assert data["nodes"][0]["label"] == "Alpha"


# ─── Mermaid ─────────────────────────────────────────────────────────────


class TestMermaid:
    def test_has_flowchart(self) -> None:
        out = export_graph_to_mermaid(_sample_graph())
        assert out.startswith("flowchart TD")

    def test_nodes_and_edges(self) -> None:
        out = export_graph_to_mermaid(_sample_graph())
        assert '["Alpha"]' in out
        assert "-->" in out
        assert "depends on" in out


# ─── CSV ─────────────────────────────────────────────────────────────────


class TestCsv:
    def test_has_headers(self) -> None:
        out = export_graph_to_csv(_sample_graph())
        reader = csv.reader(io.StringIO(out))
        header = next(reader)
        assert header == ["id", "label", "kind", "content", "confidence"]

    def test_rows(self) -> None:
        out = export_graph_to_csv(_sample_graph())
        reader = csv.DictReader(io.StringIO(out))
        rows = list(reader)
        assert len(rows) == 3
        assert rows[0]["label"] == "Alpha"
        assert rows[0]["kind"] == "concept"


# ─── Empty graph ─────────────────────────────────────────────────────────


class TestEmptyGraph:
    def _empty(self) -> CogGraph:
        return CogGraph(project_id="proj_1")

    def test_markdown(self) -> None:
        out = export_graph_to_markdown(self._empty())
        assert "# CogGraph" in out

    def test_latex(self) -> None:
        out = export_graph_to_latex(self._empty())
        assert r"\documentclass{article}" in out

    def test_html(self) -> None:
        out = export_graph_to_html(self._empty())
        assert "<html" in out

    def test_json(self) -> None:
        out = export_graph_to_json(self._empty())
        data = json.loads(out)
        assert data["nodes"] == []

    def test_mermaid(self) -> None:
        out = export_graph_to_mermaid(self._empty())
        assert out.startswith("flowchart TD")

    def test_csv(self) -> None:
        out = export_graph_to_csv(self._empty())
        reader = csv.reader(io.StringIO(out))
        rows = list(reader)
        assert rows[0] == ["id", "label", "kind", "content", "confidence"]
        assert len(rows) == 1  # header only


# ─── Template-based organization ─────────────────────────────────────────


class TestTemplateExport:
    def test_markdown_template_sections_present(self) -> None:
        out = export_graph_to_markdown(_sample_graph(), template=_template())
        # Template sections should appear, and kind-based sections should not
        assert "## Concepts" in out
        assert "## Claims" in out
        assert "## Methods" in out

    def test_latex_template_sections(self) -> None:
        out = export_graph_to_latex(_sample_graph(), template=_template())
        assert r"\section{Concepts}" in out
        assert r"\section{Claims}" in out

    def test_html_template_sections(self) -> None:
        out = export_graph_to_html(_sample_graph(), template=_template())
        assert "<h2>Concepts</h2>" in out
        assert "<h2>Methods</h2>" in out


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
