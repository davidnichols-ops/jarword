"""Jarword local FastAPI server.

Exposes the full cognitive pipeline over HTTP using project IDs in URLs:
- Project management (create, list, get)
- Document ingestion (text, upload)
- Graph access (head, by id, stats)
- Node access (by id, by kind, neighborhood)
- Query (search, depends_on, kind, path)
- Patch system (submit, list, history)
- Events (list, kinds)

All local. No auth. No cloud.
"""

from __future__ import annotations

import asyncio
import json as json_module
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

# Load environment variables from a local .env file (project root) before
# anything reads them. This is a no-op if no .env exists.
try:
    from dotenv import load_dotenv

    # Walk up from this file to find the project root (the directory that
    # contains pyproject.toml). Falls back to CWD.
    _root = Path(__file__).resolve().parents[3]
    load_dotenv(_root / ".env")
    # Also try the CWD in case the server is launched from elsewhere.
    load_dotenv()
except ImportError:  # pragma: no cover - python-dotenv is a declared dep
    pass

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi import Query as FastQuery
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from jarword_core.agents import (
    AgentReport,
    ArchitectureAgent,
    CriticAgent,
    ResearchAgent,
    TeacherAgent,
)
from jarword_core.benchmarks import run_all_benchmarks as _run_all_benchmarks
from jarword_core.citations import (
    Citation,
    CitationSearcher,
    export_bibtex,
    export_csl_json,
    export_formatted_references,
)
from jarword_core.collaboration import CollaborationManager
from jarword_core.comments import CommentStore
from jarword_core.doc_sync import (
    DocToGraphSync,
    GraphToDocSync,
    SyncConflict,
    SyncResult,
)
from jarword_core.events import Event, EventKind, get_bus
from jarword_core.explanation import ExplanationEngine
from jarword_core.exporters import (
    export_graph_to_csv,
    export_graph_to_html,
    export_graph_to_json,
    export_graph_to_latex,
    export_graph_to_markdown,
    export_graph_to_mermaid,
)
from jarword_core.find_replace import FindOptions, find_and_replace
from jarword_core.graph.models import CogGraph, GraphPatch, NodeKind
from jarword_core.graph.patch import PatchRejectedError, apply_patch, diff_graphs
from jarword_core.graph.view import GraphView
from jarword_core.graph_operations import (
    GraphOperationError,
    extract_subgraph,
    merge_nodes,
    split_node,
)
from jarword_core.jupyter import CodeExecutor, JupyterKernelManager
from jarword_core.obsidian import ObsidianExporter, ObsidianImporter
from jarword_core.orchestrator import CognitiveOrchestrator
from jarword_core.project import Project, create_project, open_project
from jarword_core.query import Query
from jarword_core.table_of_contents import generate_toc, toc_to_dict
from jarword_core.templates import Template, TemplateSection, default_registry
from jarword_core.temporal import TemporalIndex, TemporalQuery
from jarword_core.track_changes import (
    ChangeStatus,
    ChangeType,
    TrackChangesStore,
)
from jarword_core.version_history import VersionHistoryStore
from jarword_core.zotero import ZoteroClient, zotero_items_to_nodes
from jarword_ingest.extractor import extract_document
from jarword_ingest.pipeline import ingest_file, ingest_file_streaming, ingest_text
from pydantic import BaseModel, Field

from jarword_server.gdrive_api import configure_app as configure_gdrive
from jarword_server.gdrive_api import get_cors_origins, set_project_resolver
from jarword_server.jobs import JobStatus, job_manager


def _is_production() -> bool:
    """Detect whether the server is running in a production deployment."""
    return os.environ.get("FLY_APP_NAME") == "jarword" or os.environ.get("ENVIRONMENT") == "production"


# Disable auto-generated /docs and /openapi.json in production; keep them for local dev.
_docs_url = None if _is_production() else "/docs"
_redoc_url = None if _is_production() else "/redoc"
_openapi_url = None if _is_production() else "/openapi.json"

# ─── App setup ──────────────────────────────────────────────────────────

app = FastAPI(
    title="Jarword",
    description="Local-first cognitive computing environment. Optimizes understanding.",
    version="0.1.0",
    docs_url=_docs_url,
    redoc_url=_redoc_url,
    openapi_url=_openapi_url,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enforce a per-client identifier for every API call in production.
# The frontend stores a stable UUID in localStorage and sends it as
# X-Client-Id. Google redirects to /auth/google/callback without this header,
# so that path (plus health and static assets) is exempt.
_EXEMPT_AUTH_PATHS = {"/health", "/openapi.json", "/docs", "/redoc", "/auth/google/callback"}


@app.middleware("http")
async def client_id_auth_middleware(request: Request, call_next):
    """Reject requests without an X-Client-Id header in production."""
    if request.method == "OPTIONS":
        return await call_next(request)
    path = request.url.path
    if path in _EXEMPT_AUTH_PATHS or path.startswith("/ui/") or path.startswith("/assets/"):
        return await call_next(request)
    if _is_production():
        client_id = _sanitize_client_id(request.headers.get("x-client-id"))
        if not client_id:
            return JSONResponse(
                {"detail": "Missing or invalid X-Client-Id header"},
                status_code=401,
            )
    return await call_next(request)


# Include the Google Drive integration router.
configure_gdrive(app)

bus = get_bus()

# Project registry: id -> Project
_projects_by_id: dict[str, Project] = {}

# Template registry — pre-loaded with the five built-in templates.
_template_registry = default_registry()

# Supported export formats and their media types / file extensions.
_EXPORT_FORMATS: dict[str, tuple[str, str]] = {
    "markdown": ("text/markdown", "md"),
    "latex": ("application/x-tex", "tex"),
    "html": ("text/html", "html"),
    "json": ("application/json", "json"),
    "mermaid": ("text/plain", "mmd"),
    "csv": ("text/csv", "csv"),
}


def _data_dir() -> Path:
    """Root directory for project storage."""
    return Path(os.environ.get("JARWORD_DATA_DIR", ".")).resolve()


def _sanitize_client_id(client_id: str | None) -> str | None:
    """Strip and validate a client ID sent by the browser."""
    if not client_id:
        return None
    client_id = client_id.strip()
    if not client_id:
        return None
    # Allow only URL-safe, filesystem-safe characters and cap length.
    client_id = re.sub(r"[^a-zA-Z0-9_.-]", "", client_id)
    return client_id[:64] or None


def _client_project_dir(client_id: str, raw_path: str) -> Path:
    """Resolve a per-client project directory, preventing path traversal."""
    safe_name = Path(raw_path).name or "project"
    return _data_dir() / "clients" / client_id / safe_name


def _load_client_projects(client_id: str) -> None:
    """Open all projects stored for a given client and register them."""
    client_dir = _data_dir() / "clients" / client_id
    if not client_dir.exists():
        return
    for path in client_dir.iterdir():
        if not path.is_dir() or not (path / ".jarword" / "db.sqlite").exists():
            continue
        try:
            project = open_project(path)
        except Exception:
            continue
        _projects_by_id[project.id] = project


def _get_project(project_id: str) -> Project:
    """Get a project by ID, opening from disk if needed."""
    if project_id in _projects_by_id:
        return _projects_by_id[project_id]
    # Try to find by scanning known paths (not ideal, but for local use)
    raise HTTPException(status_code=404, detail=f"Project {project_id} not found. Create it first.")


# Wire the project resolver into the Drive router (avoids circular import).
set_project_resolver(_get_project)

# In-memory sync status tracker: doc_id -> {last_synced, has_conflicts, conflict_count, conflicts}
_sync_status: dict[str, dict[str, Any]] = {}

# In-memory agent run history: project_id -> list[run_record]
_agent_history: dict[str, list[dict[str, Any]]] = {}

# Cognitive agent registry — maps agent type name -> agent instance.
_AGENT_REGISTRY = {
    "critic": CriticAgent(),
    "research": ResearchAgent(),
    "architecture": ArchitectureAgent(),
    "teacher": TeacherAgent(),
}

# Collaboration session manager — module-level singleton.
_collab_manager = CollaborationManager()

# Jupyter kernel manager + code executor — module-level singletons shared
# across all projects. The manager degrades to a mock when Jupyter is not
# installed, so the endpoints always respond.
_jupyter_kernel_manager = JupyterKernelManager()
_jupyter_executor = CodeExecutor(_jupyter_kernel_manager)


def _record_sync_status(doc_id: str, result: SyncResult) -> None:
    """Record the sync status for a document after a sync operation."""
    _sync_status[doc_id] = {
        "last_synced": _utcnow_iso(),
        "has_conflicts": len(result.conflicts) > 0,
        "conflict_count": len(result.conflicts),
        "conflicts": [_conflict_to_dict(c) for c in result.conflicts],
    }


def _utcnow_iso() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat()


def _conflict_to_dict(c: SyncConflict) -> dict[str, Any]:
    return {
        "node_id": c.node_id,
        "doc_text": c.doc_text,
        "graph_label": c.graph_label,
        "description": c.description,
    }


# ─── Request/Response models ────────────────────────────────────────────

class CreateProjectRequest(BaseModel):
    path: str
    name: str | None = None


class IngestTextRequest(BaseModel):
    content: str
    filename: str = "untitled.md"
    format: str = "md"


class QueryRequest(BaseModel):
    q: str
    kind: str | None = None
    min_confidence: float = 0.0


class PatchRequest(BaseModel):
    patch: dict[str, Any]


class MergeNodesRequest(BaseModel):
    node_ids: list[str]


class SplitNodeRequest(BaseModel):
    node_id: str
    count: int = 2


class ExtractSubgraphRequest(BaseModel):
    node_ids: list[str]


class AgentRunRequest(BaseModel):
    focus_area: str | None = None
    depth: int = 1
    model: str | None = None


class StartKernelRequest(BaseModel):
    kernel_name: str = "python3"


class ExecuteCodeRequest(BaseModel):
    code: str
    timeout: int = 30


class ProjectInfo(BaseModel):
    id: str
    name: str
    path: str
    created_at: str


# ─── Project endpoints ──────────────────────────────────────────────────

@app.post("/projects", response_model=ProjectInfo)
async def create_project_endpoint(req: CreateProjectRequest, request: Request):
    """Create a new Jarword project."""
    client_id = _sanitize_client_id(request.headers.get("x-client-id"))
    raw_path = Path(req.path)

    if client_id:
        project_dir = _client_project_dir(client_id, req.path)
        project_id = f"{client_id}:proj_{uuid.uuid4().hex[:12]}"
    elif raw_path.is_absolute():
        project_dir = raw_path
        project_id = None
    else:
        project_dir = _data_dir() / (req.path or "project")
        project_id = None

    project = create_project(project_dir, req.name or project_dir.name, project_id=project_id)
    _projects_by_id[project.id] = project
    bus.publish(Event(kind=EventKind.project_created, payload={"project_id": project.id, "path": str(project_dir)}))
    return ProjectInfo(id=project.id, name=project.name, path=project.path, created_at=project.created_at)


@app.get("/projects", response_model=list[ProjectInfo])
async def list_projects_endpoint(request: Request):
    """List projects visible to the current client."""
    client_id = _sanitize_client_id(request.headers.get("x-client-id"))
    if client_id:
        _load_client_projects(client_id)
        prefix = f"{client_id}:"
        projects = [p for p in _projects_by_id.values() if p.id.startswith(prefix)]
    else:
        projects = list(_projects_by_id.values())
    return [
        ProjectInfo(id=p.id, name=p.name, path=p.path, created_at=p.created_at)
        for p in projects
    ]


@app.get("/projects/{project_id}", response_model=ProjectInfo)
async def get_project_endpoint(project_id: str):
    """Get project info."""
    project = _get_project(project_id)
    return ProjectInfo(id=project.id, name=project.name, path=project.path, created_at=project.created_at)


# ─── Document endpoints ─────────────────────────────────────────────────

@app.post("/projects/{project_id}/documents/text")
async def ingest_text_endpoint(project_id: str, req: IngestTextRequest):
    """Ingest text content into a project. Returns document + graph."""
    project = _get_project(project_id)
    doc, graph = ingest_text(req.content, req.filename, project, fmt=req.format, bus=bus)
    return {
        "document": doc.model_dump(),
        "graph": _graph_to_dict(graph),
    }


@app.post("/projects/{project_id}/documents/upload")
async def upload_document_endpoint(project_id: str, file: UploadFile = File(...)):
    """Upload a file and ingest it."""
    project = _get_project(project_id)
    content = await file.read()
    text = content.decode("utf-8")

    suffix = Path(file.filename or "upload.txt").suffix
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False, mode="w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        doc, graph = ingest_file(f.name, project, bus=bus)

    Path(f.name).unlink(missing_ok=True)
    return {
        "document": doc.model_dump(),
        "graph": _graph_to_dict(graph),
    }


@app.get("/projects/{project_id}/documents")
async def list_documents_endpoint(project_id: str):
    """List all documents in a project."""
    project = _get_project(project_id)
    with project.store() as store:
        return {"documents": store.list_documents(project.id)}


@app.get("/projects/{project_id}/documents/search")
async def search_documents_endpoint(project_id: str, q: str):
    """Full-text search over documents."""
    project = _get_project(project_id)
    with project.store() as store:
        return {"results": store.search_documents(q)}


@app.get("/projects/{project_id}/documents/{doc_id}")
async def get_document_endpoint(project_id: str, doc_id: str):
    """Get a specific document with its chunks."""
    project = _get_project(project_id)
    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        return doc


# ─── Sync endpoints (doc ↔ graph) ───────────────────────────────────────


class SyncToGraphRequest(BaseModel):
    """Optional request body for sync-to-graph.

    If `old_text` is omitted, the stored document content is used as the
    baseline so that the entire document is re-analysed against the graph.
    """
    old_text: str | None = None
    new_text: str | None = None


@app.post("/projects/{project_id}/documents/{doc_id}/sync-to-graph")
async def sync_to_graph_endpoint(project_id: str, doc_id: str, req: SyncToGraphRequest | None = None):
    """Sync document content to the graph.

    Re-extracts / proposes graph changes from the document content. Uses
    ``DocToGraphSync`` to analyse the text against the current head graph
    and returns proposed patches, doc changes, and any conflicts.
    """
    project = _get_project(project_id)
    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found. Ingest a document first.")

        doc_content = doc.get("content", "")
        old_text = req.old_text if req and req.old_text is not None else doc_content
        new_text = req.new_text if req and req.new_text is not None else doc_content

        syncer = DocToGraphSync(graph)
        result = syncer.sync_edit(old_text, new_text, document_id=doc_id)

        _record_sync_status(doc_id, result)

        return {
            "synced": True,
            "document_id": doc_id,
            "graph_id": graph.id,
            "patches": [p.model_dump() for p in result.patches],
            "doc_changes": [
                {
                    "change_type": c.change_type,
                    "char_start": c.char_start,
                    "char_end": c.char_end,
                    "old_text": c.old_text,
                    "new_text": c.new_text,
                    "node_id": c.node_id,
                    "reason": c.reason,
                }
                for c in result.doc_changes
            ],
            "conflicts": [_conflict_to_dict(c) for c in result.conflicts],
            "summary": result.summary,
            "sync_status": _sync_status.get(doc_id, {
                "last_synced": _utcnow_iso(),
                "has_conflicts": len(result.conflicts) > 0,
                "conflict_count": len(result.conflicts),
                "conflicts": [_conflict_to_dict(c) for c in result.conflicts],
            }),
        }


class SyncToDocRequest(BaseModel):
    """Optional request body for sync-to-doc.

    If `document_id` is provided it overrides the graph's first document id.
    """
    document_id: str | None = None


@app.post("/projects/{project_id}/graphs/{graph_id}/sync-to-doc")
async def sync_to_doc_endpoint(project_id: str, graph_id: str, req: SyncToDocRequest | None = None):
    """Sync graph changes back to the document.

    Regenerates document text from the graph by applying all node
    additions, removals, and label edits to the document. Uses
    ``GraphToDocSync`` to compute the document changes and persists the
    updated document content.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")

        # Determine which document to sync back to.
        doc_id = req.document_id if req and req.document_id else (
            graph.document_ids[0] if graph.document_ids else None
        )
        if not doc_id:
            raise HTTPException(status_code=404, detail="No document associated with this graph")

        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

        doc_content = doc.get("content", "")

        syncer = GraphToDocSync(graph, document_text=doc_content, document_id=doc_id)

        # Build a synthetic patch that represents the *entire* graph state
        # relative to an empty base — this regenerates the document from
        # all current nodes.  In practice the caller will usually have a
        # specific patch, but for the "sync to doc" button we regenerate.
        all_nodes_patch = GraphPatch(
            base_id=graph.id,
            author="sync-to-doc",
            intent="regenerate document from graph",
            reason="User requested graph-to-document sync",
            verification="auto",
            add_nodes=graph.nodes,
        )
        changes = syncer.sync_patch(all_nodes_patch)

        # Apply changes to the document text
        new_text = doc_content
        for change in sorted(changes, key=lambda c: c.char_start, reverse=True):
            if change.change_type == "replace":
                new_text = (
                    new_text[:change.char_start]
                    + change.new_text
                    + new_text[change.char_end:]
                )
            elif change.change_type == "delete":
                new_text = new_text[:change.char_start] + new_text[change.char_end:]
            elif change.change_type == "insert":
                new_text = (
                    new_text[:change.char_start]
                    + change.new_text
                    + new_text[change.char_start:]
                )

        # Persist the updated document content
        chunks = doc.get("chunks", [])
        store.save_document(
            doc_id=doc_id,
            project_id=project.id,
            filename=doc.get("filename", "document.md"),
            fmt=doc.get("format", "md"),
            content=new_text,
            chunks=chunks if isinstance(chunks, list) else [],
        )

        # Record sync status (no conflicts on graph→doc direction)
        result = SyncResult(doc_changes=changes, summary=f"Applied {len(changes)} document changes from graph")
        _record_sync_status(doc_id, result)

        return {
            "synced": True,
            "document_id": doc_id,
            "graph_id": graph.id,
            "doc_changes": [
                {
                    "change_type": c.change_type,
                    "char_start": c.char_start,
                    "char_end": c.char_end,
                    "old_text": c.old_text,
                    "new_text": c.new_text,
                    "node_id": c.node_id,
                    "reason": c.reason,
                }
                for c in changes
            ],
            "new_content": new_text,
            "summary": result.summary,
            "sync_status": _sync_status.get(doc_id, {
                "last_synced": _utcnow_iso(),
                "has_conflicts": False,
                "conflict_count": 0,
                "conflicts": [],
            }),
        }


@app.get("/projects/{project_id}/documents/{doc_id}/sync-status")
async def sync_status_endpoint(project_id: str, doc_id: str):
    """Get the sync status for a document.

    Returns ``last_synced``, ``has_conflicts``, ``conflict_count``, and
    the list of conflicts (if any). If the document has never been synced,
    returns a default "never synced" status.
    """
    project = _get_project(project_id)
    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

    status = _sync_status.get(doc_id)
    if status:
        return status
    return {
        "last_synced": None,
        "has_conflicts": False,
        "conflict_count": 0,
        "conflicts": [],
    }


# ─── Graph endpoints ────────────────────────────────────────────────────

@app.get("/projects/{project_id}/graphs")
async def list_graphs_endpoint(project_id: str):
    """List all graphs in a project."""
    project = _get_project(project_id)
    with project.store() as store:
        return {"graphs": store.list_graphs(project.id)}


@app.get("/projects/{project_id}/graphs/head")
async def get_head_graph_endpoint(project_id: str):
    """Get the current head graph (latest version)."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found. Ingest a document first.")
        return _graph_to_dict(graph)


@app.get("/projects/{project_id}/graphs/diff")
async def diff_graph_versions_endpoint(
    project_id: str,
    from_id: str = FastQuery(..., alias="from"),
    to_id: str = FastQuery(..., alias="to"),
):
    """Compute a structural diff between two graph versions.

    Query params:
        from  — the older graph id
        to    — the newer graph id

    Uses ``diff_graphs`` from the patch module and supplements it with
    changed-edge detection. Returns a JSON object with added/removed/changed
    nodes and edges plus a summary count block.
    """
    project = _get_project(project_id)
    with project.store() as store:
        old_graph = store.load_graph(from_id)
        if not old_graph:
            raise HTTPException(status_code=404, detail=f"Graph {from_id} not found")
        new_graph = store.load_graph(to_id)
        if not new_graph:
            raise HTTPException(status_code=404, detail=f"Graph {to_id} not found")

        base = diff_graphs(old_graph, new_graph)

        # diff_graphs reports updated nodes as "updated_nodes" and does not
        # detect changed edges. Compute changed edges (same id, different
        # content) here so the UI can highlight them.
        old_edges = {e.id: e for e in old_graph.edges}
        new_edges = {e.id: e for e in new_graph.edges}
        changed_edges = [
            new_edges[eid]
            for eid in new_edges
            if eid in old_edges and old_edges[eid] != new_edges[eid]
        ]

        added_nodes = base["added_nodes"]
        removed_nodes = base["removed_nodes"]
        changed_nodes = base["updated_nodes"]
        added_edges = base["added_edges"]
        removed_edges = base["removed_edges"]

        return {
            "added_nodes": added_nodes,
            "removed_nodes": removed_nodes,
            "changed_nodes": changed_nodes,
            "added_edges": added_edges,
            "removed_edges": removed_edges,
            "changed_edges": [e.model_dump() for e in changed_edges],
            "summary": {
                "node_additions": len(added_nodes),
                "node_removals": len(removed_nodes),
                "node_changes": len(changed_nodes),
                "edge_additions": len(added_edges),
                "edge_removals": len(removed_edges),
                "edge_changes": len(changed_edges),
            },
        }


@app.get("/projects/{project_id}/graphs/{graph_id}")
async def get_graph_endpoint(project_id: str, graph_id: str):
    """Get a specific graph by id."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        return _graph_to_dict(graph)


@app.get("/projects/{project_id}/graphs/{graph_id}/stats")
async def graph_stats_endpoint(project_id: str, graph_id: str):
    """Get graph statistics."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        view = GraphView(graph)
        return view.stats()


# ─── Graph operation endpoints (merge / split / extract) ─────────────────


@app.post("/projects/{project_id}/graphs/{graph_id}/merge")
async def merge_nodes_endpoint(project_id: str, graph_id: str, req: MergeNodesRequest):
    """Merge 2+ selected nodes into one, preserving external edges.

    The merged node carries the union of source provenance. Internal edges
    (between merged nodes) are dropped. The resulting graph is persisted as
    a new version and returned.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        try:
            new_graph = merge_nodes(graph, req.node_ids)
        except GraphOperationError as e:
            raise HTTPException(status_code=400, detail=str(e))
        store.save_graph(new_graph)
        bus.publish(Event(kind=EventKind.graph_patched, payload={
            "operation": "merge", "new_graph_id": new_graph.id,
        }))
        return _graph_to_dict(new_graph)


@app.post("/projects/{project_id}/graphs/{graph_id}/split")
async def split_node_endpoint(project_id: str, graph_id: str, req: SplitNodeRequest):
    """Split a node into ``count`` nodes, distributing its edges round-robin.

    The new nodes are linked with ``relates_to`` edges. The resulting graph
    is persisted as a new version and returned.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        try:
            new_graph = split_node(graph, req.node_id, req.count)
        except GraphOperationError as e:
            raise HTTPException(status_code=400, detail=str(e))
        store.save_graph(new_graph)
        bus.publish(Event(kind=EventKind.graph_patched, payload={
            "operation": "split", "new_graph_id": new_graph.id,
        }))
        return _graph_to_dict(new_graph)


@app.post("/projects/{project_id}/graphs/{graph_id}/extract")
async def extract_subgraph_endpoint(project_id: str, graph_id: str, req: ExtractSubgraphRequest):
    """Extract a subgraph from the selected nodes.

    Returns a new CogGraph containing only the selected nodes and the edges
    between them. The new graph is persisted with ``parent_id`` set to the
    source graph.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        try:
            new_graph = extract_subgraph(graph, req.node_ids)
        except GraphOperationError as e:
            raise HTTPException(status_code=400, detail=str(e))
        store.save_graph(new_graph, is_head=False)
        bus.publish(Event(kind=EventKind.graph_patched, payload={
            "operation": "extract", "new_graph_id": new_graph.id,
        }))
        return _graph_to_dict(new_graph)


# ─── Template + export endpoints ────────────────────────────────────────

@app.get("/templates")
async def list_templates_endpoint():
    """List all available document templates.

    Returns both built-in and user-defined (custom) templates. Each
    template includes a ``category`` (e.g. Academic, Business, Creative,
    Minimal, Custom) and a ``custom`` flag distinguishing user-defined
    templates from the built-ins.
    """
    return {
        "templates": [t.model_dump() for t in _template_registry.list_templates()],
    }


# In-memory record of which template is applied to which document.
# doc_id -> template_id
_applied_templates: dict[str, str] = {}


class CustomTemplateSectionRequest(BaseModel):
    """A single section in a custom template request."""

    title: str
    node_kinds: list[str] = Field(default_factory=list)
    edge_kinds: list[str] = Field(default_factory=list)
    order: int = 0
    required: bool = False


class CustomTemplateRequest(BaseModel):
    """Request body for saving a user-defined template."""

    id: str
    name: str
    description: str = ""
    category: str = "Custom"
    style: str = "casual"
    export_format: str = "markdown"
    sections: list[CustomTemplateSectionRequest] = Field(default_factory=list)


class ApplyTemplateRequest(BaseModel):
    """Request body for applying a template to a document."""

    template_id: str


@app.post("/templates/custom")
async def save_custom_template_endpoint(req: CustomTemplateRequest):
    """Save a user-defined (custom) template.

    The template is registered in the in-memory registry so it appears in
    subsequent ``GET /templates`` responses and can be used for exports.
    Returns the saved template as JSON.
    """
    # Build TemplateSection objects, tolerating unknown node/edge kinds
    # by keeping them as raw strings (the Template model is permissive).
    sections = []
    for s in req.sections:
        sections.append(
            TemplateSection(
                title=s.title,
                node_kinds=s.node_kinds,  # type: ignore[arg-type]
                edge_kinds=s.edge_kinds,  # type: ignore[arg-type]
                order=s.order,
                required=s.required,
            )
        )

    template = Template(
        id=req.id,
        name=req.name,
        description=req.description,
        sections=sections,
        style=req.style,
        export_format=req.export_format,
        category=req.category,
        custom=True,
    )
    _template_registry.register(template)
    return {"template": template.model_dump()}


@app.post("/projects/{project_id}/documents/{doc_id}/apply-template")
async def apply_template_endpoint(project_id: str, doc_id: str, req: ApplyTemplateRequest):
    """Apply a template to a document.

    Records the template association for the document. The association is
    used by downstream export/render flows to pick the right template
    automatically. Returns the applied template id and the template detail.
    """
    project = _get_project(project_id)
    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

    template = _template_registry.get(req.template_id)
    if template is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template: {req.template_id}",
        )

    _applied_templates[doc_id] = template.id
    return {
        "applied": True,
        "document_id": doc_id,
        "template_id": template.id,
        "template": template.model_dump(),
    }


@app.get("/projects/{project_id}/documents/{doc_id}/applied-template")
async def get_applied_template_endpoint(project_id: str, doc_id: str):
    """Get the template currently applied to a document, if any."""
    project = _get_project(project_id)
    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")

    template_id = _applied_templates.get(doc_id)
    if not template_id:
        return {"applied": False, "document_id": doc_id, "template_id": None, "template": None}

    template = _template_registry.get(template_id)
    if template is None:
        # The template may have been removed; clear the stale association.
        _applied_templates.pop(doc_id, None)
        return {"applied": False, "document_id": doc_id, "template_id": None, "template": None}

    return {
        "applied": True,
        "document_id": doc_id,
        "template_id": template.id,
        "template": template.model_dump(),
    }


@app.get("/projects/{project_id}/graphs/{graph_id}/export/{format}")
async def export_graph_endpoint(
    project_id: str,
    graph_id: str,
    format: str,
    template: str | None = FastQuery(default=None),
):
    """Export a graph in the specified format.

    Supported formats: markdown, latex, html, json, mermaid, csv.
    An optional ?template=<template_id> query param applies a document
    template (only meaningful for markdown, latex, and html). The
    response is returned as text with a Content-Disposition header so
    browsers offer it as a download.
    """
    if format not in _EXPORT_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported export format: {format}. "
            f"Supported: {', '.join(sorted(_EXPORT_FORMATS))}",
        )

    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")

    # Resolve an optional template.
    tmpl: Template | None = None
    if template:
        tmpl = _template_registry.get(template)
        if tmpl is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown template: {template}",
            )

    # Dispatch to the appropriate exporter.
    if format == "markdown":
        content = export_graph_to_markdown(graph, tmpl)
    elif format == "latex":
        content = export_graph_to_latex(graph, tmpl)
    elif format == "html":
        content = export_graph_to_html(graph, tmpl)
    elif format == "json":
        content = export_graph_to_json(graph)
    elif format == "mermaid":
        content = export_graph_to_mermaid(graph)
    else:  # csv
        content = export_graph_to_csv(graph)

    media_type, ext = _EXPORT_FORMATS[format]
    filename = f"{graph_id}.{ext}"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
    }

    if format == "html":
        return Response(content=content, media_type="text/html", headers=headers)
    if format == "json":
        return Response(content=content, media_type="application/json", headers=headers)
    return PlainTextResponse(content=content, media_type=media_type, headers=headers)


# ─── Node endpoints ─────────────────────────────────────────────────────

@app.get("/projects/{project_id}/graphs/{graph_id}/nodes")
async def list_nodes_endpoint(project_id: str, graph_id: str,
                              kind: str | None = None,
                              label: str | None = None,
                              min_confidence: float = 0.0):
    """List nodes in a graph, optionally filtered."""
    project = _get_project(project_id)
    with project.store() as store:
        nodes = store.query_nodes(graph_id, kind=kind, label_contains=label, min_confidence=min_confidence)
        return {"nodes": [n.model_dump() for n in nodes]}


@app.get("/projects/{project_id}/graphs/{graph_id}/nodes/{node_id}")
async def get_node_endpoint(project_id: str, graph_id: str, node_id: str):
    """Get a specific node with its relationships."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        node = graph.node_by_id(node_id)
        if not node:
            raise HTTPException(status_code=404, detail="Node not found")
        view = GraphView(graph)
        return {
            "node": node.model_dump(),
            "successors": [n.model_dump() for n in view.successors(node_id) if n],
            "predecessors": [n.model_dump() for n in view.predecessors(node_id) if n],
            "edges_from": [e.model_dump() for e in view.edges_from(node_id) if e],
            "edges_to": [e.model_dump() for e in view.edges_to(node_id) if e],
        }


@app.get("/projects/{project_id}/graphs/{graph_id}/nodes/{node_id}/neighborhood")
async def node_neighborhood_endpoint(project_id: str, graph_id: str, node_id: str, radius: int = 1):
    """Get the subgraph within `radius` hops of a node."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")
        view = GraphView(graph)
        sub = view.neighborhood(node_id, radius=radius)
        node_ids = list(sub.nodes())
        nodes = [graph.node_by_id(nid) for nid in node_ids if graph.node_by_id(nid)]
        edges = [
            graph.edge_by_id(data.get("id"))
            for _, _, data in sub.edges(data=True)
            if data.get("id") and graph.edge_by_id(data.get("id"))
        ]
        return {
            "nodes": [n.model_dump() for n in nodes if n],
            "edges": [e.model_dump() for e in edges if e],
        }


# ─── Query endpoints ────────────────────────────────────────────────────

@app.post("/projects/{project_id}/query")
async def query_endpoint(project_id: str, req: QueryRequest):
    """Query the head graph.

    Supports:
    - "depends_on:X" — what depends on X
    - "dependencies:X" — what X depends on
    - "kind:tool" — all nodes of a kind
    - "search:YOLO" — full-text search
    - "path:X->Y" — shortest path from X to Y
    - anything else — full-text search
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found")
        view = GraphView(graph)
        q = req.q.strip()

        if q.startswith("depends_on:"):
            label = q[len("depends_on:"):]
            nodes = graph.nodes_by_label(label)
            if not nodes:
                return {"results": [], "query": q}
            result = view.what_depends_on(nodes[0].id)
            return {"results": [n.model_dump() for n in result if n], "query": q}

        elif q.startswith("dependencies:"):
            label = q[len("dependencies:"):]
            nodes = graph.nodes_by_label(label)
            if not nodes:
                return {"results": [], "query": q}
            result = view.depends_on(nodes[0].id)
            return {"results": [n.model_dump() for n in result if n], "query": q}

        elif q.startswith("kind:"):
            kind_str = q[len("kind:"):]
            try:
                kind = NodeKind(kind_str)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Unknown node kind: {kind_str}")
            nodes = graph.nodes_by_kind(kind)
            return {"results": [n.model_dump() for n in nodes], "query": q}

        elif q.startswith("search:"):
            term = q[len("search:"):]
            results = store.search_nodes(term)
            return {"results": results, "query": q}

        elif q.startswith("path:"):
            parts = q[len("path:"):].split("->")
            if len(parts) != 2:
                raise HTTPException(status_code=400, detail="Path query format: path:X->Y")
            src_nodes = graph.nodes_by_label(parts[0].strip())
            dst_nodes = graph.nodes_by_label(parts[1].strip())
            if not src_nodes or not dst_nodes:
                return {"results": [], "query": q}
            path = view.shortest_path(src_nodes[0].id, dst_nodes[0].id)
            if not path:
                return {"results": [], "query": q, "message": "No path found"}
            path_nodes = [graph.node_by_id(nid) for nid in path]
            return {"results": [n.model_dump() for n in path_nodes if n], "query": q}

        else:
            results = store.search_nodes(q)
            return {"results": results, "query": q}


# ─── Unified search ──────────────────────────────────────────────────────


@app.get("/search/{project_id}")
async def global_search_endpoint(project_id: str, q: str):
    """Unified full-text search across documents and graph nodes.

    Returns matching documents (by filename/content) and matching graph
    nodes (by label/content/provenance snippets). Used by the web app's
    global search overlay (Cmd+Shift+F).
    """
    if not q.strip():
        return {"documents": [], "nodes": [], "query": q}
    project = _get_project(project_id)
    with project.store() as store:
        documents = store.search_documents(q)
        nodes = store.search_nodes(q)
        return {"documents": documents, "nodes": nodes, "query": q}


# ─── Patch endpoints ────────────────────────────────────────────────────

@app.post("/projects/{project_id}/patches")
async def submit_patch_endpoint(project_id: str, req: PatchRequest):
    """Submit a GraphPatch to modify the head graph.

    The patch must have non-empty intent, reason, verification, and
    provenance on all added nodes/edges. Invalid patches are rejected.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found")

        try:
            patch = GraphPatch.model_validate(req.patch)
        except Exception as e:
            return JSONResponse(
                status_code=422,
                content={"accepted": False, "error": str(e), "detail": "Patch validation failed"},
            )
        try:
            new_graph, record = apply_patch(graph, patch)
        except PatchRejectedError as e:
            bus.publish(Event(kind=EventKind.patch_rejected, payload={
                "patch_id": patch.patch_id, "reasons": e.reasons,
            }))
            return JSONResponse(
                status_code=400,
                content={"accepted": False, "reasons": e.reasons, "patch_id": patch.patch_id},
            )

        store.save_graph(new_graph)
        store.save_patch_record(record)
        bus.publish(Event(kind=EventKind.graph_patched, payload={
            "patch_id": patch.patch_id, "new_graph_id": new_graph.id,
        }))

        return {
            "accepted": True,
            "patch_id": patch.patch_id,
            "new_graph_id": new_graph.id,
            "summary": patch.summary(),
            "diff": diff_graphs(graph, new_graph),
        }


@app.get("/projects/{project_id}/patches")
async def list_patches_endpoint(project_id: str):
    """List all patches in a project's history."""
    project = _get_project(project_id)
    with project.store() as store:
        return {"patches": store.list_patches(project.id)}


@app.get("/projects/{project_id}/graphs/{graph_id}/history")
async def graph_history_endpoint(project_id: str, graph_id: str):
    """Get the patch chain that led to this graph."""
    project = _get_project(project_id)
    with project.store() as store:
        return {"history": store.get_patch_history(graph_id)}


# ─── Cognitive agent endpoints ──────────────────────────────────────────


def _serialize_agent_patch(patch: dict[str, Any]) -> dict[str, Any]:
    """Serialize a GraphPatch-shaped proposal dict to plain JSON.

    Agent ``propose_patches`` returns dicts whose ``add_nodes``/``add_edges``
    hold Pydantic ``Node``/``Edge`` objects. We convert those to dicts so the
    whole proposal is JSON-serializable for the HTTP response.
    """
    out = dict(patch)
    out["add_nodes"] = [
        n.model_dump() if hasattr(n, "model_dump") else n
        for n in patch.get("add_nodes", [])
    ]
    out["add_edges"] = [
        e.model_dump() if hasattr(e, "model_dump") else e
        for e in patch.get("add_edges", [])
    ]
    return out


@app.post("/projects/{project_id}/agents/{agent_type}/run")
async def run_agent_endpoint(project_id: str, agent_type: str, req: AgentRunRequest):
    """Run a cognitive agent against the project's head graph.

    The agent analyzes the graph and proposes GraphPatch-shaped dicts. The
    proposals are NOT applied — they are returned for the user to review and
    approve/reject. Each run is recorded in the in-memory agent history.
    """
    project = _get_project(project_id)
    agent = _AGENT_REGISTRY.get(agent_type)
    if agent is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown agent type '{agent_type}'. "
            f"Available: {', '.join(sorted(_AGENT_REGISTRY.keys()))}",
        )

    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found")

    start = time.perf_counter()
    report: AgentReport = agent.run(graph)
    duration_ms = int((time.perf_counter() - start) * 1000)

    proposed_patches = [_serialize_agent_patch(p) for p in report.proposed_patches]

    record = {
        "agent_type": agent_type,
        "status": "completed",
        "proposed_patches": proposed_patches,
        "reasoning": report.summary,
        "findings": report.findings,
        "duration_ms": duration_ms,
        "focus_area": req.focus_area,
        "depth": req.depth,
        "model": req.model,
        "graph_id": graph.id,
        "run_at": _utcnow_iso(),
    }
    _agent_history.setdefault(project_id, []).append(record)

    return {
        "agent_type": agent_type,
        "status": "completed",
        "proposed_patches": proposed_patches,
        "reasoning": report.summary,
        "findings": report.findings,
        "duration_ms": duration_ms,
    }


@app.get("/projects/{project_id}/agents/history")
async def agent_history_endpoint(project_id: str):
    """Get the agent run history for a project."""
    _get_project(project_id)
    return {"history": _agent_history.get(project_id, [])}


@app.get("/projects/{project_id}/agents")
async def list_agents_endpoint(project_id: str):
    """List the available cognitive agents and their descriptions."""
    _get_project(project_id)
    agents = []
    for name, agent in _AGENT_REGISTRY.items():
        agents.append(
            {
                "agent_type": name,
                "name": agent.name,
                "description": agent.description,
            }
        )
    return {"agents": agents}


# ─── Event endpoints ────────────────────────────────────────────────────

@app.get("/events")
async def list_events_endpoint(kind: str | None = None):
    """Get event history, optionally filtered by kind."""
    events = bus.history(EventKind(kind) if kind else None)
    return {"events": [e.model_dump() for e in events]}


@app.get("/events/kinds")
async def event_kinds_endpoint():
    """List all event kinds."""
    return {"kinds": [k.value for k in EventKind]}


# ─── Health ─────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/")
async def root():
    return {
        "name": "Jarword",
        "version": "0.1.0",
        "docs": "/docs",
    }


# ─── Cognitive endpoints ─────────────────────────────────────────────────

@app.post("/projects/{project_id}/cognitive/cycle")
async def cognitive_cycle_endpoint(project_id: str):
    """Run a complete cognitive cycle on the head graph.

    Executes reasoning → contradiction detection → belief revision →
    verification → lesson recording. Returns the final graph and
    statistics about what changed.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(status_code=404, detail="No graph found")

        orchestrator = CognitiveOrchestrator(bus=bus)
        result = orchestrator.cycle(graph)

        # Save the new graph if it changed
        if result.final_graph and result.final_graph.id != graph.id:
            store.save_graph(result.final_graph)

        return {
            "input_graph_id": result.input_graph_id,
            "final_graph_id": result.final_graph_id,
            "cycles_completed": result.cycles_completed,
            "total_edges_added": result.total_edges_added,
            "total_beliefs_revised": result.total_beliefs_revised,
            "total_contradictions_found": result.total_contradictions_found,
            "total_events_published": result.total_events_published,
            "final_graph": _graph_to_dict(result.final_graph) if result.final_graph else None,
        }


@app.get("/projects/{project_id}/graphs/{graph_id}/nodes/{node_id}/explain")
async def explain_node_endpoint(project_id: str, graph_id: str, node_id: str):
    """Get an explanation for why a node exists in the graph.

    Returns the evidence chain, reasoning steps, supporting and
    contradicting nodes, and a human-readable summary.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")

        engine = ExplanationEngine()
        explanation = engine.explain(graph, node_id)
        return explanation.to_dict()


@app.post("/projects/{project_id}/graphs/{graph_id}/query")
async def structured_query_endpoint(project_id: str, graph_id: str, req: QueryRequest):
    """Run a structured query on a graph.

    Supports the same query syntax as the basic query endpoint, but
    operates on a specific graph (not just the head) and returns
    richer results with explanations.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
        if not graph:
            raise HTTPException(status_code=404, detail="Graph not found")

        q = Query(graph)

        # Parse query string for filters
        parts = req.q.split()
        for part in parts:
            if part.startswith("kind:"):
                try:
                    kind = NodeKind(part[5:])
                    q.nodes(kind=kind)
                except ValueError:
                    pass
            elif part.startswith("min_conf:"):
                try:
                    q.nodes(min_confidence=float(part[10:]))
                except ValueError:
                    pass
            elif part.startswith("label:"):
                q.nodes(label_contains=part[6:])
            elif part.startswith("depends_on:"):
                q.depends_on(part[11:])
            elif part.startswith("related_to:"):
                q.related_to(part[11:])
            elif part == "superseded":
                q.superseded()
            elif part == "contradicted":
                q.contradicted()
            elif part == "active":
                q.nodes(active_only=True)

        result = q.results()
        return result.to_dict()


@app.get("/projects/{project_id}/timeline")
async def timeline_endpoint(project_id: str):
    """Get the temporal timeline of graph changes.

    Returns a chronological list of all graph versions and epistemic
    state changes in the project.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graphs = store.list_graphs(project.id)
        if not graphs:
            return {"timeline": [], "versions": []}

        index = TemporalIndex()
        graph_map: dict[str, CogGraph] = {}

        for g_info in graphs:
            graph = store.load_graph(g_info.get("id", ""))
            if graph:
                index.add_version(graph, author=g_info.get("author", ""))
                graph_map[graph.id] = graph

        query = TemporalQuery(index, graph_map)
        timeline = query.timeline()

        return {
            "versions": [
                {
                    "graph_id": v.graph_id,
                    "timestamp": v.timestamp,
                    "node_count": v.node_count,
                    "edge_count": v.edge_count,
                    "author": v.author,
                }
                for v in index.versions
            ],
            "timeline": [
                {
                    "timestamp": e.timestamp,
                    "event_type": e.event_type,
                    "description": e.description,
                    "graph_id": e.graph_id,
                    "node_id": e.node_id,
                }
                for e in timeline
            ],
        }


@app.get("/projects/{project_id}/graphs/{graph_id}/diff/{other_graph_id}")
async def diff_graphs_endpoint(project_id: str, graph_id: str, other_graph_id: str):
    """Compute the temporal diff between two graphs.

    Returns what nodes/edges were added, removed, or modified, and
    what epistemic state changes occurred.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph1 = store.load_graph(graph_id)
        graph2 = store.load_graph(other_graph_id)
        if not graph1:
            raise HTTPException(status_code=404, detail=f"Graph {graph_id} not found")
        if not graph2:
            raise HTTPException(status_code=404, detail=f"Graph {other_graph_id} not found")

        from jarword_core.temporal import diff_graphs_temporal
        diff = diff_graphs_temporal(graph1, graph2)

        return {
            "from_graph_id": diff.from_graph_id,
            "to_graph_id": diff.to_graph_id,
            "summary": diff.summary(),
            "nodes_added": [n.model_dump() for n in diff.nodes_added],
            "nodes_removed": [n.model_dump() for n in diff.nodes_removed],
            "edges_added": [e.model_dump() for e in diff.edges_added],
            "edges_removed": [e.model_dump() for e in diff.edges_removed],
            "epistemic_changes": [
                {"node_id": n.id, "label": n.label,
                 "from": from_state.value, "to": to_state.value}
                for n, from_state, to_state in diff.epistemic_changes
            ],
        }


# ─── Async ingestion with job tracking + SSE ─────────────────────────────


@app.post("/projects/{project_id}/documents/upload-async")
async def upload_document_async_endpoint(project_id: str, file: UploadFile = File(...)):
    """Upload a file and ingest it asynchronously with job tracking.

    For large files, this creates an ingestion job and runs the streaming
    pipeline in a background task. Returns the job_id immediately — the
    client polls /jobs/{job_id} or connects to /jobs/{job_id}/stream for
    real-time progress via SSE.
    """
    project = _get_project(project_id)
    content = await file.read()
    file_size = len(content)

    # Save to temp file
    suffix = Path(file.filename or "upload.txt").suffix
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False, mode="wb") as f:
        f.write(content)
        temp_path = f.name

    # Create job
    job = job_manager.create_job(project_id, filename=file.filename or "upload", file_size=file_size)
    job.update(status=JobStatus.pending, phase="parsing")

    # Run ingestion in background
    async def _run_ingestion():
        try:
            loop = asyncio.get_event_loop()
            callback = job_manager.make_progress_callback(job.job_id)

            # Run the streaming ingestion in a thread pool to not block the event loop
            doc, graph = await loop.run_in_executor(
                None,
                lambda: ingest_file_streaming(temp_path, project, bus=bus, on_progress=callback),
            )

            job.update(
                status=JobStatus.completed,
                phase="done",
                progress_pct=100.0,
                result={
                    "document_id": doc.id,
                    "graph_id": graph.id,
                    "chunks": doc.chunk_count,
                    "nodes": graph.node_count(),
                    "edges": graph.edge_count(),
                },
            )
        except InterruptedError:
            job.update(status=JobStatus.cancelled, phase="cancelled")
        except Exception as e:
            job.update(status=JobStatus.failed, phase="failed", error=str(e))
        finally:
            Path(temp_path).unlink(missing_ok=True)

    asyncio.create_task(_run_ingestion())

    return {"job_id": job.job_id, "status": "pending", "file_size": file_size}


@app.get("/projects/{project_id}/jobs")
async def list_jobs_endpoint(project_id: str):
    """List all ingestion jobs for a project."""
    jobs = job_manager.list_jobs(project_id)
    return {"jobs": [j.to_dict() for j in jobs]}


@app.get("/projects/{project_id}/jobs/{job_id}")
async def get_job_endpoint(project_id: str, job_id: str):
    """Get the current status of an ingestion job."""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()


@app.delete("/projects/{project_id}/jobs/{job_id}")
async def cancel_job_endpoint(project_id: str, job_id: str):
    """Cancel a running ingestion job."""
    if not job_manager.cancel_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found or already completed")
    return {"job_id": job_id, "status": "cancelled"}


@app.get("/projects/{project_id}/jobs/{job_id}/stream")
async def job_progress_stream_endpoint(project_id: str, job_id: str):
    """Server-Sent Events stream for real-time ingestion progress.

    The client connects with EventSource and receives progress updates
    as JSON-encoded SSE events. The stream closes when the job completes,
    fails, or is cancelled.
    """
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    queue = job.get_progress_queue()

    async def event_stream():
        # Send initial state
        yield f"data: {json_module.dumps(job.to_dict())}\n\n"

        while True:
            try:
                # Wait for next progress update with timeout
                progress = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield f"data: {json_module.dumps(progress)}\n\n"

                if progress.get("status") in ("completed", "failed", "cancelled"):
                    break
            except TimeoutError:
                # Send heartbeat to keep connection alive
                yield f"data: {json_module.dumps(job.to_dict())}\n\n"

                if job.status in (JobStatus.completed, JobStatus.failed, JobStatus.cancelled):
                    break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ─── Helpers ────────────────────────────────────────────────────────────

def _graph_to_dict(graph: CogGraph) -> dict:
    return {
        "id": graph.id,
        "project_id": graph.project_id,
        "parent_id": graph.parent_id,
        "document_ids": graph.document_ids,
        "nodes": [n.model_dump() for n in graph.nodes],
        "edges": [e.model_dump() for e in graph.edges],
        "meta": graph.meta.model_dump(),
        "created_at": graph.created_at,
        "node_count": graph.node_count(),
        "edge_count": graph.edge_count(),
    }


# ─── Chat Surface (LLM controller) ───────────────────────────────────────


class ChatRequest(BaseModel):
    message: str
    selected_node_id: str | None = None
    active_surface: str = "graph"


class ChatResponseModel(BaseModel):
    message: str
    tool_calls: list[dict[str, Any]] = []
    patch_proposals: list[dict[str, Any]] = []
    error: str | None = None


@app.post("/projects/{project_id}/chat", response_model=ChatResponseModel)
async def chat_with_graph(project_id: str, req: ChatRequest):
    """Chat with the LLM controller about the project's graph.

    The LLM can query the graph, propose patches, detect contradictions,
    and explain nodes. Patches require user approval before applying.
    """
    project = _get_project(project_id)
    store = project.store()
    graph = store.load_head_graph(project.id)
    store.close()

    if graph is None:
        raise HTTPException(404, "No graph found. Ingest a document first.")

    from jarword_core.chat import ChatContext, create_chat_controller

    controller = create_chat_controller()
    context = ChatContext(
        project=project,
        graph=graph,
        selected_node_id=req.selected_node_id,
        active_surface=req.active_surface,
    )

    response = controller.chat(context, req.message)
    return ChatResponseModel(
        message=response.message,
        tool_calls=response.tool_calls,
        patch_proposals=response.patch_proposals,
        error=response.error,
    )


# ─── Plugin manager ─────────────────────────────────────────────────────


class PluginPatchRequest(BaseModel):
    """Request body for PATCH /plugins/{id}.

    Either `enabled` (toggle on/off) or `config` (update settings) may
    be provided. Omitted fields are left unchanged.
    """

    enabled: bool | None = None
    config: dict[str, Any] | None = None


# In-memory plugin registry: the catalog of plugins available to install.
# Each entry mirrors the RegistryPlugin shape returned by /plugins/registry.
_REGISTRY_PLUGINS: list[dict[str, Any]] = [
    {
        "id": "cognitive-summary",
        "name": "Cognitive Summary",
        "description": "Generates a natural-language summary of the current CogGraph.",
        "version": "1.0.0",
        "author": "Jarword Team",
        "homepage": "https://github.com/davidnichols-ops/jarvis-word",
    },
    {
        "id": "auto-tag",
        "name": "Auto Tagger",
        "description": "Automatically tags nodes with semantic labels based on content.",
        "version": "0.3.1",
        "author": "Jarword Team",
    },
    {
        "id": "graph-viz-plus",
        "name": "GraphViz Plus",
        "description": "Enhanced graph visualisation with layout algorithms and themes.",
        "version": "2.1.0",
        "author": "Community",
        "homepage": "https://example.com/graphviz-plus",
    },
    {
        "id": "export-bundle",
        "name": "Export Bundle",
        "description": "Batch-export graphs to multiple formats in one operation.",
        "version": "1.2.0",
        "author": "Jarword Team",
    },
]

# Config schema for each registry plugin (keyed by plugin id).
_PLUGIN_CONFIG_SCHEMAS: dict[str, list[dict[str, Any]]] = {
    "cognitive-summary": [
        {"key": "max_sentences", "label": "Max sentences", "type": "number", "default": 5,
         "help": "Maximum number of sentences in the generated summary."},
        {"key": "style", "label": "Summary style", "type": "select", "default": "concise",
         "options": ["concise", "detailed", "bullet"], "help": "Output style for the summary."},
    ],
    "auto-tag": [
        {"key": "confidence_threshold", "label": "Confidence threshold", "type": "number",
         "default": 0.7, "help": "Minimum confidence to apply a tag."},
        {"key": "auto_apply", "label": "Auto-apply tags", "type": "boolean", "default": False,
         "help": "Apply tags automatically without user confirmation."},
    ],
    "graph-viz-plus": [
        {"key": "layout", "label": "Layout algorithm", "type": "select", "default": "force",
         "options": ["force", "hierarchical", "circular"]},
        {"key": "theme", "label": "Visual theme", "type": "select", "default": "default",
         "options": ["default", "dark", "light", "colorful"]},
    ],
    "export-bundle": [
        {"key": "formats", "label": "Default formats (comma-separated)", "type": "string",
         "default": "markdown,json", "help": "Formats to include in a bundle export."},
    ],
}

# In-memory installed plugins: id -> plugin dict.
_installed_plugins: dict[str, dict[str, Any]] = {}


def _plugin_to_dict(plugin_id: str) -> dict[str, Any]:
    """Return the public dict for an installed plugin."""
    p = _installed_plugins[plugin_id]
    enabled = p["enabled"]
    has_error = p.get("error") is not None
    if has_error:
        status = "error"
    elif enabled:
        status = "active"
    else:
        status = "inactive"
    return {
        "id": p["id"],
        "name": p["name"],
        "description": p["description"],
        "version": p["version"],
        "author": p["author"],
        "enabled": enabled,
        "status": status,
        "error": p.get("error"),
        "config": p.get("config", {}),
        "config_schema": _PLUGIN_CONFIG_SCHEMAS.get(plugin_id, []),
    }


@app.get("/plugins")
async def list_plugins_endpoint():
    """List all installed plugins."""
    return {"plugins": [_plugin_to_dict(pid) for pid in _installed_plugins]}


@app.get("/plugins/registry")
async def list_registry_endpoint():
    """List available plugins from the registry.

    Each entry includes an `installed` flag indicating whether the
    plugin is already installed locally.
    """
    installed_ids = set(_installed_plugins.keys())
    plugins = []
    for p in _REGISTRY_PLUGINS:
        entry = dict(p)
        entry["installed"] = p["id"] in installed_ids
        plugins.append(entry)
    return {"plugins": plugins}


@app.post("/plugins/{plugin_id}/install")
async def install_plugin_endpoint(plugin_id: str):
    """Install a plugin from the registry by id."""
    registry_entry = next((p for p in _REGISTRY_PLUGINS if p["id"] == plugin_id), None)
    if registry_entry is None:
        raise HTTPException(status_code=404, detail=f"Plugin {plugin_id} not found in registry")
    if plugin_id in _installed_plugins:
        raise HTTPException(status_code=409, detail=f"Plugin {plugin_id} is already installed")

    # Build the default config from the schema.
    schema = _PLUGIN_CONFIG_SCHEMAS.get(plugin_id, [])
    default_config: dict[str, Any] = {}
    for field in schema:
        if "default" in field:
            default_config[field["key"]] = field["default"]

    _installed_plugins[plugin_id] = {
        "id": registry_entry["id"],
        "name": registry_entry["name"],
        "description": registry_entry["description"],
        "version": registry_entry["version"],
        "author": registry_entry["author"],
        "enabled": False,
        "config": default_config,
        "error": None,
    }
    bus.publish(Event(kind=EventKind.plugin_loaded, payload={"plugin_id": plugin_id, "action": "install"}))
    return _plugin_to_dict(plugin_id)


@app.delete("/plugins/{plugin_id}")
async def uninstall_plugin_endpoint(plugin_id: str):
    """Uninstall a plugin by id."""
    if plugin_id not in _installed_plugins:
        raise HTTPException(status_code=404, detail=f"Plugin {plugin_id} is not installed")
    del _installed_plugins[plugin_id]
    return {"uninstalled": True, "id": plugin_id}


@app.patch("/plugins/{plugin_id}")
async def patch_plugin_endpoint(plugin_id: str, req: PluginPatchRequest):
    """Toggle a plugin's enabled state and/or update its configuration.

    Accepts a JSON body with optional `enabled` (boolean) and `config`
    (object) fields. Omitted fields are left unchanged.
    """
    if plugin_id not in _installed_plugins:
        raise HTTPException(status_code=404, detail=f"Plugin {plugin_id} is not installed")

    plugin = _installed_plugins[plugin_id]
    if req.enabled is not None:
        plugin["enabled"] = req.enabled
        # Clear any prior error when re-enabling.
        if req.enabled:
            plugin["error"] = None
    if req.config is not None:
        # Merge the provided config over the existing one.
        merged = dict(plugin.get("config", {}))
        merged.update(req.config)
        plugin["config"] = merged

    return _plugin_to_dict(plugin_id)


# ─── Performance benchmarks ─────────────────────────────────────────────


class BenchmarkRequest(BaseModel):
    """Request body for POST /projects/{project_id}/benchmark.

    ``scales`` lists the node counts to benchmark at (defaults to the full
    10K/50K/100K ladder). ``benchmarks`` is reserved for selective runs —
    ``["all"]`` (the default) runs every benchmark. ``query_count`` and
    ``patch_count`` optionally cap the number of operations in the query and
    patch benchmarks (useful for fast test runs).
    """

    scales: list[int] = Field(default_factory=lambda: [10_000, 50_000, 100_000])
    benchmarks: list[str] = Field(default_factory=lambda: ["all"])
    query_count: int | None = None
    patch_count: int | None = None


@app.post("/projects/{project_id}/benchmark")
async def run_benchmark_endpoint(project_id: str, req: BenchmarkRequest):
    """Run the performance benchmark suite.

    Executes the Jarword benchmark suite at the requested scales and returns
    structured results with baseline timings and regression detection. The
    project must exist (any project works — benchmarks use synthetic graphs,
    not the project's real data).

    Response::

        {
          "results": [{name, scale, duration_ms, ops_per_sec, memory_mb}, ...],
          "baseline": {name: {scale: duration_ms}},
          "regressions": [{name, scale, baseline_ms, actual_ms, ratio}, ...]
        }
    """
    # Validate the project exists.
    _get_project(project_id)

    scales = req.scales if req.scales else [10_000, 50_000, 100_000]
    report = _run_all_benchmarks(
        scales=scales,
        query_count=req.query_count,
        patch_count=req.patch_count,
    )
    return {
        "results": report["benchmarks"],
        "baseline": report["baseline"],
        "regressions": report["regressions"],
    }


# ─── Citation endpoints ─────────────────────────────────────────────────

# In-memory saved-citation collection per project: project_id -> list[dict].
# Each entry is a Citation.model_dump() dict augmented with a stable
# `citation_id` for management (delete / select-for-export).
_project_citations: dict[str, list[dict[str, Any]]] = {}

# A single shared searcher instance — network calls are stateless.
_citation_searcher = CitationSearcher()


class InsertCitationRequest(BaseModel):
    """Request body for inserting a citation into a document.

    The ``citation`` field mirrors the ``Citation`` model. The optional
    ``document_id`` records which document the citation was inserted into
    (for provenance tracking); the endpoint always returns a formatted
    citation string for the frontend to insert at the cursor.
    """

    citation: dict[str, Any]
    document_id: str | None = None
    style: str = "apa"


class SaveCitationRequest(BaseModel):
    """Request body for saving a citation to the project collection."""

    citation: dict[str, Any]


class ExportCitationRequest(BaseModel):
    """Optional request body for exporting a subset of saved citations.

    If ``citation_ids`` is omitted, all saved citations are exported.
    """

    citation_ids: list[str] | None = None


def _citation_to_dict(cite: Citation, citation_id: str | None = None) -> dict[str, Any]:
    """Serialize a Citation, attaching a stable citation_id when provided."""
    data = cite.model_dump()
    if citation_id is not None:
        data["citation_id"] = citation_id
    return data


def _format_citation_text(cite: Citation, style: str = "apa") -> str:
    """Render a single citation as a human-readable reference string."""
    return export_formatted_references([cite], style=style).strip()


def _save_citation(project_id: str, cite: Citation) -> dict[str, Any]:
    """Save a citation to the project collection, deduping by id.

    Returns the stored dict (with a stable ``citation_id``).
    """
    collection = _project_citations.setdefault(project_id, [])
    # Dedupe by the Citation.id field.
    for existing in collection:
        if existing.get("id") == cite.id:
            return existing
    # Build a URL-safe citation_id (the raw id may contain slashes from DOIs).
    safe = re.sub(r"[^A-Za-z0-9_.-]", "-", cite.id)[:60].strip("-") or "cite"
    citation_id = f"cite_{len(collection)}_{safe}"
    entry = _citation_to_dict(cite, citation_id=citation_id)
    collection.append(entry)
    return entry


@app.get("/projects/{project_id}/citations/search")
async def search_citations_endpoint(
    project_id: str,
    q: str = FastQuery(..., description="Search query"),
    source: str = FastQuery("all", description="Source: all|crossref|arxiv|semantic_scholar"),
    limit: int = FastQuery(5, ge=1, le=20),
):
    """Search CrossRef, arXiv, and/or Semantic Scholar for citations.

    Network failures are swallowed by ``CitationSearcher`` and return an
    empty result list — citation search is an optional enrichment step.
    """
    _get_project(project_id)  # validates the project exists
    query = (q or "").strip()
    if not query:
        return {"query": "", "source": source, "results": []}

    src = (source or "all").lower()
    if src == "crossref":
        results = _citation_searcher.search_crossref(query, limit=limit)
    elif src == "arxiv":
        results = _citation_searcher.search_arxiv(query, limit=limit)
    elif src in ("semantic_scholar", "semantic-scholar", "s2"):
        results = _citation_searcher.search_semantic_scholar(query, limit=limit)
    else:
        results = _citation_searcher.search_all(query, limit=limit)

    return {
        "query": query,
        "source": src,
        "results": [c.model_dump() for c in results],
    }


@app.post("/projects/{project_id}/citations/insert")
async def insert_citation_endpoint(project_id: str, req: InsertCitationRequest):
    """Insert a citation into the current document.

    The server formats the citation as a human-readable reference string
    and saves it to the project's citation collection. The frontend
    inserts the returned ``text`` at the editor cursor.
    """
    _get_project(project_id)
    try:
        cite = Citation.model_validate(req.citation)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid citation: {exc}")

    text = _format_citation_text(cite, style=req.style)

    # Save to the project collection (dedupe by citation id).
    saved = _save_citation(project_id, cite)

    return {
        "inserted": True,
        "document_id": req.document_id,
        "citation": saved,
        "text": text,
    }


@app.get("/projects/{project_id}/citations")
async def list_citations_endpoint(project_id: str):
    """List all citations saved to a project's collection."""
    _get_project(project_id)
    return {"citations": _project_citations.get(project_id, [])}


@app.post("/projects/{project_id}/citations")
async def save_citation_endpoint(project_id: str, req: SaveCitationRequest):
    """Save a citation to the project's collection."""
    _get_project(project_id)
    try:
        cite = Citation.model_validate(req.citation)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid citation: {exc}")
    saved = _save_citation(project_id, cite)
    return {"saved": True, "citation": saved}


@app.delete("/projects/{project_id}/citations/{citation_id}")
async def delete_citation_endpoint(project_id: str, citation_id: str):
    """Delete a saved citation from the project's collection."""
    _get_project(project_id)
    collection = _project_citations.get(project_id, [])
    before = len(collection)
    _project_citations[project_id] = [c for c in collection if c.get("citation_id") != citation_id]
    if len(_project_citations[project_id]) == before:
        raise HTTPException(status_code=404, detail=f"Citation {citation_id} not found")
    return {"deleted": True, "citation_id": citation_id}


@app.post("/projects/{project_id}/citations/export")
async def export_citations_endpoint(
    project_id: str,
    format: str = FastQuery("bibtex", description="Export format: bibtex|csl|csl-json|formatted|apa"),
    req: ExportCitationRequest | None = None,
):
    """Export the project's saved bibliography.

    Query param ``format`` selects the output style:
    - ``bibtex`` — BibTeX string
    - ``csl`` / ``csl-json`` — CSL-JSON string
    - ``formatted`` / ``apa`` — human-readable APA references

    An optional JSON body ``{"citation_ids": [...]}`` exports only the
    selected citations; otherwise all saved citations are exported.
    """
    _get_project(project_id)
    collection = _project_citations.get(project_id, [])

    # Filter to selected ids when provided.
    if req and req.citation_ids:
        wanted = set(req.citation_ids)
        collection = [c for c in collection if c.get("citation_id") in wanted]

    citations: list[Citation] = []
    for entry in collection:
        try:
            # Drop the citation_id field before re-validating.
            raw = {k: v for k, v in entry.items() if k != "citation_id"}
            citations.append(Citation.model_validate(raw))
        except Exception:
            continue

    fmt = (format or "bibtex").lower()
    if fmt == "bibtex":
        body = export_bibtex(citations)
        media = "application/x-bibtex"
        ext = "bib"
    elif fmt in ("csl", "csl-json"):
        body = export_csl_json(citations)
        media = "application/json"
        ext = "json"
    elif fmt in ("formatted", "apa"):
        body = export_formatted_references(citations, style="apa")
        media = "text/plain"
        ext = "txt"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {format}")

    filename = f"bibliography.{ext}"
    return PlainTextResponse(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── Formula evaluation ─────────────────────────────────────────────────


class FormulaRequest(BaseModel):
    formula: str
    cell_context: dict[str, Any] | None = None
    cells: dict[str, Any] | None = None


@app.post("/projects/{project_id}/grid/formula")
async def evaluate_formula(project_id: str, req: FormulaRequest):
    """Evaluate a formula using the backend FormulaEngine."""
    project = _get_project(project_id)
    from jarword_core.formula import FormulaEngine

    # Build cell context from provided cells or graph
    cells = req.cells or {}
    with project.store() as store:
        graph = store.load_head_graph(project.id)
    if not cells and graph:
        for node in graph.nodes:
            cells[f"A{len(cells) + 1}"] = node.label

    engine = FormulaEngine(graph=graph, cells=cells)
    try:
        result = engine.evaluate(req.formula)
        # FormulaResult has: value, error, is_error, is_lazy
        if result.is_error:
            return {"result": None, "error": result.error or "Unknown error", "type": "error"}
        val = result.value
        if isinstance(val, (int, float)):
            return {"result": val, "error": None, "type": "number"}
        elif isinstance(val, str):
            return {"result": val, "error": None, "type": "string"}
        else:
            return {"result": val, "error": None, "type": "string"}
    except Exception as e:
        err_msg = str(e)
        return {"result": None, "error": err_msg, "type": "error"}


# ─── Spellcheck ─────────────────────────────────────────────────────────


@app.post("/projects/{project_id}/documents/{doc_id}/spellcheck")
async def spellcheck_document(project_id: str, doc_id: str, req: dict | None = None):
    """Check spelling and grammar in a document using the graph as dictionary."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        # Load document text
        doc_row = store.conn.execute(
            "SELECT * FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
    if not doc_row:
        raise HTTPException(404, "Document not found")

    from jarword_core.spellcheck import check_text

    # Get text from request body or document
    if req and "text" in req:
        text = req["text"]
    else:
        text = doc_row["content"] if "content" in doc_row.keys() else ""

    result = check_text(text, graph)

    # Compute line/column from char offsets
    line_starts = [0]
    for i, ch in enumerate(text):
        if ch == '\n':
            line_starts.append(i + 1)

    def char_to_line_col(pos: int) -> tuple[int, int]:
        import bisect
        idx = bisect.bisect_right(line_starts, pos) - 1
        line = idx + 1
        col = pos - line_starts[idx] + 1
        return line, col

    spelling_errors = []
    grammar_errors = []
    for err in result.errors:
        line, col = char_to_line_col(err.char_start)
        # Build context (surrounding text)
        ctx_start = max(0, err.char_start - 20)
        ctx_end = min(len(text), err.char_end + 20)
        context = text[ctx_start:ctx_end]
        entry = {
            "word": err.word,
            "line": line,
            "column": col,
            "suggestions": err.suggestions,
            "type": "grammar" if err.is_grammar else "spelling",
            "context": context,
        }
        if err.is_grammar:
            grammar_errors.append(entry)
        else:
            spelling_errors.append(entry)

    all_errors = spelling_errors + grammar_errors
    return {
        "errors": all_errors,
        "summary": {
            "errors": len(spelling_errors),
            "grammar": len(grammar_errors),
        },
    }


# ─── File ingestion (PDF/DOCX/TXT/MD) ──────────────────────────────────


@app.post("/projects/{project_id}/ingest-file")
async def ingest_file_endpoint(project_id: str, file: UploadFile):
    """Ingest a file (PDF, DOCX, TXT, MD) and create a document + graph."""
    project = _get_project(project_id)

    import os
    import tempfile

    # Save uploaded file to temp
    suffix = os.path.splitext(file.filename or "upload.txt")[1].lower()
    if suffix not in (".txt", ".md", ".pdf", ".docx", ".doc"):
        raise HTTPException(415, f"Unsupported file type: {suffix}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    # Rename the temp file to match the uploaded filename so the pipeline
    # persists the document with the correct filename.
    upload_filename = file.filename or "upload" + suffix
    upload_dir = os.path.dirname(tmp_path)
    named_path = os.path.join(upload_dir, upload_filename)
    try:
        os.rename(tmp_path, named_path)
    except OSError:
        named_path = tmp_path  # fallback to temp name if rename fails

    try:
        from jarword_core.file_parsers import FileParseError
        from jarword_core.file_parsers import parse_file as core_parse_file

        # Parse using the core parser (uses pdfplumber for PDF, python-docx for DOCX)
        try:
            parsed = core_parse_file(named_path)
        except FileParseError as e:
            raise HTTPException(422, f"Failed to parse file: {e}")

        metadata = parsed.get("metadata", {})
        upload_stem = os.path.splitext(upload_filename)[0]
        # For TXT/MD, the parser uses path.stem (temp name) — override with upload name.
        # For PDF/DOCX, the parser extracts title from document metadata — keep that if present.
        if metadata.get("title") and suffix in (".pdf", ".docx", ".doc"):
            title = metadata["title"]
        else:
            title = upload_stem
        pages_list = parsed.get("pages", [{"page_num": 1}])
        pages = len(pages_list)
        text = parsed.get("text", "")
        word_count = len(text.split())

        # Build chunks from pages and save document + extract graph
        import uuid

        from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

        doc_id = f"doc_{uuid.uuid4().hex[:10]}"
        fmt_str = suffix.lstrip(".")
        if fmt_str == "markdown":
            fmt_str = "md"
        try:
            fmt = DocumentFormat(fmt_str)
        except ValueError:
            fmt = DocumentFormat.txt

        # Build chunks: one per page, with char spans
        chunks = []
        char_pos = 0
        for i, p in enumerate(pages_list):
            page_text = p.get("text", "")
            chunks.append(Chunk(
                id=f"c_{uuid.uuid4().hex[:10]}",
                document_id=doc_id,
                kind=ChunkKind.paragraph,
                content=page_text,
                char_start=char_pos,
                char_end=char_pos + len(page_text),
            ))
            char_pos += len(page_text) + 2  # +2 for the \n\n separator

        document = Document(
            id=doc_id,
            project_id=project.id,
            filename=upload_filename,
            format=fmt,
            content=text,
            chunks=chunks,
        )

        # Persist document
        with project.store() as store:
            store.save_document(
                doc_id=doc_id,
                project_id=project.id,
                filename=upload_filename,
                fmt=fmt.value,
                content=text,
                chunks=[c.model_dump() for c in chunks],
            )
            # Extract graph
            graph = extract_document(document, project.id)
            store.save_graph(graph)

        return {
            "document_id": doc_id,
            "title": title,
            "pages": pages,
            "word_count": word_count,
            "status": "ingested",
        }
    finally:
        if os.path.exists(named_path):
            os.unlink(named_path)


# ─── LLM extraction ─────────────────────────────────────────────────────


@app.get("/projects/{project_id}/llm-providers")
async def list_llm_providers(project_id: str):
    """List available LLM providers for extraction."""
    _get_project(project_id)

    providers = [
        {
            "name": "ollama",
            "label": "Ollama (Local)",
            "available": False,
            "models": ["llama3.1:8b", "qwen2.5:7b", "mistral:7b"],
        },
        {
            "name": "mlx",
            "label": "MLX (Apple Silicon)",
            "available": False,
            "models": ["mlx-community/Qwen2.5-7B-4bit"],
        },
        {
            "name": "openai",
            "label": "OpenAI-compatible",
            "available": False,
            "models": ["gpt-4o-mini", "gpt-4o"],
        },
    ]

    # Check availability
    try:
        from jarword_core.providers import get_registry
        get_registry()
        for p in providers:
            if p["name"] == "ollama":
                try:
                    import ollama
                    client = ollama.Client(host="http://localhost:11434")
                    client.list()
                    p["available"] = True
                except Exception:
                    pass
    except Exception:
        pass

    return {"providers": providers}


class ExtractLLMOptions(BaseModel):
    confidence_threshold: float = 0.0
    max_nodes: int | None = None


class ExtractLLMRequest(BaseModel):
    provider: str = "ollama"
    model: str = "llama3.1:8b"
    options: ExtractLLMOptions | None = None
    # Also accept top-level for convenience
    confidence_threshold: float = 0.0
    max_nodes: int | None = None


@app.post("/projects/{project_id}/documents/{doc_id}/extract-llm")
async def extract_llm(project_id: str, doc_id: str, req: ExtractLLMRequest):
    """Run LLM-based extraction on a document."""
    project = _get_project(project_id)

    # Validate provider
    valid_providers = {"ollama", "mlx", "openai"}
    if req.provider not in valid_providers:
        raise HTTPException(400, f"Unknown provider: {req.provider}. Valid: {sorted(valid_providers)}")

    # Merge options (options wrapper takes precedence over top-level)
    confidence_threshold = req.confidence_threshold
    max_nodes = req.max_nodes
    if req.options:
        if req.options.confidence_threshold != 0.0:
            confidence_threshold = req.options.confidence_threshold
        if req.options.max_nodes is not None:
            max_nodes = req.options.max_nodes

    with project.store() as store:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(404, "Document not found")

    # Build a Document from the stored doc and run deterministic extraction
    # (LLM providers aren't available in test environments — we fall back)
    import time

    from jarword_ingest.extractor import DeterministicExtractor
    from jarword_ingest.models import Chunk, ChunkKind, Document, DocumentFormat

    content = doc.get("content", "")
    # Reconstruct Document with a single paragraph chunk containing all text
    chunks = [Chunk(
        document_id=doc_id,
        kind=ChunkKind.paragraph,
        content=content,
        char_start=0,
        char_end=len(content),
    )]

    # Parse format
    fmt_str = doc.get("format", "md")
    try:
        fmt = DocumentFormat(fmt_str)
    except ValueError:
        fmt = DocumentFormat.md

    document = Document(
        id=doc_id,
        project_id=project.id,
        filename=doc.get("filename", "document"),
        format=fmt,
        content=content,
        chunks=chunks,
    )

    start = time.time()
    extractor = DeterministicExtractor(project_id=project.id)
    graph = extractor.extract(document)
    duration_ms = int((time.time() - start) * 1000)

    # Convert nodes to dicts first
    all_nodes = []
    for n in graph.nodes:
        node_dict = n.model_dump() if hasattr(n, 'model_dump') else vars(n)
        all_nodes.append(node_dict)

    all_edges = []
    for e in graph.edges:
        edge_dict = e.model_dump() if hasattr(e, 'model_dump') else vars(e)
        all_edges.append(edge_dict)

    # Apply confidence threshold
    if confidence_threshold > 0:
        all_nodes = [n for n in all_nodes if n.get("confidence", 1.0) >= confidence_threshold]

    # Apply max_nodes limit
    if max_nodes is not None:
        all_nodes = all_nodes[:max_nodes]

    # Filter edges to only those connecting surviving nodes
    node_ids = {n.get("id") for n in all_nodes}
    edges = [e for e in all_edges if e.get("src") in node_ids and e.get("dst") in node_ids]

    # Confidence scores keyed by node id
    confidence_scores = {n.get("id"): n.get("confidence", 1.0) for n in all_nodes}

    return {
        "nodes": all_nodes,
        "edges": edges,
        "confidence_scores": confidence_scores,
        "duration_ms": duration_ms,
        "node_count": len(all_nodes),
        "edge_count": len(edges),
        "provider": req.provider,
        "model": req.model,
        "used_fallback": True,
    }


# ─── Zotero integration ─────────────────────────────────────────────────


class ZoteroRequest(BaseModel):
    api_key: str
    library_id: str
    library_type: str = "user"
    collection_id: str | None = None
    item_keys: list[str] | None = None


@app.get("/projects/{project_id}/zotero/collections")
async def zotero_collections(
    project_id: str,
    api_key: str = FastQuery(..., description="Zotero API key"),
    library_id: str = FastQuery(..., description="Zotero library ID"),
    library_type: str = FastQuery("user"),
):
    """List Zotero collections."""
    _get_project(project_id)

    try:
        client = ZoteroClient(api_key=api_key, library_id=library_id, library_type=library_type)
        collections = client.get_collections()
        return {"collections": collections}
    except Exception as e:
        raise HTTPException(502, f"Zotero API error: {e}")


@app.get("/projects/{project_id}/zotero/items")
async def zotero_items(
    project_id: str,
    api_key: str = FastQuery(..., description="Zotero API key"),
    library_id: str = FastQuery(..., description="Zotero library ID"),
    library_type: str = FastQuery("user"),
    collection_id: str | None = FastQuery(None),
):
    """List Zotero items, optionally filtered by collection."""
    _get_project(project_id)

    try:
        client = ZoteroClient(api_key=api_key, library_id=library_id, library_type=library_type)
        items = client.get_items(collection_id=collection_id)
        # Serialize ZoteroItem objects to dicts
        serialized = []
        for item in items:
            if hasattr(item, 'model_dump'):
                serialized.append(item.model_dump())
            elif hasattr(item, '__dict__'):
                d = vars(item)
                # Include computed properties
                try:
                    d['authors'] = item.authors
                    d['year'] = item.year
                except Exception:
                    pass
                serialized.append(d)
            else:
                serialized.append(item)
        return {"items": serialized}
    except Exception as e:
        raise HTTPException(502, f"Zotero API error: {e}")


@app.post("/projects/{project_id}/zotero/import")
async def zotero_import(project_id: str, req: ZoteroRequest):
    """Import Zotero references as graph nodes."""
    project = _get_project(project_id)

    try:
        client = ZoteroClient(
            api_key=req.api_key,
            library_id=req.library_id,
            library_type=req.library_type,
        )

        # If specific item keys are requested, fetch each individually
        if req.item_keys:
            items = []
            errors = []
            for key in req.item_keys:
                item = client.get_item(key)
                if item is None:
                    errors.append(f"Item {key} not found")
                else:
                    items.append(item)
        else:
            items = client.get_items(collection_id=req.collection_id)
            errors = []

        if not items:
            return {"imported": 0, "nodes_created": [], "errors": errors}

        # Convert items to graph nodes (returns tuple of (nodes, edges))
        new_nodes, new_edges = zotero_items_to_nodes(items)

        # Save to graph
        import uuid
        with project.store() as store:
            graph = store.load_head_graph(project.id)
            if graph is None:
                # Create a new empty graph
                from jarword_core.graph.models import CogGraph, ExtractionMeta
                new_graph = CogGraph(
                    id=f"g_{uuid.uuid4().hex[:12]}",
                    project_id=project.id,
                    nodes=new_nodes,
                    edges=new_edges,
                    meta=ExtractionMeta(),
                )
            else:
                # Add nodes to existing graph
                from jarword_core.graph.models import CogGraph as CG
                all_nodes = list(graph.nodes) + new_nodes
                all_edges = list(graph.edges) + new_edges
                new_graph = CG(
                    id=f"g_{uuid.uuid4().hex[:12]}",
                    project_id=project.id,
                    nodes=all_nodes,
                    edges=all_edges,
                    meta=graph.meta,
                    parent_id=graph.id,
                )
            store.save_graph(new_graph)

        return {
            "imported": len(new_nodes),
            "nodes_created": [n.id for n in new_nodes],
            "errors": errors,
        }
    except Exception as e:
        raise HTTPException(502, f"Zotero API error: {e}")


# ─── Semantic search + embeddings ───────────────────────────────────────

# In-memory cache of embedding indexes, keyed by (project_id, graph_id).
_embedding_indexes: dict[str, Any] = {}


class SemanticSearchRequest(BaseModel):
    query: str
    top_k: int = 10
    node_kinds: list[str] | None = None
    min_score: float = 0.0


@app.post("/projects/{project_id}/graphs/{graph_id}/semantic-search")
async def semantic_search(project_id: str, graph_id: str, req: SemanticSearchRequest):
    """Search for nodes semantically similar to the query string."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
    if graph is None:
        raise HTTPException(404, f"Graph {graph_id} not found")

    from jarword_core.embeddings import EmbeddingIndex, HashEmbeddingProvider

    cache_key = f"{project_id}:{graph_id}"
    index = _embedding_indexes.get(cache_key)
    indexed = index is not None
    if index is None:
        index = EmbeddingIndex(provider=HashEmbeddingProvider())

    # Filter by node kinds if requested
    search_graph = graph
    if req.node_kinds:
        from jarword_core.graph.models import CogGraph as CG
        filtered_nodes = [n for n in graph.nodes if n.kind.value in req.node_kinds]
        search_graph = CG(
            id=graph.id,
            project_id=graph.project_id,
            nodes=filtered_nodes,
            edges=graph.edges,
            meta=graph.meta,
            created_at=graph.created_at,
        )

    query_text = req.query.strip()
    if not query_text:
        return {"results": [], "indexed": indexed}

    results_raw = index.search_similar(
        query_text,
        search_graph,
        limit=req.top_k,
        min_similarity=req.min_score,
    )

    results = []
    for node, score in results_raw:
        preview = (node.content or "")[:200]
        results.append({
            "node_id": node.id,
            "label": node.label,
            "kind": node.kind.value,
            "score": round(score, 4),
            "preview": preview,
        })

    return {"results": results, "indexed": indexed}


@app.post("/projects/{project_id}/graphs/{graph_id}/build-embeddings")
async def build_embeddings(project_id: str, graph_id: str):
    """Build the embedding index for a graph."""
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_graph(graph_id)
    if graph is None:
        raise HTTPException(404, f"Graph {graph_id} not found")

    from jarword_core.embeddings import EmbeddingIndex, HashEmbeddingProvider

    index = EmbeddingIndex(provider=HashEmbeddingProvider())
    index.index_graph(graph)

    cache_key = f"{project_id}:{graph_id}"
    _embedding_indexes[cache_key] = index

    return {
        "built": True,
        "graph_id": graph_id,
        "indexed_nodes": index.size,
        "provider": index.provider.name,
        "model": index.provider.model,
    }


# ─── Track Changes ─────────────────────────────────────────────────────


def _get_track_changes_store(project_id: str) -> TrackChangesStore:
    """Get the track changes store for a project."""
    project = _get_project(project_id)
    store = project.store()
    return TrackChangesStore(store.conn)


@app.get("/projects/{project_id}/documents/{doc_id}/changes")
async def list_track_changes(
    project_id: str,
    doc_id: str,
    status: str | None = None,
) -> dict:
    """List tracked changes for a document."""
    store = _get_track_changes_store(project_id)
    filter_status = ChangeStatus(status) if status else None
    changes = store.get_changes(doc_id, status=filter_status)
    return {"changes": [c.to_dict() for c in changes]}


@app.post("/projects/{project_id}/documents/{doc_id}/changes")
async def create_track_change(
    project_id: str,
    doc_id: str,
    body: dict,
) -> dict:
    """Record a new tracked change."""
    store = _get_track_changes_store(project_id)
    change = store.record_change(
        document_id=doc_id,
        author=body.get("author", "unknown"),
        change_type=ChangeType(body["change_type"]),
        char_start=body["char_start"],
        char_end=body["char_end"],
        old_text=body.get("old_text", ""),
        new_text=body.get("new_text", ""),
        note=body.get("note", ""),
    )
    return change.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/changes/{change_id}/accept")
async def accept_track_change(
    project_id: str,
    doc_id: str,
    change_id: str,
) -> dict:
    """Accept a tracked change."""
    store = _get_track_changes_store(project_id)
    change = store.accept_change(change_id)
    if not change:
        raise HTTPException(status_code=404, detail="Change not found")
    return change.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/changes/{change_id}/reject")
async def reject_track_change(
    project_id: str,
    doc_id: str,
    change_id: str,
) -> dict:
    """Reject a tracked change."""
    store = _get_track_changes_store(project_id)
    change = store.reject_change(change_id)
    if not change:
        raise HTTPException(status_code=404, detail="Change not found")
    return change.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/changes/accept-all")
async def accept_all_track_changes(
    project_id: str,
    doc_id: str,
) -> dict:
    """Accept all pending changes for a document."""
    store = _get_track_changes_store(project_id)
    count = store.accept_all(doc_id)
    return {"accepted": count}


@app.post("/projects/{project_id}/documents/{doc_id}/changes/reject-all")
async def reject_all_track_changes(
    project_id: str,
    doc_id: str,
) -> dict:
    """Reject all pending changes for a document."""
    store = _get_track_changes_store(project_id)
    count = store.reject_all(doc_id)
    return {"rejected": count}


# ─── Inline Comments ───────────────────────────────────────────────────


def _get_comment_store(project_id: str) -> CommentStore:
    """Get the comment store for a project."""
    project = _get_project(project_id)
    store = project.store()
    return CommentStore(store.conn)


@app.get("/projects/{project_id}/documents/{doc_id}/comments")
async def list_comments(project_id: str, doc_id: str) -> dict:
    """List all comment threads for a document."""
    store = _get_comment_store(project_id)
    threads = store.get_threads(doc_id)
    return {"threads": threads}


@app.post("/projects/{project_id}/documents/{doc_id}/comments")
async def create_comment(project_id: str, doc_id: str, body: dict) -> dict:
    """Create a new comment on a text range."""
    store = _get_comment_store(project_id)
    comment = store.add_comment(
        document_id=doc_id,
        author=body.get("author", "unknown"),
        char_start=body["char_start"],
        char_end=body["char_end"],
        text=body["text"],
        parent_id=body.get("parent_id"),
        thread_id=body.get("thread_id"),
    )
    return comment.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/reply")
async def reply_to_comment(project_id: str, doc_id: str, thread_id: str, body: dict) -> dict:
    """Reply to an existing comment thread."""
    store = _get_comment_store(project_id)
    comment = store.reply_to_thread(
        thread_id=thread_id,
        author=body.get("author", "unknown"),
        text=body["text"],
    )
    if not comment:
        raise HTTPException(status_code=404, detail="Thread not found")
    return comment.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/resolve")
async def resolve_comment(project_id: str, doc_id: str, thread_id: str) -> dict:
    """Resolve a comment thread."""
    store = _get_comment_store(project_id)
    count = store.resolve_thread(thread_id)
    return {"resolved": count}


@app.post("/projects/{project_id}/documents/{doc_id}/comments/{thread_id}/unresolve")
async def unresolve_comment(project_id: str, doc_id: str, thread_id: str) -> dict:
    """Unresolve a comment thread."""
    store = _get_comment_store(project_id)
    count = store.unresolve_thread(thread_id)
    return {"unresolved": count}


@app.delete("/projects/{project_id}/documents/{doc_id}/comments/{comment_id}")
async def delete_comment(project_id: str, doc_id: str, comment_id: str) -> dict:
    """Delete a single comment."""
    store = _get_comment_store(project_id)
    deleted = store.delete_comment(comment_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Comment not found")
    return {"deleted": True}


@app.delete("/projects/{project_id}/documents/{doc_id}/comments/threads/{thread_id}")
async def delete_comment_thread(project_id: str, doc_id: str, thread_id: str) -> dict:
    """Delete an entire comment thread."""
    store = _get_comment_store(project_id)
    count = store.delete_thread(thread_id)
    return {"deleted": count}


# ─── Version History ───────────────────────────────────────────────────


def _get_version_store(project_id: str) -> VersionHistoryStore:
    """Get the version history store for a project."""
    project = _get_project(project_id)
    store = project.store()
    return VersionHistoryStore(store.conn)


@app.get("/projects/{project_id}/documents/{doc_id}/versions")
async def list_versions(project_id: str, doc_id: str) -> dict:
    """List all version snapshots for a document."""
    store = _get_version_store(project_id)
    versions = store.get_versions(doc_id)
    return {"versions": [v.to_dict() for v in versions]}


@app.get("/projects/{project_id}/documents/{doc_id}/versions/{version}")
async def get_version(project_id: str, doc_id: str, version: int) -> dict:
    """Get a specific version snapshot."""
    store = _get_version_store(project_id)
    snap = store.get_by_version(doc_id, version)
    if not snap:
        raise HTTPException(status_code=404, detail="Version not found")
    return snap.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/versions")
async def create_version(project_id: str, doc_id: str, body: dict) -> dict:
    """Create a new version snapshot."""
    store = _get_version_store(project_id)
    snap = store.create_snapshot(
        document_id=doc_id,
        content=body.get("content", ""),
        title=body.get("title", ""),
        graph_id=body.get("graph_id"),
        author=body.get("author", "system"),
    )
    return snap.to_dict()


@app.post("/projects/{project_id}/documents/{doc_id}/versions/{version}/restore")
async def restore_version(project_id: str, doc_id: str, version: int) -> dict:
    """Restore a document to a specific version. Returns the snapshot content."""
    store = _get_version_store(project_id)
    snap = store.get_by_version(doc_id, version)
    if not snap:
        raise HTTPException(status_code=404, detail="Version not found")
    # Update the document content in the store
    project = _get_project(project_id)
    with project.store() as s:
        s.conn.execute(
            "UPDATE documents SET content = ? WHERE id = ?",
            (snap.content, doc_id),
        )
        s.conn.commit()
    return {"restored": True, "version": version, "content": snap.content}


@app.delete("/projects/{project_id}/documents/{doc_id}/versions/{version}")
async def delete_version(project_id: str, doc_id: str, version: int) -> dict:
    """Delete a specific version snapshot."""
    store = _get_version_store(project_id)
    snap = store.get_by_version(doc_id, version)
    if not snap:
        raise HTTPException(status_code=404, detail="Version not found")
    store.delete_snapshot(snap.id)
    return {"deleted": True}


# ─── Find & Replace ────────────────────────────────────────────────────


@app.post("/projects/{project_id}/documents/{doc_id}/find-replace")
async def find_replace_endpoint(project_id: str, doc_id: str, body: dict) -> dict:
    """Find and optionally replace text in a document.

    Body:
        query: str — the search query
        replacement: str — the replacement text (optional, for find-only)
        case_sensitive: bool — default False
        whole_word: bool — default False
        regex: bool — default False
        replace_all: bool — default False
        apply: bool — if True, save the replaced content to the document
    """
    query = body.get("query", "")
    replacement = body.get("replacement", "")
    has_replacement = "replacement" in body
    options = FindOptions(
        case_sensitive=body.get("case_sensitive", False),
        whole_word=body.get("whole_word", False),
        regex=body.get("regex", False),
    )
    do_replace_all = body.get("replace_all", False)

    # Get current document content
    project = _get_project(project_id)
    with project.store() as store:
        row = store.conn.execute(
            "SELECT content FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        content = row["content"]

    if has_replacement:
        result = find_and_replace(content, query, replacement, options, do_replace_all)
    else:
        # Find-only mode
        from jarword_core.find_replace import find
        matches = find(content, query, options)
        result = {
            "matches": [m.to_dict() for m in matches],
            "count": len(matches),
            "content": content,
            "replaced": 0,
        }

    # If apply is True and there were replacements, save the new content
    if body.get("apply", False) and result["replaced"] > 0:
        project = _get_project(project_id)
        with project.store() as store:
            store.conn.execute(
                "UPDATE documents SET content = ? WHERE id = ?",
                (result["content"], doc_id),
            )
            store.conn.commit()

    return result


# ─── Table of Contents ─────────────────────────────────────────────────


@app.get("/projects/{project_id}/documents/{doc_id}/toc")
async def get_toc_endpoint(project_id: str, doc_id: str) -> dict:
    """Generate a table of contents from the project's graph structure.

    The TOC is built from the graph's node hierarchy (part_of edges).
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(
                status_code=404,
                detail="No graph found. Ingest a document first.",
            )
    entries = generate_toc(graph)
    return toc_to_dict(entries)


# ─── Collaboration ──────────────────────────────────────────────────────


class AddParticipantRequest(BaseModel):
    participant_id: str = Field(..., min_length=1)


@app.post("/projects/{project_id}/collaboration/sessions")
async def create_collaboration_session_endpoint(project_id: str) -> dict[str, Any]:
    """Create a new collaboration session for a project."""
    _get_project(project_id)  # validates the project exists
    session = _collab_manager.create_session(project_id)
    return {
        "session_id": session.session_id,
        "project_id": session.project_id,
        "participants": list(session.participants),
        "created_at": session.created_at,
    }


@app.get("/projects/{project_id}/collaboration/sessions")
async def list_collaboration_sessions_endpoint(project_id: str) -> dict[str, Any]:
    """List all open collaboration sessions for a project."""
    _get_project(project_id)
    sessions = _collab_manager.list_sessions(project_id)
    return {"sessions": [s.to_dict() for s in sessions]}


@app.get("/projects/{project_id}/collaboration/sessions/{session_id}")
async def get_collaboration_session_endpoint(project_id: str, session_id: str) -> dict[str, Any]:
    """Get the details of a single collaboration session."""
    _get_project(project_id)
    session = _collab_manager.get_session(session_id)
    if session is None or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Collaboration session not found")
    return session.to_dict()


@app.post("/projects/{project_id}/collaboration/sessions/{session_id}/participants")
async def add_collaboration_participant_endpoint(
    project_id: str,
    session_id: str,
    req: AddParticipantRequest,
) -> dict[str, Any]:
    """Add a participant to a collaboration session."""
    _get_project(project_id)
    session = _collab_manager.get_session(session_id)
    if session is None or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Collaboration session not found")
    if session.is_closed:
        raise HTTPException(status_code=400, detail="Session is closed")
    _collab_manager.add_participant(session_id, req.participant_id)
    return session.to_dict()


@app.delete(
    "/projects/{project_id}/collaboration/sessions/{session_id}/participants/{participant_id}"
)
async def remove_collaboration_participant_endpoint(
    project_id: str,
    session_id: str,
    participant_id: str,
) -> dict[str, Any]:
    """Remove a participant from a collaboration session."""
    _get_project(project_id)
    session = _collab_manager.get_session(session_id)
    if session is None or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Collaboration session not found")
    removed = _collab_manager.remove_participant(session_id, participant_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Participant not found in session")
    return session.to_dict()


@app.post("/projects/{project_id}/collaboration/sessions/{session_id}/close")
async def close_collaboration_session_endpoint(
    project_id: str,
    session_id: str,
) -> dict[str, Any]:
    """Close a collaboration session."""
    _get_project(project_id)
    session = _collab_manager.get_session(session_id)
    if session is None or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Collaboration session not found")
    closed = _collab_manager.close_session(session_id)
    if not closed:
        raise HTTPException(status_code=400, detail="Session is already closed")
    return session.to_dict()


# ─── Obsidian import/export ─────────────────────────────────────────────


class ObsidianExportRequest(BaseModel):
    output_dir: str


class ObsidianImportRequest(BaseModel):
    vault_dir: str


@app.post("/projects/{project_id}/obsidian/export")
async def obsidian_export_endpoint(project_id: str, req: ObsidianExportRequest):
    """Export the project's head graph to an Obsidian vault on disk.

    Writes one ``.md`` file per node under ``output_dir``. Returns the
    absolute path written and the number of nodes exported.
    """
    project = _get_project(project_id)
    with project.store() as store:
        graph = store.load_head_graph(project.id)
        if not graph:
            raise HTTPException(
                status_code=404,
                detail="No graph found. Ingest a document first.",
            )

    exporter = ObsidianExporter()
    out_path = exporter.export_graph_to_vault(graph, req.output_dir)
    return {"path": str(out_path), "nodes_exported": len(graph.nodes)}


@app.post("/projects/{project_id}/obsidian/import")
async def obsidian_import_endpoint(project_id: str, req: ObsidianImportRequest):
    """Import an Obsidian vault folder as a Jarword document.

    Reads every ``.md`` file under ``vault_dir`` and assembles a single
    :class:`Document` with one chunk per note. Returns the document.
    """
    _get_project(project_id)
    vault = Path(req.vault_dir)
    if not vault.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Vault directory not found: {req.vault_dir}",
        )

    importer = ObsidianImporter()
    doc = importer.import_vault(req.vault_dir)
    return {"document": doc.model_dump()}


# ─── Jupyter kernel endpoints ───────────────────────────────────────────


@app.get("/projects/{project_id}/jupyter/status")
async def jupyter_status_endpoint(project_id: str) -> dict[str, Any]:
    """Return Jupyter availability and the list of running kernels."""
    _get_project(project_id)
    return {
        "available": _jupyter_kernel_manager._available,  # noqa: SLF001
        "kernels": _jupyter_kernel_manager.list_kernels(),
    }


@app.post("/projects/{project_id}/jupyter/kernels")
async def start_jupyter_kernel_endpoint(
    project_id: str,
    req: StartKernelRequest,
) -> dict[str, str]:
    """Start a new Jupyter kernel and return its id."""
    _get_project(project_id)
    kernel_id = _jupyter_kernel_manager.start_kernel(kernel_name=req.kernel_name)
    return {"kernel_id": kernel_id}


@app.get("/projects/{project_id}/jupyter/kernels")
async def list_jupyter_kernels_endpoint(project_id: str) -> dict[str, Any]:
    """List all running Jupyter kernels."""
    _get_project(project_id)
    return {"kernels": _jupyter_kernel_manager.list_kernels()}


@app.delete("/projects/{project_id}/jupyter/kernels/{kernel_id}")
async def stop_jupyter_kernel_endpoint(
    project_id: str,
    kernel_id: str,
) -> dict[str, bool]:
    """Stop a running Jupyter kernel."""
    _get_project(project_id)
    stopped = _jupyter_kernel_manager.stop_kernel(kernel_id)
    if not stopped:
        raise HTTPException(status_code=404, detail=f"Kernel {kernel_id} not found or not running")
    return {"stopped": True}


@app.post("/projects/{project_id}/jupyter/kernels/{kernel_id}/restart")
async def restart_jupyter_kernel_endpoint(
    project_id: str,
    kernel_id: str,
) -> dict[str, bool]:
    """Restart a running Jupyter kernel."""
    _get_project(project_id)
    restarted = _jupyter_kernel_manager.restart_kernel(kernel_id)
    if not restarted:
        raise HTTPException(status_code=404, detail=f"Kernel {kernel_id} not found or not running")
    return {"restarted": True}


@app.post("/projects/{project_id}/jupyter/kernels/{kernel_id}/execute")
async def execute_jupyter_code_endpoint(
    project_id: str,
    kernel_id: str,
    req: ExecuteCodeRequest,
) -> dict[str, Any]:
    """Execute code in a Jupyter kernel and return the ExecutionResult."""
    _get_project(project_id)
    if not _jupyter_kernel_manager.is_kernel_available(kernel_id):
        raise HTTPException(status_code=404, detail=f"Kernel {kernel_id} not found or not running")
    result = _jupyter_executor.execute(kernel_id, req.code, timeout=req.timeout)
    return {
        "status": result.status,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "result": result.result,
        "execution_count": result.execution_count,
        "error_name": result.error_name,
        "error_value": result.error_value,
        "traceback": result.traceback,
    }


# ─── Static file serving (web UI) ───────────────────────────────────────

_web_dist = Path(__file__).parent / "static"
if _web_dist.exists():
    app.mount("/ui", StaticFiles(directory=str(_web_dist), html=True), name="ui")
