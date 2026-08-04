"""Obsidian Markdown compatibility (task #563).

Import and export of Obsidian-flavored Markdown with:

- YAML frontmatter (metadata between ``---`` delimiters)
- Wiki-links (``[[note name]]`` and ``[[note name|alias]]``)
- Tags (``#tag`` in the body and a ``tags:`` list in frontmatter)
- Backlinks (implicit via wiki-links — every link creates a reverse edge)

The exporter writes one ``.md`` file per :class:`Node`; the importer reads a
vault folder back into a :class:`Document` (with chunks) and can rebuild a
:class:`CogGraph` from it.

A small, dependency-free YAML subset parser/serializer is included so this
module works without PyYAML (the Jarword core does not depend on it). It
handles the simple key/value, quoted-string, inline-list and block-list
forms that Obsidian frontmatter uses in practice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarword_ingest.models import (
    Chunk,
    ChunkKind,
    Document,
    DocumentFormat,
)

from jarword_core.graph.models import (
    CogGraph,
    Edge,
    EdgeKind,
    ExtractionMeta,
    Node,
    NodeKind,
    Provenance,
)

# ─── Filename / slug helpers ─────────────────────────────────────────────


_INVALID_FS_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _slugify(text: str) -> str:
    """Turn a node label into an Obsidian-safe filename stem."""
    cleaned = _INVALID_FS_CHARS.sub(" ", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "untitled"


def _note_filename(label: str) -> str:
    return f"{_slugify(label)}.md"


# ─── Minimal YAML frontmatter parser/serializer ─────────────────────────


def _parse_scalar(raw: str) -> Any:
    """Parse a single YAML scalar value into a Python primitive."""
    s = raw.strip()
    if s == "":
        return ""
    # Quoted strings
    if (s.startswith('"') and s.endswith('"')) or (
        s.startswith("'") and s.endswith("'")
    ):
        return s[1:-1]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", "none"):
        return None
    # Numbers
    try:
        if "." in s or "e" in s or "E" in s:
            return float(s)
        return int(s)
    except ValueError:
        return s


def _parse_inline_list(raw: str) -> list[Any]:
    """Parse ``[a, b, c]`` into a list of scalars."""
    inner = raw.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    if not inner.strip():
        return []
    parts = [p.strip() for p in inner.split(",")]
    return [_parse_scalar(p) for p in parts if p.strip()]


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Split a markdown string into (frontmatter_dict, body).

    Frontmatter is the leading block delimited by ``---`` lines. If no
    frontmatter is present, returns ``({}, text)``.
    """
    if not text.startswith("---"):
        return {}, text
    # Find the closing delimiter on its own line.
    m = re.search(r"\n---\s*(?:\r?\n|$)", text)
    if m is None:
        return {}, text
    header = text[3 : m.start()]  # between first --- and \n---
    # Advance past the closing delimiter line.
    body_start = m.end()
    # The regex consumes through the newline after ---; body starts there.
    body = text[body_start:] if body_start < len(text) else ""

    data: dict[str, Any] = {}
    current_key: str | None = None
    current_list: list[Any] | None = None

    for line in header.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        # Block list item: "  - value"
        block_item = re.match(r"\s*-\s+(.*)$", line)
        if block_item and current_key is not None and current_list is not None:
            current_list.append(_parse_scalar(block_item.group(1)))
            continue
        # key: value
        kv = re.match(r"^([A-Za-z0-9_\-]+)\s*:\s*(.*)$", line)
        if kv:
            if current_list is not None and current_key is not None:
                data[current_key] = current_list
                current_list = None
            key = kv.group(1)
            val = kv.group(2).strip()
            if val == "":
                # Could be a block list or empty value; start a list buffer.
                current_key = key
                current_list = []
            elif val.startswith("["):
                data[key] = _parse_inline_list(val)
                current_key = None
                current_list = None
            else:
                data[key] = _parse_scalar(val)
                current_key = None
                current_list = None

    # Flush a trailing block list.
    if current_list is not None and current_key is not None:
        data[current_key] = current_list

    return data, body


def _format_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    s = str(value)
    # Quote if it contains special characters or looks like a number/bool.
    if s == "" or any(c in s for c in ':#"\'[]{},') or s.lower() in (
        "true",
        "false",
        "null",
        "yes",
        "no",
    ):
        return '"' + s.replace('"', '\\"') + '"'
    return s


def dump_frontmatter(data: dict[str, Any]) -> str:
    """Serialize a dict as a small YAML frontmatter block (without delimiters)."""
    lines: list[str] = []
    for key, value in data.items():
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                for item in value:
                    lines.append(f"  - {_format_scalar(item)}")
        else:
            lines.append(f"{key}: {_format_scalar(value)}")
    return "\n".join(lines)


def render_frontmatter_block(data: dict[str, Any]) -> str:
    """Return a full ``---\\n...\\n---`` frontmatter block."""
    return "---\n" + dump_frontmatter(data) + "\n---\n"


# ─── Wiki-link & tag parsing ─────────────────────────────────────────────


WIKI_LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
TAG_RE = re.compile(r"(?<![\w&])#([A-Za-z0-9_][A-Za-z0-9_\-/]*)")


@dataclass
class WikiLink:
    """A parsed wiki-link: target note name + optional display alias."""

    target: str
    alias: str | None = None

    @property
    def display(self) -> str:
        return self.alias or self.target


def parse_wiki_links(text: str) -> list[WikiLink]:
    """Return all wiki-links in ``text``, in order of appearance."""
    links: list[WikiLink] = []
    for m in WIKI_LINK_RE.finditer(text):
        inner = m.group(1)
        if "|" in inner:
            target, alias = inner.split("|", 1)
            links.append(WikiLink(target=target.strip(), alias=alias.strip()))
        else:
            links.append(WikiLink(target=inner.strip()))
    return links


def parse_tags(text: str) -> list[str]:
    """Return all ``#tag`` occurrences in ``text`` (without the leading #)."""
    return [m.group(1) for m in TAG_RE.finditer(text)]


# ─── Parsed markdown ─────────────────────────────────────────────────────


@dataclass
class ParsedMarkdown:
    """The result of parsing a single Obsidian ``.md`` file."""

    frontmatter: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    wiki_links: list[WikiLink] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    path: str = ""

    @property
    def title(self) -> str:
        """Best-effort note title: frontmatter title, then filename stem."""
        fm_title = self.frontmatter.get("title")
        if isinstance(fm_title, str) and fm_title:
            return fm_title
        if self.path:
            return Path(self.path).stem
        return "untitled"

    @property
    def id(self) -> str | None:
        fm_id = self.frontmatter.get("id")
        return str(fm_id) if fm_id is not None else None

    @property
    def kind(self) -> NodeKind:
        fm_kind = self.frontmatter.get("kind")
        if isinstance(fm_kind, str):
            try:
                return NodeKind(fm_kind)
            except ValueError:
                return NodeKind.other
        return NodeKind.concept


# ─── ObsidianExporter ────────────────────────────────────────────────────


class ObsidianExporter:
    """Export a :class:`CogGraph` as a folder of Obsidian markdown notes."""

    def export_node_to_markdown(self, node: Node, graph: CogGraph) -> str:
        """Export a single node as Obsidian-flavored markdown."""
        # Tags: node kind as a tag, plus any tags stored in attributes.
        tags: list[str] = [f"#{node.kind.value}"]
        extra = node.attributes.get("tags")
        if isinstance(extra, list):
            tags.extend(str(t) if not str(t).startswith("#") else str(t) for t in extra)
        # Deduplicate, preserve order.
        seen: set[str] = set()
        unique_tags: list[str] = []
        for t in tags:
            if t not in seen:
                seen.add(t)
                unique_tags.append(t)

        aliases: list[str] = []
        alias_attr = node.attributes.get("aliases")
        if isinstance(alias_attr, list):
            aliases = [str(a) for a in alias_attr]

        frontmatter: dict[str, Any] = {
            "id": node.id,
            "title": node.label,
            "kind": node.kind.value,
            "confidence": node.confidence,
            "created": node.created_at,
            "updated": node.updated_at,
            "tags": unique_tags,
            "aliases": aliases,
        }

        lines: list[str] = [render_frontmatter_block(frontmatter)]
        lines.append(f"# {node.label}")
        lines.append("")

        if node.content:
            lines.append(node.content)
            lines.append("")

        # Wiki-links for related nodes (edges in either direction).
        related: list[str] = []
        for edge in graph.edges:
            if edge.src == node.id:
                other = graph.node_by_id(edge.dst)
            elif edge.dst == node.id:
                other = graph.node_by_id(edge.src)
            else:
                continue
            if other is None:
                continue
            label = other.label or other.id
            related.append(f"- [[{label}]]")

        if related:
            lines.append("## Related")
            lines.append("")
            lines.extend(related)
            lines.append("")

        # Tags line in the body (Obsidian convention).
        if unique_tags:
            lines.append(" ".join(unique_tags))
            lines.append("")

        return "\n".join(lines).rstrip() + "\n"

    def export_graph_to_vault(self, graph: CogGraph, output_dir: str | Path) -> Path:
        """Export every node in ``graph`` as a ``.md`` file under ``output_dir``.

        Returns the output directory. Filenames are derived from node labels;
        collisions are disambiguated with a short id suffix.
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

        used_names: dict[str, int] = {}
        for node in graph.nodes:
            base = _slugify(node.label)
            name = base
            if name in used_names:
                used_names[name] += 1
                name = f"{base}-{used_names[name]}"
            else:
                used_names[name] = 0
            path = out / f"{name}.md"
            path.write_text(self.export_node_to_markdown(node, graph), encoding="utf-8")
        return out


# ─── ObsidianImporter ────────────────────────────────────────────────────


class ObsidianImporter:
    """Import an Obsidian vault into Jarword document/graph models."""

    def parse_markdown_file(self, path: str | Path) -> ParsedMarkdown:
        """Parse a single ``.md`` file into frontmatter, body, links, tags."""
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        frontmatter, body = parse_frontmatter(text)
        wiki_links = parse_wiki_links(body)
        body_tags = parse_tags(body)
        fm_tags_raw = frontmatter.get("tags", [])
        fm_tags: list[str] = []
        if isinstance(fm_tags_raw, list):
            fm_tags = [
                t[1:] if isinstance(t, str) and t.startswith("#") else str(t)
                for t in fm_tags_raw
            ]
        elif isinstance(fm_tags_raw, str):
            fm_tags = [
                fm_tags_raw[1:] if fm_tags_raw.startswith("#") else fm_tags_raw
            ]
        # Merge tags, dedup preserving order.
        all_tags: list[str] = []
        seen: set[str] = set()
        for t in fm_tags + body_tags:
            if t and t not in seen:
                seen.add(t)
                all_tags.append(t)
        return ParsedMarkdown(
            frontmatter=frontmatter,
            body=body,
            wiki_links=wiki_links,
            tags=all_tags,
            path=str(p),
        )

    def import_vault(self, vault_dir: str | Path) -> Document:
        """Import a vault folder into a single :class:`Document` with chunks.

        Each ``.md`` file becomes one chunk (kind ``paragraph`` for the body,
        with the file path stored in metadata). The document's ``content`` is
        the concatenation of all files.
        """
        vault = Path(vault_dir)
        md_files = sorted(vault.rglob("*.md"))

        parts: list[str] = []
        chunks: list[Chunk] = []
        cursor = 0
        for md_file in md_files:
            text = md_file.read_text(encoding="utf-8")
            parts.append(text)
            start = cursor
            end = cursor + len(text)
            cursor = end + 1  # +1 for the join newline
            parsed = self.parse_markdown_file(md_file)
            chunks.append(
                Chunk(
                    document_id="",  # filled in below
                    kind=ChunkKind.paragraph,
                    content=text,
                    char_start=start,
                    char_end=end,
                    section=parsed.title,
                    metadata={
                        "path": str(md_file),
                        "frontmatter": parsed.frontmatter,
                        "tags": parsed.tags,
                    },
                )
            )

        content = "\n".join(parts)
        doc = Document(
            project_id="obsidian-import",
            filename=vault.name or "vault",
            format=DocumentFormat.md,
            content=content,
            chunks=chunks,
            metadata={"source": "obsidian", "vault_dir": str(vault)},
        )
        # Backfill chunk document_ids.
        for chunk in doc.chunks:
            chunk.document_id = doc.id
        return doc

    def extract_graph_from_vault(
        self,
        vault_dir: str | Path,
        project_id: str = "obsidian-import",
    ) -> CogGraph:
        """Build a :class:`CogGraph` from an Obsidian vault.

        - Each ``.md`` note becomes a :class:`Node` (kind from frontmatter,
          default ``concept``).
        - Each wiki-link becomes a ``relates_to`` :class:`Edge` from the
          source note to the note whose label matches the link target.
        - Every node and edge carries synthetic provenance pointing at the
          file that produced it (TD-11 compliance).
        """
        vault = Path(vault_dir)
        md_files = sorted(vault.rglob("*.md"))
        parsed_files: list[tuple[Path, ParsedMarkdown]] = []
        nodes: list[Node] = []
        label_to_node: dict[str, Node] = {}

        for md_file in md_files:
            parsed = self.parse_markdown_file(md_file)
            node_id = parsed.id or f"n_{md_file.stem}"
            # Avoid duplicate ids across files.
            if any(n.id == node_id for n in nodes):
                node_id = f"{node_id}_{abs(hash(str(md_file))) % 100000:05d}"
            confidence = 1.0
            fm_conf = parsed.frontmatter.get("confidence")
            if isinstance(fm_conf, (int, float)):
                confidence = float(fm_conf)
            node = Node(
                id=node_id,
                label=parsed.title,
                kind=parsed.kind,
                content=parsed.body.strip(),
                confidence=confidence,
                provenance=[
                    Provenance(
                        document_id=str(md_file),
                        chunk_id=node_id,
                        char_start=0,
                        char_end=max(len(parsed.body), 0),
                        snippet=parsed.body[:200],
                    )
                ],
                attributes={
                    "tags": parsed.tags,
                    "path": str(md_file),
                    "aliases": parsed.frontmatter.get("aliases", []),
                },
            )
            nodes.append(node)
            label_to_node[parsed.title.lower()] = node
            # Also map aliases.
            aliases = parsed.frontmatter.get("aliases", [])
            if isinstance(aliases, list):
                for alias in aliases:
                    label_to_node[str(alias).strip().lower()] = node

        edges: list[Edge] = []

        # Build edges from wiki-links.
        parsed_files = [(md_file, self.parse_markdown_file(md_file)) for md_file in md_files]
        for md_file, parsed in parsed_files:
            src_node = label_to_node.get(parsed.title.lower())
            if src_node is None:
                continue
            for link in parsed.wiki_links:
                dst_node = label_to_node.get(link.target.lower())
                if dst_node is None:
                    continue  # dangling link — skip
                if dst_node.id == src_node.id:
                    continue
                edges.append(
                    Edge(
                        src=src_node.id,
                        dst=dst_node.id,
                        kind=EdgeKind.relates_to,
                        confidence=1.0,
                        provenance=[
                            Provenance(
                                document_id=str(md_file),
                                chunk_id=src_node.id,
                                char_start=0,
                                char_end=max(len(parsed.body), 0),
                                snippet=f"[[{link.target}]]",
                            )
                        ],
                        attributes={"alias": link.alias or ""},
                    )
                )

        meta = ExtractionMeta(
            model="obsidian-importer",
            prompt_id="obsidian:v1",
            provider="deterministic",
            method="deterministic",
        )
        return CogGraph(
            project_id=project_id,
            document_ids=[str(vault)],
            nodes=nodes,
            edges=edges,
            meta=meta,
        )


__all__ = [
    "ObsidianExporter",
    "ObsidianImporter",
    "ParsedMarkdown",
    "WikiLink",
    "dump_frontmatter",
    "parse_frontmatter",
    "parse_tags",
    "parse_wiki_links",
    "render_frontmatter_block",
]
