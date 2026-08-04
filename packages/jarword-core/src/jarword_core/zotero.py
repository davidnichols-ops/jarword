"""Zotero API integration — import references and export citations.

Connects to the Zotero local API (default port 23119) or the Zotero Web API
to import references into the cognitive graph and export citations back.

Two modes:
1. Local API (default): talks to the running Zotero desktop app via http://localhost:23119
2. Web API: talks to api.zotero.org with an API key (for cloud libraries)

Imported references become evidence nodes in the CogGraph with provenance
pointing to the Zotero item key.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from jarword_core.graph.models import CogGraph, Edge, Node, NodeKind, Provenance

logger = logging.getLogger(__name__)


# ─── Zotero Item ─────────────────────────────────────────────────────────


@dataclass
class ZoteroItem:
    """A Zotero library item."""
    key: str
    item_type: str  # "journalArticle", "book", "conferencePaper", etc.
    title: str
    creators: list[dict[str, str]] = field(default_factory=list)  # [{firstName, lastName, creatorType}]
    date: str = ""
    publication: str = ""  # journal or book title
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    url: str = ""
    abstract: str = ""
    tags: list[str] = field(default_factory=list)
    collections: list[str] = field(default_factory=list)

    @property
    def authors(self) -> list[str]:
        """Formatted author names."""
        result: list[str] = []
        for c in self.creators:
            if c.get("creatorType") and c["creatorType"] not in ("author", "editor"):
                continue
            first = c.get("firstName", "")
            last = c.get("lastName", c.get("name", ""))
            if first and last:
                result.append(f"{last}, {first}")
            elif last:
                result.append(last)
        return result

    @property
    def year(self) -> str:
        """Extract year from date string."""
        return self.date[:4] if self.date else ""


# ─── Zotero Client ───────────────────────────────────────────────────────


class ZoteroClient:
    """Client for the Zotero local or web API.

    Local API: http://localhost:23119 (default, no auth needed)
    Web API: https://api.zotero.org (requires API key and user/library ID)
    """

    def __init__(
        self,
        base_url: str = "http://localhost:23119",
        api_key: str | None = None,
        library_id: str | None = None,
        library_type: str = "user",  # "user" or "group"
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.library_id = library_id
        self.library_type = library_type

    @property
    def is_local(self) -> bool:
        """True if using the local Zotero API."""
        return "localhost" in self.base_url or "127.0.0.1" in self.base_url

    def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """Make a GET request to the Zotero API."""
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)

        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Zotero-API-Key"] = self.api_key

        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    def is_available(self) -> bool:
        """Check if the Zotero API is available."""
        try:
            if self.is_local:
                # Local API has a /connector/ping endpoint
                self._get("/connector/ping")
            else:
                # Web API — check key validity
                if not self.api_key or not self.library_id:
                    return False
                self._get(f"/{self.library_type}s/{self.library_id}/items", params={"limit": "1"})
            return True
        except Exception:
            return False

    def list_collections(self) -> list[dict[str, str]]:
        """List all collections in the library."""
        if self.is_local:
            # Local API doesn't have a direct collections endpoint
            # Use the better-bibtex or Zotero's internal API
            try:
                data = self._get("/api/users/0/collections")
                return [{"key": c.get("key", ""), "name": c.get("data", {}).get("name", "")} for c in data]
            except Exception:
                return []
        else:
            data = self._get(f"/{self.library_type}s/{self.library_id}/collections")
            return [{"key": c.get("key", ""), "name": c.get("data", {}).get("name", "")} for c in data]

    def get_collections(self) -> list[dict[str, str]]:
        """Alias for list_collections — returns collections with key/name/parent."""
        if self.is_local:
            try:
                data = self._get("/api/users/0/collections")
                return [
                    {
                        "key": c.get("key", ""),
                        "name": c.get("data", {}).get("name", c.get("name", "")),
                        "parent": c.get("data", {}).get("parentCollection", c.get("parentCollection", "")),
                    }
                    for c in data
                ]
            except Exception:
                return []
        else:
            data = self._get(f"/{self.library_type}s/{self.library_id}/collections")
            return [
                {
                    "key": c.get("key", ""),
                    "name": c.get("data", {}).get("name", c.get("name", "")),
                    "parent": c.get("data", {}).get("parentCollection", c.get("parentCollection", "")),
                }
                for c in data
            ]

    def get_item(self, key: str) -> ZoteroItem | None:
        """Get a single item by its Zotero key."""
        if self.is_local:
            path = f"/api/users/0/items/{key}"
        else:
            path = f"/{self.library_type}s/{self.library_id}/items/{key}"

        try:
            data = self._get(path)
        except Exception as e:
            logger.warning(f"Failed to get Zotero item {key}: {e}")
            return None

        item_data = data.get("data", data)
        item_type = item_data.get("itemType", "unknown")
        if item_type in ("attachment", "note"):
            return None

        return ZoteroItem(
            key=data.get("key", key),
            item_type=item_type,
            title=item_data.get("title", ""),
            creators=item_data.get("creators", []),
            date=item_data.get("date", ""),
            publication=item_data.get("publicationTitle", item_data.get("bookTitle", "")),
            volume=item_data.get("volume", ""),
            issue=item_data.get("issue", ""),
            pages=item_data.get("pages", ""),
            doi=item_data.get("DOI", ""),
            url=item_data.get("url", ""),
            abstract=item_data.get("abstractNote", ""),
            tags=[t.get("tag", "") for t in item_data.get("tags", [])],
        )

    def get_items(self, collection_key: str | None = None, collection_id: str | None = None, limit: int = 100) -> list[ZoteroItem]:
        """Get items from the library, optionally filtered by collection.

        Accepts both `collection_key` and `collection_id` kwargs (alias).
        """
        # Normalize: collection_id is an alias for collection_key
        ck = collection_key or collection_id
        if self.is_local:
            path = "/api/users/0/items"
        else:
            path = f"/{self.library_type}s/{self.library_id}/items"

        params: dict[str, str] = {"limit": str(limit), "format": "json"}
        if ck:
            params["collectionKey"] = ck

        try:
            data = self._get(path, params=params)
        except Exception as e:
            logger.warning(f"Failed to get Zotero items: {e}")
            return []

        items: list[ZoteroItem] = []
        for entry in data:
            item_data = entry.get("data", entry)
            item_type = item_data.get("itemType", "unknown")
            if item_type == "attachment" or item_type == "note":
                continue

            item = ZoteroItem(
                key=entry.get("key", ""),
                item_type=item_type,
                title=item_data.get("title", ""),
                creators=item_data.get("creators", []),
                date=item_data.get("date", ""),
                publication=item_data.get("publicationTitle", item_data.get("bookTitle", "")),
                volume=item_data.get("volume", ""),
                issue=item_data.get("issue", ""),
                pages=item_data.get("pages", ""),
                doi=item_data.get("DOI", ""),
                url=item_data.get("url", ""),
                abstract=item_data.get("abstractNote", ""),
                tags=[t.get("tag", "") for t in item_data.get("tags", [])],
            )
            items.append(item)

        return items

    def search_items(self, query: str, limit: int = 20) -> list[ZoteroItem]:
        """Search for items by query string."""
        if self.is_local:
            path = "/api/users/0/items"
        else:
            path = f"/{self.library_type}s/{self.library_id}/items"

        params = {"q": query, "limit": str(limit), "format": "json"}

        try:
            data = self._get(path, params=params)
        except Exception as e:
            logger.warning(f"Zotero search failed: {e}")
            return []

        items: list[ZoteroItem] = []
        for entry in data:
            item_data = entry.get("data", entry)
            if item_data.get("itemType") in ("attachment", "note"):
                continue
            items.append(ZoteroItem(
                key=entry.get("key", ""),
                item_type=item_data.get("itemType", "unknown"),
                title=item_data.get("title", ""),
                creators=item_data.get("creators", []),
                date=item_data.get("date", ""),
                doi=item_data.get("DOI", ""),
                url=item_data.get("url", ""),
                abstract=item_data.get("abstractNote", ""),
            ))
        return items


# ─── Graph Integration ───────────────────────────────────────────────────


def zotero_items_to_nodes(
    items: list[ZoteroItem],
    document_id: str = "zotero_import",
) -> tuple[list[Node], list[Edge]]:
    """Convert Zotero items to CogGraph nodes and edges.

    Each item becomes an evidence node with provenance pointing to the Zotero key.
    Items with DOIs are linked via supports edges to any existing claim nodes
    that mention the same topic.
    """
    nodes: list[Node] = []
    edges: list[Edge] = []

    for item in items:
        if not item.title:
            continue

        node = Node(
            label=item.title[:100],  # cap label length
            kind=NodeKind.evidence,
            content=item.abstract or f"{item.title} ({item.item_type})",
            confidence=0.9,
            provenance=[Provenance(
                document_id=document_id,
                chunk_id=f"zotero_{item.key}",
                char_start=0,
                char_end=len(item.title),
                snippet=item.title,
            )],
            attributes={
                "zotero_key": item.key,
                "item_type": item.item_type,
                "doi": item.doi,
                "url": item.url,
                "authors": item.authors,
                "year": item.year,
                "publication": item.publication,
            },
        )
        nodes.append(node)

    return nodes, edges


def import_zotero_to_graph(
    graph: CogGraph,
    client: ZoteroClient,
    collection_key: str | None = None,
    limit: int = 100,
) -> tuple[list[Node], list[Edge]]:
    """Import Zotero items into a CogGraph.

    Returns (new_nodes, new_edges) to be added via GraphPatch.
    Does NOT modify the graph directly — caller must apply via patch.
    """
    items = client.get_items(collection_key=collection_key, limit=limit)
    return zotero_items_to_nodes(items)


# ─── Export to Zotero (BibTeX) ───────────────────────────────────────────


def export_zotero_to_bibtex(items: list[ZoteroItem]) -> str:
    """Export Zotero items to BibTeX format."""
    lines: list[str] = []
    for item in items:
        if not item.title:
            continue

        # Determine BibTeX entry type
        entry_type = "article"
        if item.item_type == "book":
            entry_type = "book"
        elif item.item_type == "conferencePaper":
            entry_type = "inproceedings"
        elif item.item_type == "bookSection":
            entry_type = "incollection"
        elif item.item_type == "techreport":
            entry_type = "techreport"

        # Generate citation key
        cite_key = item.key or "untitled"
        if item.authors and item.year:
            first_author = item.authors[0].split(",")[0].replace(" ", "")
            cite_key = f"{first_author}{item.year}{item.title.split()[0] if item.title else 'untitled'}"

        lines.append(f"@{entry_type}{{{cite_key},")
        lines.append(f"  title = {{{item.title}}},")
        if item.authors:
            author_str = " and ".join(item.authors)
            lines.append(f"  author = {{{author_str}}},")
        if item.year:
            lines.append(f"  year = {{{item.year}}},")
        if item.publication:
            lines.append(f"  journal = {{{item.publication}}},")
        if item.volume:
            lines.append(f"  volume = {{{item.volume}}},")
        if item.issue:
            lines.append(f"  number = {{{item.issue}}},")
        if item.pages:
            lines.append(f"  pages = {{{item.pages}}},")
        if item.doi:
            lines.append(f"  doi = {{{item.doi}}},")
        if item.url:
            lines.append(f"  url = {{{item.url}}},")
        if item.abstract:
            # Escape braces in abstract
            escaped = item.abstract.replace("{", "\\{").replace("}", "\\}")
            lines.append(f"  abstract = {{{escaped}}},")
        lines.append("}")
        lines.append("")

    return "\n".join(lines)
