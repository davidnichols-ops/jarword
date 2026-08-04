"""Wordis local FastAPI server.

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
import tempfile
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

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi import Query as FastQuery
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from wordis_core.doc_sync import (
    DocToGraphSync,
    GraphToDocSync,
    SyncConflict,
    SyncResult,
)
from wordis_core.events import Event, EventKind, get_bus
from wordis_core.explanation import ExplanationEngine
from wordis_core.exporters import (
    export_graph_to_csv,
    export_graph_to_html,
    export_graph_to_json,
    export_graph_to_latex,
    export_graph_to_markdown,
    export_graph_to_mermaid,
)
from wordis_core.graph.models import CogGraph, GraphPatch, NodeKind
from wordis_core.graph.patch import PatchRejectedError, apply_patch, diff_graphs
from wordis_core.graph.view import GraphView
from wordis_core.graph_operations import (
    GraphOperationError,
    extract_subgraph,
    merge_nodes,
    split_node,
)
from wordis_core.orchestrator import CognitiveOrchestrator
from wordis_core.project import Project, create_project
from wordis_core.query import Query
from wordis_core.templates import Template, TemplateSection, default_registry
from wordis_core.temporal import TemporalIndex, TemporalQuery
from wordis_ingest.pipeline import ingest_file, ingest_file_streaming, ingest_text

from wordis_server.gdrive_api import configure_app as configure_gdrive
from wordis_server.gdrive_api import get_cors_origins, set_project_resolver
from wordis_server.jobs import JobStatus, job_manager

# ─── App setup ──────────────────────────────────────────────────────────

app = FastAPI(
    title="Wordis",
    description="Local-first cognitive computing environment. Optimizes understanding.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] + get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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


class ProjectInfo(BaseModel):
    id: str
    name: str
    path: str
    created_at: str


# ─── Project endpoints ──────────────────────────────────────────────────

@app.post("/projects", response_model=ProjectInfo)
async def create_project_endpoint(req: CreateProjectRequest):
    """Create a new Wordis project."""
    project = create_project(req.path, req.name)
    _projects_by_id[project.id] = project
    bus.publish(Event(kind=EventKind.project_created, payload={"project_id": project.id, "path": req.path}))
    return ProjectInfo(id=project.id, name=project.name, path=project.path, created_at=project.created_at)


@app.get("/projects", response_model=list[ProjectInfo])
async def list_projects_endpoint():
    """List all open projects."""
    return [
        ProjectInfo(id=p.id, name=p.name, path=p.path, created_at=p.created_at)
        for p in _projects_by_id.values()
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
        "name": "Wordis",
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

        from wordis_core.temporal import diff_graphs_temporal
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

    from wordis_core.chat import ChatContext, create_chat_controller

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
        "author": "Wordis Team",
        "homepage": "https://github.com/davidnichols-ops/jarvis-word",
    },
    {
        "id": "auto-tag",
        "name": "Auto Tagger",
        "description": "Automatically tags nodes with semantic labels based on content.",
        "version": "0.3.1",
        "author": "Wordis Team",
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
        "author": "Wordis Team",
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


# ─── Static file serving (web UI) ───────────────────────────────────────

_web_dist = Path(__file__).parent / "static"
if _web_dist.exists():
    app.mount("/ui", StaticFiles(directory=str(_web_dist), html=True), name="ui")
