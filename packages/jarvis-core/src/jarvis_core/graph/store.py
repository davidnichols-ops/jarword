"""SQLite persistence for CogGraphs, documents, and patch history.

One SQLite file per project. SQLite is the source of truth; NetworkX is a
computational view rebuilt from here. Uses FTS5 for full-text search over
node labels, content, and provenance snippets.

No Neo4j. No cloud. No separate vector DB (sqlite-vec deferred to Phase 7).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from jarvis_core.events import Event, EventKind
from jarvis_core.graph.models import (
    CogGraph,
    Edge,
    ExtractionMeta,
    Node,
    PatchRecord,
    Provenance,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    metadata TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    format TEXT NOT NULL,
    content TEXT NOT NULL,
    chunks TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS graphs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    parent_id TEXT,
    document_ids TEXT NOT NULL,
    meta TEXT NOT NULL,
    created_at TEXT NOT NULL,
    is_head INTEGER DEFAULT 0,
    FOREIGN KEY (project_id) REFERENCES projects(id)
);

CREATE TABLE IF NOT EXISTS nodes (
    id TEXT NOT NULL,
    graph_id TEXT NOT NULL,
    label TEXT NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    confidence REAL NOT NULL,
    attributes TEXT NOT NULL,
    provenance TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    epistemic_state TEXT NOT NULL DEFAULT 'observed',
    valid_from TEXT,
    valid_until TEXT,
    superseded_by TEXT,
    PRIMARY KEY (id, graph_id),
    FOREIGN KEY (graph_id) REFERENCES graphs(id)
);

CREATE TABLE IF NOT EXISTS edges (
    id TEXT NOT NULL,
    graph_id TEXT NOT NULL,
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    kind TEXT NOT NULL,
    confidence REAL NOT NULL,
    attributes TEXT NOT NULL,
    provenance TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (id, graph_id),
    FOREIGN KEY (graph_id) REFERENCES graphs(id)
);

CREATE TABLE IF NOT EXISTS patches (
    patch_id TEXT PRIMARY KEY,
    base_id TEXT NOT NULL,
    resulting_graph_id TEXT,
    author TEXT NOT NULL,
    intent TEXT NOT NULL,
    reason TEXT NOT NULL,
    verification TEXT NOT NULL,
    patch_json TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    accepted INTEGER NOT NULL,
    rejection_reason TEXT DEFAULT '',
    FOREIGN KEY (base_id) REFERENCES graphs(id)
);

-- FTS5 for full-text search over nodes
CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    node_id, label, content, provenance_snippets
);

-- FTS5 for documents
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    document_id, filename, content
);

-- Event log (iteration 2: durable memory of what happened)
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    at TEXT NOT NULL,
    caused_by TEXT,
    project_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_events_correlation ON events(correlation_id);
CREATE INDEX IF NOT EXISTS idx_events_at ON events(at);
"""


class GraphStore:
    """SQLite-backed store for a Jarvis Word project."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._connect()

    def _connect(self) -> None:
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._connect()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> GraphStore:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    # ── Projects ─────────────────────────────────────────────────────

    def create_project(self, project_id: str, name: str, path: str, metadata: dict | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO projects (id, name, path, created_at, metadata) VALUES (?, ?, ?, ?, ?)",
            (project_id, name, path, _now(), json.dumps(metadata or {})),
        )
        self.conn.commit()

    def get_project(self, project_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_projects(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    # ── Documents ────────────────────────────────────────────────────

    def save_document(self, doc_id: str, project_id: str, filename: str, fmt: str,
                      content: str, chunks: list[dict]) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO documents (id, project_id, filename, format, content, chunks, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (doc_id, project_id, filename, fmt, content, json.dumps(chunks), _now()),
        )
        # Index in FTS
        self.conn.execute(
            "INSERT INTO documents_fts (document_id, filename, content) VALUES (?, ?, ?)",
            (doc_id, filename, content),
        )
        self.conn.commit()

    def get_document(self, doc_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["chunks"] = json.loads(d["chunks"])
        return d

    def list_documents(self, project_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, project_id, filename, format, created_at FROM documents WHERE project_id = ? ORDER BY created_at",
            (project_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Graphs ───────────────────────────────────────────────────────

    def save_graph(self, graph: CogGraph, is_head: bool = True) -> None:
        """Persist a CogGraph and all its nodes/edges."""
        c = self.conn
        if is_head:
            c.execute("UPDATE graphs SET is_head = 0 WHERE project_id = ?", (graph.project_id,))

        c.execute(
            "INSERT OR REPLACE INTO graphs (id, project_id, parent_id, document_ids, meta, created_at, is_head) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                graph.id,
                graph.project_id,
                graph.parent_id,
                json.dumps(graph.document_ids),
                graph.meta.model_dump_json(),
                graph.created_at,
                1 if is_head else 0,
            ),
        )

        # Clear old nodes/edges for this graph (in case of re-save)
        c.execute("DELETE FROM nodes WHERE graph_id = ?", (graph.id,))
        c.execute("DELETE FROM edges WHERE graph_id = ?", (graph.id,))

        for node in graph.nodes:
            c.execute(
                "INSERT INTO nodes (id, graph_id, label, kind, content, confidence, attributes, provenance, created_at, updated_at, epistemic_state, valid_from, valid_until, superseded_by) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    node.id, graph.id, node.label, node.kind.value, node.content,
                    node.confidence, json.dumps(node.attributes),
                    json.dumps([p.model_dump() for p in node.provenance]),
                    node.created_at, node.updated_at,
                    node.epistemic_state.value,
                    node.valid_from, node.valid_until, node.superseded_by,
                ),
            )
            # FTS index
            snippets = " ".join(p.snippet for p in node.provenance)
            c.execute(
                "INSERT INTO nodes_fts (node_id, label, content, provenance_snippets) VALUES (?, ?, ?, ?)",
                (node.id, node.label, node.content, snippets),
            )

        for edge in graph.edges:
            c.execute(
                "INSERT INTO edges (id, graph_id, src, dst, kind, confidence, attributes, provenance, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    edge.id, graph.id, edge.src, edge.dst, edge.kind.value,
                    edge.confidence, json.dumps(edge.attributes),
                    json.dumps([p.model_dump() for p in edge.provenance]),
                    edge.created_at, edge.updated_at,
                ),
            )
        c.commit()

    def save_graph_batched(self, graph: CogGraph, is_head: bool = True,
                           batch_size: int = 500) -> None:
        """Persist a CogGraph using batched executemany for large graphs.

        This is significantly faster than save_graph for graphs with
        thousands of nodes/edges because it uses executemany instead of
        individual execute calls, and commits in batches.
        """
        c = self.conn
        if is_head:
            c.execute("UPDATE graphs SET is_head = 0 WHERE project_id = ?", (graph.project_id,))

        c.execute(
            "INSERT OR REPLACE INTO graphs (id, project_id, parent_id, document_ids, meta, created_at, is_head) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                graph.id,
                graph.project_id,
                graph.parent_id,
                json.dumps(graph.document_ids),
                graph.meta.model_dump_json(),
                graph.created_at,
                1 if is_head else 0,
            ),
        )

        # Clear old nodes/edges for this graph
        # Delete FTS first (it references node IDs), then nodes and edges
        c.execute("DELETE FROM nodes_fts", ())
        c.execute("DELETE FROM nodes WHERE graph_id = ?", (graph.id,))
        c.execute("DELETE FROM edges WHERE graph_id = ?", (graph.id,))
        c.commit()

        # Batch insert nodes
        node_sql = (
            "INSERT INTO nodes (id, graph_id, label, kind, content, confidence, "
            "attributes, provenance, created_at, updated_at, epistemic_state, "
            "valid_from, valid_until, superseded_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )
        fts_sql = (
            "INSERT INTO nodes_fts (node_id, label, content, provenance_snippets) "
            "VALUES (?, ?, ?, ?)"
        )

        for i in range(0, len(graph.nodes), batch_size):
            batch = graph.nodes[i:i + batch_size]
            node_params = [
                (
                    n.id, graph.id, n.label, n.kind.value, n.content,
                    n.confidence, json.dumps(n.attributes),
                    json.dumps([p.model_dump() for p in n.provenance]),
                    n.created_at, n.updated_at,
                    n.epistemic_state.value,
                    n.valid_from, n.valid_until, n.superseded_by,
                )
                for n in batch
            ]
            c.executemany(node_sql, node_params)

            fts_params = [
                (n.id, n.label, n.content, " ".join(p.snippet for p in n.provenance))
                for n in batch
            ]
            c.executemany(fts_sql, fts_params)
            c.commit()

        # Batch insert edges
        edge_sql = (
            "INSERT INTO edges (id, graph_id, src, dst, kind, confidence, "
            "attributes, provenance, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        )

        for i in range(0, len(graph.edges), batch_size):
            batch = graph.edges[i:i + batch_size]
            edge_params = [
                (
                    e.id, graph.id, e.src, e.dst, e.kind.value,
                    e.confidence, json.dumps(e.attributes),
                    json.dumps([p.model_dump() for p in e.provenance]),
                    e.created_at, e.updated_at,
                )
                for e in batch
            ]
            c.executemany(edge_sql, edge_params)
            c.commit()

    def load_graph(self, graph_id: str) -> CogGraph | None:
        row = self.conn.execute("SELECT * FROM graphs WHERE id = ?", (graph_id,)).fetchone()
        if not row:
            return None
        return self._load_graph_from_row(row)

    def load_head_graph(self, project_id: str) -> CogGraph | None:
        row = self.conn.execute(
            "SELECT * FROM graphs WHERE project_id = ? AND is_head = 1 ORDER BY created_at DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        if not row:
            return None
        return self._load_graph_from_row(row)

    def _load_graph_from_row(self, row: sqlite3.Row) -> CogGraph:
        meta = ExtractionMeta.model_validate_json(row["meta"])
        document_ids = json.loads(row["document_ids"])

        node_rows = self.conn.execute("SELECT * FROM nodes WHERE graph_id = ?", (row["id"],)).fetchall()
        nodes = []
        for nr in node_rows:
            nodes.append(self._row_to_node(nr))

        edge_rows = self.conn.execute("SELECT * FROM edges WHERE graph_id = ?", (row["id"],)).fetchall()
        edges = []
        for er in edge_rows:
            edges.append(Edge(
                id=er["id"],
                src=er["src"],
                dst=er["dst"],
                kind=er["kind"],
                confidence=er["confidence"],
                attributes=json.loads(er["attributes"]),
                provenance=[Provenance.model_validate(p) for p in json.loads(er["provenance"])],
                created_at=er["created_at"],
                updated_at=er["updated_at"],
            ))

        return CogGraph(
            id=row["id"],
            project_id=row["project_id"],
            parent_id=row["parent_id"],
            document_ids=document_ids,
            nodes=nodes,
            edges=edges,
            meta=meta,
            created_at=row["created_at"],
        )

    def list_graphs(self, project_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, project_id, parent_id, created_at, is_head FROM graphs WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Queries ──────────────────────────────────────────────────────

    def query_nodes(self, graph_id: str, kind: str | None = None,
                    label_contains: str | None = None, min_confidence: float = 0.0) -> list[Node]:
        sql = "SELECT * FROM nodes WHERE graph_id = ? AND confidence >= ?"
        params: list[Any] = [graph_id, min_confidence]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if label_contains:
            sql += " AND label LIKE ?"
            params.append(f"%{label_contains}%")
        rows = self.conn.execute(sql, params).fetchall()
        return [self._row_to_node(r) for r in rows]

    def search_nodes(self, query: str) -> list[dict]:
        """Full-text search over node labels, content, and provenance snippets."""
        rows = self.conn.execute(
            "SELECT node_id, label, content FROM nodes_fts WHERE nodes_fts MATCH ? ORDER BY rank",
            (query,),
        ).fetchall()
        return [dict(r) for r in rows]

    def search_documents(self, query: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT document_id, filename FROM documents_fts WHERE documents_fts MATCH ? ORDER BY rank",
            (query,),
        ).fetchall()
        return [dict(r) for r in rows]

    def _row_to_node(self, row: sqlite3.Row) -> Node:
        # Handle both old (no epistemic columns) and new schemas gracefully
        try:
            epistemic_state = row["epistemic_state"]
        except (KeyError, IndexError):
            epistemic_state = "observed"
        try:
            valid_from = row["valid_from"]
        except (KeyError, IndexError):
            valid_from = None
        try:
            valid_until = row["valid_until"]
        except (KeyError, IndexError):
            valid_until = None
        try:
            superseded_by = row["superseded_by"]
        except (KeyError, IndexError):
            superseded_by = None

        return Node(
            id=row["id"],
            label=row["label"],
            kind=row["kind"],
            content=row["content"],
            confidence=row["confidence"],
            attributes=json.loads(row["attributes"]),
            provenance=[Provenance.model_validate(p) for p in json.loads(row["provenance"])],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            epistemic_state=epistemic_state,
            valid_from=valid_from,
            valid_until=valid_until,
            superseded_by=superseded_by,
        )

    # ── Patches ──────────────────────────────────────────────────────

    def save_patch_record(self, record: PatchRecord) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO patches (patch_id, base_id, resulting_graph_id, author, intent, reason, verification, patch_json, applied_at, accepted, rejection_reason) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.patch.patch_id,
                record.patch.base_id,
                record.resulting_graph_id,
                record.patch.author,
                record.patch.intent,
                record.patch.reason,
                record.patch.verification,
                record.patch.model_dump_json(),
                record.applied_at,
                1 if record.accepted else 0,
                record.rejection_reason,
            ),
        )
        self.conn.commit()

    def list_patches(self, project_id: str) -> list[dict]:
        rows = self.conn.execute(
            """SELECT p.* FROM patches p
               JOIN graphs g ON p.base_id = g.id
               WHERE g.project_id = ?
               ORDER BY p.applied_at DESC""",
            (project_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_patch_history(self, graph_id: str) -> list[dict]:
        """Get the chain of patches that led to this graph (via parent_id chain)."""
        history = []
        current = graph_id
        while current:
            rows = self.conn.execute(
                "SELECT * FROM patches WHERE resulting_graph_id = ? ORDER BY applied_at DESC LIMIT 1",
                (current,),
            ).fetchall()
            if not rows:
                break
            for r in rows:
                history.append(dict(r))
                current = dict(r)["base_id"]
        return list(reversed(history))

    # ── Events (iteration 2: durable event log) ─────────────────────

    def save_event(self, event: Event, project_id: str | None = None) -> int:
        """Persist an event to the durable event log. Returns the row id."""
        c = self.conn
        cursor = c.execute(
            "INSERT INTO events (correlation_id, kind, payload, at, caused_by, project_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                event.correlation_id,
                event.kind.value,
                json.dumps(event.payload),
                event.at,
                event.caused_by,
                project_id,
            ),
        )
        c.commit()
        return cursor.lastrowid or 0

    def load_events(self, kind: str | None = None, limit: int = 100,
                    offset: int = 0, project_id: str | None = None) -> list[dict]:
        """Load events from the durable log, optionally filtered by kind.

        Returns events in chronological order (oldest first).
        Pagination is chronological: offset=0 gets the oldest events.
        """
        sql = "SELECT * FROM events"
        params: list[Any] = []
        conditions = []
        if kind:
            conditions.append("kind = ?")
            params.append(kind)
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY id ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        rows = self.conn.execute(sql, params).fetchall()
        results = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d["payload"])
            results.append(d)
        return results  # chronological order (oldest first)

    def event_count(self, kind: str | None = None) -> int:
        """Count events, optionally filtered by kind."""
        if kind:
            row = self.conn.execute("SELECT COUNT(*) FROM events WHERE kind = ?", (kind,)).fetchone()
        else:
            row = self.conn.execute("SELECT COUNT(*) FROM events").fetchone()
        return row[0] if row else 0

    def event_chain(self, correlation_id: str) -> list[dict]:
        """Get the causal chain of events starting from a correlation_id.

        Follows caused_by links backward to find the root cause.
        """
        chain = []
        current_corr = correlation_id
        visited = set()
        while current_corr and current_corr not in visited:
            visited.add(current_corr)
            row = self.conn.execute(
                "SELECT * FROM events WHERE correlation_id = ? ORDER BY id DESC LIMIT 1",
                (current_corr,),
            ).fetchone()
            if not row:
                break
            d = dict(row)
            d["payload"] = json.loads(d["payload"])
            chain.append(d)
            current_corr = d.get("caused_by")
        return list(reversed(chain))  # root cause first


def _now() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat()
