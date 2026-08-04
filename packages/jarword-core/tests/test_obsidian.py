"""Tests for Obsidian Markdown compatibility (task #563)."""

from __future__ import annotations

from pathlib import Path

import pytest
from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    Node,
    NodeKind,
)
from jarword_core.graph.patch import validate_patch
from jarword_core.obsidian import (
    ObsidianExporter,
    ObsidianImporter,
    WikiLink,
    dump_frontmatter,
    parse_frontmatter,
    parse_tags,
    parse_wiki_links,
    render_frontmatter_block,
)
from jarword_ingest.models import Document

# ─── Fixtures ───────────────────────────────────────────────────────────


def _node(
    kind: NodeKind = NodeKind.concept,
    label: str = "Concept A",
    content: str = "Some content",
) -> Node:
    return Node(label=label, kind=kind, content=content)


def _graph(nodes: list[Node], edges: list[Edge] | None = None) -> CogGraph:
    return CogGraph(
        project_id="test",
        document_ids=["doc_1"],
        nodes=nodes,
        edges=edges or [],
    )


@pytest.fixture
def sample_graph() -> CogGraph:
    a = _node(NodeKind.concept, "Gradient Descent", "An optimization algorithm.")
    b = _node(NodeKind.method, "Backprop", "Uses the chain rule.")
    c = _node(NodeKind.claim, "GD converges", "Under convexity.")
    edges = [
        Edge(src=a.id, dst=b.id, kind=EdgeKind.relates_to),
        Edge(src=b.id, dst=c.id, kind=EdgeKind.supports),
    ]
    return _graph([a, b, c], edges)


# ─── Frontmatter parsing ────────────────────────────────────────────────


class TestParseFrontmatter:
    def test_no_frontmatter(self):
        data, body = parse_frontmatter("Just body text.\n")
        assert data == {}
        assert body == "Just body text.\n"

    def test_simple_key_value(self):
        text = "---\ntitle: Hello\nkind: concept\n---\nBody here.\n"
        data, body = parse_frontmatter(text)
        assert data["title"] == "Hello"
        assert data["kind"] == "concept"
        assert body == "Body here.\n"

    def test_quoted_string(self):
        text = '---\ntitle: "Hello: World"\n---\nbody\n'
        data, _ = parse_frontmatter(text)
        assert data["title"] == "Hello: World"

    def test_inline_list(self):
        text = "---\ntags: [a, b, c]\n---\nbody\n"
        data, _ = parse_frontmatter(text)
        assert data["tags"] == ["a", "b", "c"]

    def test_block_list(self):
        text = "---\ntags:\n  - a\n  - b\n---\nbody\n"
        data, _ = parse_frontmatter(text)
        assert data["tags"] == ["a", "b"]

    def test_boolean_and_number(self):
        text = "---\nverified: true\nscore: 0.9\n---\nbody\n"
        data, _ = parse_frontmatter(text)
        assert data["verified"] is True
        assert data["score"] == 0.9

    def test_empty_frontmatter_value(self):
        text = "---\ntitle:\n---\nbody\n"
        data, _ = parse_frontmatter(text)
        # An empty value with no block items becomes an empty list.
        assert data["title"] == []

    def test_unclosed_frontmatter_returns_nothing(self):
        text = "---\ntitle: Hello\nbody without close\n"
        data, body = parse_frontmatter(text)
        assert data == {}
        assert body == text


class TestDumpFrontmatter:
    def test_roundtrip_simple(self):
        data = {"title": "Hello", "kind": "concept"}
        out = dump_frontmatter(data)
        parsed, _ = parse_frontmatter("---\n" + out + "\n---\nbody\n")
        assert parsed["title"] == "Hello"
        assert parsed["kind"] == "concept"

    def test_list_serialized_as_block(self):
        out = dump_frontmatter({"tags": ["a", "b"]})
        assert "- a" in out
        assert "- b" in out

    def test_render_frontmatter_block_has_delimiters(self):
        block = render_frontmatter_block({"title": "X"})
        assert block.startswith("---\n")
        assert "---\n" in block[4:]


# ─── Wiki-link parsing ──────────────────────────────────────────────────


class TestParseWikiLinks:
    def test_simple_link(self):
        links = parse_wiki_links("See [[Gradient Descent]] for more.")
        assert len(links) == 1
        assert links[0].target == "Gradient Descent"
        assert links[0].alias is None

    def test_aliased_link(self):
        links = parse_wiki_links("See [[Gradient Descent|GD]] now.")
        assert links[0].target == "Gradient Descent"
        assert links[0].alias == "GD"
        assert links[0].display == "GD"

    def test_multiple_links(self):
        links = parse_wiki_links("[[A]] and [[B]] and [[C|c]]")
        assert [link.target for link in links] == ["A", "B", "C"]

    def test_no_links(self):
        assert parse_wiki_links("no links here") == []

    def test_link_display_defaults_to_target(self):
        link = WikiLink(target="X")
        assert link.display == "X"


# ─── Tag parsing ────────────────────────────────────────────────────────


class TestParseTags:
    def test_simple_tag(self):
        assert parse_tags("body #concept text") == ["concept"]

    def test_multiple_tags(self):
        assert parse_tags("#a #b #c") == ["a", "b", "c"]

    def test_nested_tag(self):
        assert parse_tags("#project/sub") == ["project/sub"]

    def test_ignores_lone_hash(self):
        assert parse_tags("#") == []

    def test_ignores_header_hash(self):
        assert parse_tags("# Heading") == []


# ─── ObsidianExporter ───────────────────────────────────────────────────


class TestObsidianExporter:
    def test_export_node_has_frontmatter(self, sample_graph):
        node = sample_graph.nodes[0]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        assert md.startswith("---\n")
        data, body = parse_frontmatter(md)
        assert data["id"] == node.id
        assert data["title"] == node.label
        assert data["kind"] == node.kind.value
        assert data["confidence"] == node.confidence

    def test_export_node_frontmatter_keys(self, sample_graph):
        node = sample_graph.nodes[0]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        data, _ = parse_frontmatter(md)
        for key in ("id", "title", "kind", "confidence", "created", "updated", "tags", "aliases"):
            assert key in data

    def test_export_node_has_heading_and_content(self, sample_graph):
        node = sample_graph.nodes[0]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        assert f"# {node.label}" in md
        assert node.content in md

    def test_export_node_includes_wiki_links_for_edges(self, sample_graph):
        # node 0 has an edge to node 1.
        node = sample_graph.nodes[0]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        assert f"[[{sample_graph.nodes[1].label}]]" in md

    def test_export_node_includes_reverse_edges(self, sample_graph):
        # node 2 is the dst of an edge from node 1 — should still link back.
        node = sample_graph.nodes[2]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        assert f"[[{sample_graph.nodes[1].label}]]" in md

    def test_export_node_has_kind_tag(self, sample_graph):
        node = sample_graph.nodes[0]
        md = ObsidianExporter().export_node_to_markdown(node, sample_graph)
        assert "#concept" in md

    def test_export_graph_to_vault_writes_files(self, sample_graph, tmp_path):
        out = ObsidianExporter().export_graph_to_vault(sample_graph, tmp_path / "vault")
        md_files = list(out.glob("*.md"))
        assert len(md_files) == len(sample_graph.nodes)

    def test_export_graph_to_vault_creates_dir(self, sample_graph, tmp_path):
        target = tmp_path / "new_vault"
        assert not target.exists()
        ObsidianExporter().export_graph_to_vault(sample_graph, target)
        assert target.exists()

    def test_export_graph_to_vault_disambiguates_collisions(self, tmp_path):
        a = _node(NodeKind.concept, "Same", "a")
        b = _node(NodeKind.concept, "Same", "b")
        g = _graph([a, b])
        out = ObsidianExporter().export_graph_to_vault(g, tmp_path / "v")
        md_files = list(out.glob("*.md"))
        assert len(md_files) == 2
        names = {f.stem for f in md_files}
        assert "Same" in names
        assert any(n.startswith("Same-") for n in names)

    def test_exported_files_round_trip_links(self, sample_graph, tmp_path):
        out = ObsidianExporter().export_graph_to_vault(sample_graph, tmp_path / "vault")
        importer = ObsidianImporter()
        all_links: list[WikiLink] = []
        for md_file in out.glob("*.md"):
            parsed = importer.parse_markdown_file(md_file)
            all_links.extend(parsed.wiki_links)
        # At least the two edges should produce wiki-links.
        assert len(all_links) >= 2


# ─── ObsidianImporter ───────────────────────────────────────────────────


@pytest.fixture
def vault_dir(tmp_path) -> Path:
    """Create a tiny vault with two linked notes."""
    v = tmp_path / "vault"
    v.mkdir()
    (v / "Alpha.md").write_text(
        "---\n"
        "id: alpha\n"
        "title: Alpha\n"
        "kind: concept\n"
        "tags: [idea, core]\n"
        "---\n"
        "# Alpha\n\n"
        "Alpha is a concept. See [[Beta]] for more.\n\n"
        "#idea\n",
        encoding="utf-8",
    )
    (v / "Beta.md").write_text(
        "---\n"
        "id: beta\n"
        "title: Beta\n"
        "kind: method\n"
        "confidence: 0.8\n"
        "---\n"
        "# Beta\n\n"
        "Beta is a method related to [[Alpha|the alpha]].\n",
        encoding="utf-8",
    )
    return v


class TestObsidianImporter:
    def test_parse_markdown_file_extracts_frontmatter(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Alpha.md")
        assert parsed.frontmatter["id"] == "alpha"
        assert parsed.frontmatter["kind"] == "concept"
        assert parsed.frontmatter["tags"] == ["idea", "core"]

    def test_parse_markdown_file_extracts_body(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Alpha.md")
        assert "Alpha is a concept" in parsed.body

    def test_parse_markdown_file_extracts_wiki_links(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Alpha.md")
        assert any(link.target == "Beta" for link in parsed.wiki_links)

    def test_parse_markdown_file_extracts_aliased_link(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Beta.md")
        aliased = [link for link in parsed.wiki_links if link.alias]
        assert len(aliased) == 1
        assert aliased[0].target == "Alpha"
        assert aliased[0].alias == "the alpha"

    def test_parse_markdown_file_merges_tags(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Alpha.md")
        assert "idea" in parsed.tags
        assert "core" in parsed.tags

    def test_parse_markdown_file_title_from_frontmatter(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Alpha.md")
        assert parsed.title == "Alpha"

    def test_parse_markdown_file_kind_from_frontmatter(self, vault_dir):
        parsed = ObsidianImporter().parse_markdown_file(vault_dir / "Beta.md")
        assert parsed.kind == NodeKind.method

    def test_parse_markdown_file_no_frontmatter(self, tmp_path):
        f = tmp_path / "plain.md"
        f.write_text("# Plain\n\nNo frontmatter here.\n", encoding="utf-8")
        parsed = ObsidianImporter().parse_markdown_file(f)
        assert parsed.frontmatter == {}
        assert parsed.title == "plain"
        assert parsed.kind == NodeKind.concept

    def test_import_vault_returns_document(self, vault_dir):
        doc = ObsidianImporter().import_vault(vault_dir)
        assert isinstance(doc, Document)
        assert doc.format.value == "md"
        assert doc.chunk_count == 2

    def test_import_vault_chunks_have_spans(self, vault_dir):
        doc = ObsidianImporter().import_vault(vault_dir)
        for chunk in doc.chunks:
            assert chunk.char_end >= chunk.char_start
            assert chunk.document_id == doc.id

    def test_import_vault_content_concatenates(self, vault_dir):
        doc = ObsidianImporter().import_vault(vault_dir)
        assert "Alpha is a concept" in doc.content
        assert "Beta is a method" in doc.content

    def test_extract_graph_creates_nodes(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        assert graph.node_count() == 2
        labels = {n.label for n in graph.nodes}
        assert {"Alpha", "Beta"} <= labels

    def test_extract_graph_node_kinds_from_frontmatter(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        kinds = {n.label: n.kind for n in graph.nodes}
        assert kinds["Alpha"] == NodeKind.concept
        assert kinds["Beta"] == NodeKind.method

    def test_extract_graph_creates_edges_from_wiki_links(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        # Alpha -> Beta and Beta -> Alpha (two links).
        assert graph.edge_count() == 2
        assert all(e.kind == EdgeKind.relates_to for e in graph.edges)

    def test_extract_graph_nodes_have_provenance(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        for n in graph.nodes:
            assert n.provenance, f"node {n.label} missing provenance"

    def test_extract_graph_edges_have_provenance(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        for e in graph.edges:
            assert e.provenance, f"edge {e.id} missing provenance"

    def test_extract_graph_confidence_from_frontmatter(self, vault_dir):
        graph = ObsidianImporter().extract_graph_from_vault(vault_dir)
        beta = next(n for n in graph.nodes if n.label == "Beta")
        assert beta.confidence == 0.8

    def test_extract_graph_dangling_links_skipped(self, tmp_path):
        v = tmp_path / "v"
        v.mkdir()
        (v / "Solo.md").write_text(
            "---\ntitle: Solo\n---\nLinks to [[Nonexistent]].\n",
            encoding="utf-8",
        )
        graph = ObsidianImporter().extract_graph_from_vault(v)
        assert graph.node_count() == 1
        assert graph.edge_count() == 0


# ─── Round-trip ─────────────────────────────────────────────────────────


class TestRoundTrip:
    def test_export_then_import_rebuilds_graph(self, sample_graph, tmp_path):
        exporter = ObsidianExporter()
        importer = ObsidianImporter()
        out = exporter.export_graph_to_vault(sample_graph, tmp_path / "vault")
        rebuilt = importer.extract_graph_from_vault(out)
        assert rebuilt.node_count() == sample_graph.node_count()
        rebuilt_labels = {n.label for n in rebuilt.nodes}
        original_labels = {n.label for n in sample_graph.nodes}
        assert rebuilt_labels == original_labels

    def test_export_then_import_preserves_kinds(self, sample_graph, tmp_path):
        out = ObsidianExporter().export_graph_to_vault(sample_graph, tmp_path / "vault")
        rebuilt = ObsidianImporter().extract_graph_from_vault(out)
        kinds = {n.label: n.kind for n in rebuilt.nodes}
        assert kinds["Gradient Descent"] == NodeKind.concept
        assert kinds["Backprop"] == NodeKind.method
        assert kinds["GD converges"] == NodeKind.claim

    def test_export_then_import_recreates_edges(self, sample_graph, tmp_path):
        out = ObsidianExporter().export_graph_to_vault(sample_graph, tmp_path / "vault")
        rebuilt = ObsidianImporter().extract_graph_from_vault(out)
        # Original had 2 edges; round-trip should produce at least those links.
        assert rebuilt.edge_count() >= 2

    def test_rebuilt_graph_patch_validates(self, sample_graph, tmp_path):
        # The rebuilt graph's nodes/edges all carry provenance, so a patch
        # built from it should validate cleanly against itself (smoke test).
        out = ObsidianExporter().export_graph_to_vault(sample_graph, tmp_path / "vault")
        rebuilt = ObsidianImporter().extract_graph_from_vault(out)
        from jarword_core.graph.models import GraphPatch
        patch = GraphPatch(
            base_id=rebuilt.id,
            author="test",
            intent="noop",
            reason="smoke test",
            verification="no-op patch",
        )
        result = validate_patch(patch, rebuilt)
        assert result.valid, result.reasons
