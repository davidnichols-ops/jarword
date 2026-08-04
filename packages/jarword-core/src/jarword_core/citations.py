"""Citation retrieval pipeline and bibliography export.

This module provides:
- ``Citation``: a Pydantic model for a single bibliographic record.
- ``CitationSearcher``: searches CrossRef, arXiv, and Semantic Scholar using
  only the standard library (``urllib.request``) — no external dependencies.
- ``CitationSuggestion``: pairs an unsupported claim with candidate citations
  for human approval (citations are never auto-inserted into the graph).
- ``find_unsupported_claims`` / ``suggest_citations``: graph analysis helpers
  that locate claim nodes lacking evidence edges and propose citations.
- ``export_bibtex`` / ``export_csl_json`` / ``export_formatted_references``:
  bibliography export in BibTeX, CSL-JSON, and human-readable styles.

All network calls are wrapped so that a failure (timeout, DNS, HTTP error,
malformed payload) returns an empty list rather than raising. The product is
local-first; citation search is an optional enrichment step.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from pydantic import BaseModel, Field, field_validator

from jarword_core.graph.models import CogGraph, EdgeKind, NodeKind

# ─── Models ────────────────────────────────────────────────────────────────


class Citation(BaseModel):
    """A single bibliographic record from a citation database."""

    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    source: str = ""  # journal, conference, or repository
    doi: str | None = None
    url: str | None = None
    abstract: str = ""
    relevance_score: float = 0.0
    source_db: str = "crossref"  # "crossref" | "arxiv" | "semantic_scholar"

    @field_validator("relevance_score")
    @classmethod
    def _clamp_relevance(cls, v: float) -> float:
        if v < 0.0:
            return 0.0
        if v > 1.0:
            return 1.0
        return v


class CitationSuggestion(BaseModel):
    """Citations proposed for a single unsupported claim.

    The user must approve these before anything is inserted into the graph.
    Nothing here mutates the CogGraph.
    """

    claim_node_id: str
    claim_text: str
    search_query: str
    citations: list[Citation] = Field(default_factory=list)
    approved: bool = False


# ─── HTTP helper ───────────────────────────────────────────────────────────

_USER_AGENT = "jarword/0.1 (mailto:research@jarword.local)"
_TIMEOUT_SECONDS = 10


def _http_get(url: str, *, headers: dict[str, str] | None = None) -> str | None:
    """Perform a GET request, returning the body as text or ``None`` on error."""
    req_headers = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as resp:  # noqa: S310
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


# ─── CitationSearcher ──────────────────────────────────────────────────────


class CitationSearcher:
    """Search CrossRef, arXiv, and Semantic Scholar for citations.

    Every method handles network/parse errors gracefully and returns an empty
    list on failure. Only ``urllib.request`` is used — no external deps.
    """

    CROSSREF_URL = "https://api.crossref.org/works"
    ARXIV_URL = "http://export.arxiv.org/api/query"
    S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"

    # ── CrossRef ────────────────────────────────────────────────────────

    def search_crossref(self, query: str, limit: int = 5) -> list[Citation]:
        params = urllib.parse.urlencode({"query": query, "rows": limit})
        body = _http_get(f"{self.CROSSREF_URL}?{params}")
        if not body:
            return []
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return []
        items = data.get("message", {}).get("items", [])
        citations: list[Citation] = []
        for item in items:
            try:
                title_list = item.get("title") or []
                title = title_list[0] if title_list else ""
                if not title:
                    continue
                authors = []
                for a in item.get("author", []) or []:
                    given = a.get("given", "")
                    family = a.get("family", "")
                    name = (f"{given} {family}").strip() or a.get("name", "")
                    if name:
                        authors.append(name)
                year = None
                date_parts = item.get("published-print", {}).get("date-parts") or \
                    item.get("published-online", {}).get("date-parts") or \
                    item.get("issued", {}).get("date-parts")
                if date_parts and date_parts[0] and date_parts[0][0]:
                    year = int(date_parts[0][0])
                source = item.get("container-title", [""])[0] if item.get("container-title") else ""
                doi = item.get("DOI")
                url = item.get("URL") or (f"https://doi.org/{doi}" if doi else None)
                abstract = item.get("abstract", "") or ""
                # CrossRef abstracts sometimes come wrapped in <jats:p> tags.
                abstract = re.sub(r"<[^>]+>", "", abstract).strip()
                citations.append(Citation(
                    id=item.get("DOI") or item.get("URL") or title,
                    title=title,
                    authors=authors,
                    year=year,
                    source=source,
                    doi=doi,
                    url=url,
                    abstract=abstract,
                    relevance_score=1.0 - (len(citations) * 0.1),
                    source_db="crossref",
                ))
            except Exception:
                continue
            if len(citations) >= limit:
                break
        return citations[:limit]

    # ── arXiv ───────────────────────────────────────────────────────────

    def search_arxiv(self, query: str, limit: int = 5) -> list[Citation]:
        search_query = f"all:{query}"
        params = urllib.parse.urlencode({
            "search_query": search_query,
            "start": 0,
            "max_results": limit,
        })
        body = _http_get(f"{self.ARXIV_URL}?{params}")
        if not body:
            return []
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            return []
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        citations: list[Citation] = []
        for entry in root.findall("atom:entry", ns):
            try:
                title_el = entry.find("atom:title", ns)
                title = (title_el.text or "").strip().replace("\n", " ") if title_el is not None else ""
                title = re.sub(r"\s+", " ", title)
                if not title:
                    continue
                authors: list[str] = []
                for author in entry.findall("atom:author", ns):
                    name_el = author.find("atom:name", ns)
                    if name_el is not None and name_el.text:
                        authors.append(name_el.text.strip())
                year: int | None = None
                published_el = entry.find("atom:published", ns)
                if published_el is not None and published_el.text:
                    m = re.match(r"(\d{4})", published_el.text)
                    if m:
                        year = int(m.group(1))
                id_el = entry.find("atom:id", ns)
                arxiv_id = (id_el.text.strip() if id_el is not None and id_el.text else "")
                # Extract the bare arXiv id from the URL.
                doi = None
                doi_el = entry.find("{http://arxiv.org/schemas/atom}doi")
                if doi_el is not None and doi_el.text:
                    doi = doi_el.text.strip()
                url = arxiv_id
                abstract_el = entry.find("atom:summary", ns)
                abstract = (abstract_el.text or "").strip().replace("\n", " ") if abstract_el is not None else ""
                abstract = re.sub(r"\s+", " ", abstract)
                citations.append(Citation(
                    id=arxiv_id or title,
                    title=title,
                    authors=authors,
                    year=year,
                    source="arXiv",
                    doi=doi,
                    url=url,
                    abstract=abstract,
                    relevance_score=1.0 - (len(citations) * 0.1),
                    source_db="arxiv",
                ))
            except Exception:
                continue
            if len(citations) >= limit:
                break
        return citations[:limit]

    # ── Semantic Scholar ────────────────────────────────────────────────

    def search_semantic_scholar(self, query: str, limit: int = 5) -> list[Citation]:
        fields = "title,authors,year,venue,externalIds,abstract,url"
        params = urllib.parse.urlencode({"query": query, "limit": limit, "fields": fields})
        body = _http_get(f"{self.S2_URL}?{params}")
        if not body:
            return []
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return []
        papers = data.get("data", []) or []
        citations: list[Citation] = []
        for paper in papers:
            try:
                title = paper.get("title", "") or ""
                if not title:
                    continue
                authors = [a.get("name", "") for a in paper.get("authors", []) or [] if a.get("name")]
                year = paper.get("year")
                if year is not None:
                    year = int(year)
                source = paper.get("venue", "") or ""
                ext = paper.get("externalIds", {}) or {}
                doi = ext.get("DOI")
                url = paper.get("url") or (f"https://doi.org/{doi}" if doi else None)
                abstract = paper.get("abstract", "") or ""
                paper_id = paper.get("paperId", "") or title
                citations.append(Citation(
                    id=paper_id,
                    title=title,
                    authors=authors,
                    year=year,
                    source=source,
                    doi=doi,
                    url=url,
                    abstract=abstract,
                    relevance_score=1.0 - (len(citations) * 0.1),
                    source_db="semantic_scholar",
                ))
            except Exception:
                continue
            if len(citations) >= limit:
                break
        return citations[:limit]

    # ── Merge ───────────────────────────────────────────────────────────

    def search_all(self, query: str, limit: int = 5) -> list[Citation]:
        """Search all three databases, merge, and deduplicate by DOI/title."""
        merged: list[Citation] = []
        seen_doi: set[str] = set()
        seen_title: set[str] = set()

        for results in (
            self.search_crossref(query, limit),
            self.search_arxiv(query, limit),
            self.search_semantic_scholar(query, limit),
        ):
            for cite in results:
                key_doi = cite.doi.lower().strip() if cite.doi else ""
                key_title = re.sub(r"[^a-z0-9]+", " ", cite.title.lower()).strip() if cite.title else ""
                if key_doi and key_doi in seen_doi:
                    continue
                if key_title and key_title in seen_title:
                    continue
                if key_doi:
                    seen_doi.add(key_doi)
                if key_title:
                    seen_title.add(key_title)
                merged.append(cite)

        # Re-rank by relevance score (already set per-source) then cap.
        merged.sort(key=lambda c: c.relevance_score, reverse=True)
        return merged[:limit]


# ─── Graph analysis ────────────────────────────────────────────────────────


def find_unsupported_claims(graph: CogGraph) -> list[dict]:
    """Find claim nodes that have no evidence edges.

    A claim is "unsupported" if no edge of kind ``supports``, ``contradicts``,
    or ``derives_from`` connects it to an ``evidence`` node (in either
    direction). Returns a list of ``{node_id, label, content}`` dicts.
    """
    evidence_kinds = {EdgeKind.supports, EdgeKind.contradicts, EdgeKind.derives_from}
    # Map node id -> set of neighbor ids via evidence-kind edges.
    supported: set[str] = set()
    for edge in graph.edges:
        if edge.kind not in evidence_kinds:
            continue
        src_node = graph.node_by_id(edge.src)
        dst_node = graph.node_by_id(edge.dst)
        # An evidence edge connects a claim to an evidence node.
        if src_node and src_node.kind == NodeKind.evidence:
            supported.add(edge.dst)
        if dst_node and dst_node.kind == NodeKind.evidence:
            supported.add(edge.src)

    unsupported: list[dict] = []
    for node in graph.nodes:
        if node.kind != NodeKind.claim:
            continue
        if node.id in supported:
            continue
        unsupported.append({
            "node_id": node.id,
            "label": node.label,
            "content": node.content,
        })
    return unsupported


def _query_from_claim(content: str, label: str) -> str:
    """Build a search query from a claim's content (or label)."""
    text = (content or label or "").strip()
    if not text:
        return ""
    # Take the first sentence to keep queries focused.
    first_sentence = re.split(r"[.!?]\s+", text)[0].strip()
    # Drop leading discourse markers.
    first_sentence = re.sub(
        r"^(this|the|it|we|our|these|those)\s+(claim|paper|study|work|approach)\s+(shows|demonstrates|argues|claims|proposes|suggests)\s+that\s+",
        "",
        first_sentence,
        flags=re.IGNORECASE,
    )
    return first_sentence.strip() or text[:120]


def suggest_citations(
    graph: CogGraph,
    limit_per_claim: int = 3,
    searcher: CitationSearcher | None = None,
) -> list[CitationSuggestion]:
    """Find unsupported claims and propose citations for each.

    Citations are NOT auto-inserted into the graph — the user must approve
    each ``CitationSuggestion`` before any patch is created.
    """
    if searcher is None:
        searcher = CitationSearcher()
    suggestions: list[CitationSuggestion] = []
    for claim in find_unsupported_claims(graph):
        query = _query_from_claim(claim["content"], claim["label"])
        if not query:
            continue
        citations = searcher.search_all(query, limit=limit_per_claim)
        suggestions.append(CitationSuggestion(
            claim_node_id=claim["node_id"],
            claim_text=claim["content"] or claim["label"],
            search_query=query,
            citations=citations,
        ))
    return suggestions


# ─── Bibliography export ───────────────────────────────────────────────────


def _bibtex_key(cite: Citation, index: int) -> str:
    first_author = cite.authors[0].split()[-1].lower() if cite.authors else "anon"
    first_author = re.sub(r"[^a-z]", "", first_author) or "anon"
    year = cite.year if cite.year else "nd"
    title_word = re.sub(r"[^a-z0-9]+", "", (cite.title.split()[:1] or ["ref"])[0].lower()) or "ref"
    return f"{first_author}{year}{title_word}{index}"


def _bibtex_escape(value: str) -> str:
    return value.replace("\\", "\\textbackslash{}").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_").replace("#", "\\#").replace("{", "\\{").replace("}", "\\}")


def export_bibtex(citations: list[Citation]) -> str:
    """Render citations as a BibTeX string."""
    if not citations:
        return ""
    entries: list[str] = []
    for i, cite in enumerate(citations):
        key = _bibtex_key(cite, i)
        authors = " and ".join(cite.authors) if cite.authors else ""
        lines = [f"@article{{{key},"]
        if authors:
            lines.append(f"  author = {{{_bibtex_escape(authors)}}},")
        lines.append(f"  title = {{{_bibtex_escape(cite.title)}}},")
        if cite.year is not None:
            lines.append(f"  year = {{{cite.year}}},")
        if cite.source:
            lines.append(f"  journal = {{{_bibtex_escape(cite.source)}}},")
        if cite.doi:
            lines.append(f"  doi = {{{cite.doi}}},")
        if cite.url:
            lines.append(f"  url = {{{cite.url}}},")
        if cite.abstract:
            # Keep abstract on one line, escape braces.
            abstract = cite.abstract.replace("{", "").replace("}", "").replace("\n", " ")
            abstract = re.sub(r"\s+", " ", abstract).strip()
            if len(abstract) > 500:
                abstract = abstract[:497] + "..."
            lines.append(f"  abstract = {{{abstract}}},")
        # Remove trailing comma on the last field line.
        if lines[-1].endswith(","):
            lines[-1] = lines[-1][:-1]
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries) + "\n"


def export_csl_json(citations: list[Citation]) -> str:
    """Render citations as a CSL-JSON string."""
    items: list[dict[str, Any]] = []
    for cite in citations:
        item: dict[str, Any] = {
            "id": cite.id,
            "type": "article-journal",
            "title": cite.title,
        }
        if cite.authors:
            item["author"] = [{"family": a.rsplit(" ", 1)[-1], "given": a.rsplit(" ", 1)[0]} if " " in a else {"literal": a} for a in cite.authors]
        if cite.year is not None:
            item["issued"] = {"date-parts": [[cite.year]]}
        if cite.source:
            item["container-title"] = cite.source
        if cite.doi:
            item["DOI"] = cite.doi
        if cite.url:
            item["URL"] = cite.url
        if cite.abstract:
            item["abstract"] = cite.abstract
        items.append(item)
    return json.dumps(items, indent=2, ensure_ascii=False)


def _format_authors_apa(authors: list[str]) -> str:
    if not authors:
        return ""
    formatted: list[str] = []
    for a in authors:
        parts = a.strip().split()
        if len(parts) == 1:
            formatted.append(parts[0])
            continue
        family = parts[-1]
        given = parts[:-1]
        initials = " ".join(f"{g[0]}." for g in given if g)
        formatted.append(f"{family}, {initials}" if initials else family)
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) == 2:
        return f"{formatted[0]}, & {formatted[1]}"
    return ", ".join(formatted[:-1]) + f", & {formatted[-1]}"


def export_formatted_references(citations: list[Citation], style: str = "apa") -> str:
    """Render citations as human-readable formatted references.

    Currently supports the ``apa`` style (default). Unknown styles fall back
    to APA formatting.
    """
    style = (style or "apa").lower()
    lines: list[str] = []
    for cite in citations:
        authors = _format_authors_apa(cite.authors)
        year = str(cite.year) if cite.year is not None else "n.d."
        parts: list[str] = []
        if authors:
            parts.append(authors)
        parts.append(f"({year})")
        parts.append(f"{cite.title}.")
        if cite.source:
            parts.append(f"*{cite.source}*")
        if cite.doi:
            parts.append(f"https://doi.org/{cite.doi}")
        elif cite.url:
            parts.append(cite.url)
        lines.append(" ".join(p for p in parts if p))
    return "\n\n".join(lines) + ("\n" if lines else "")


__all__ = [
    "Citation",
    "CitationSuggestion",
    "CitationSearcher",
    "find_unsupported_claims",
    "suggest_citations",
    "export_bibtex",
    "export_csl_json",
    "export_formatted_references",
]
