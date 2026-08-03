"""The ingestion pipeline — raw information → structured cognition.

Pipeline stages:
1. Parse: raw file → Document (with span-tracked Chunks)
2. Extract: Document → CogGraph (nodes, edges, provenance)
3. Persist: Document + CogGraph → SQLite store

This is the deterministic substrate. No LLM. The pipeline is the winning
primitive — provenance threads through every stage.

For large files (megabytes+), use `ingest_file_streaming` which:
- Reads files in blocks (not all at once)
- Processes chunks in batches
- Writes to SQLite in batched transactions
- Reports progress via a callback
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from wordis_core.events import Event, EventBus, EventKind, get_bus
from wordis_core.graph.models import CogGraph, Edge, EdgeKind, Node, NodeKind
from wordis_core.project import Project

from wordis_ingest.extractor import DeterministicExtractor, extract_document
from wordis_ingest.models import Chunk, ChunkKind, Document
from wordis_ingest.parsers import parse_file, stream_parse_file

# Batch size for streaming extraction — process N chunks at a time
_BATCH_SIZE = 100


def ingest_file(path: str | Path, project: Project, bus: EventBus | None = None) -> tuple[Document, CogGraph]:
    """Ingest a single file: parse → extract → persist.

    Returns (document, graph). Publishes events on the bus.
    """
    bus = bus or get_bus()
    store = project.store()

    # Stage 1: Parse
    document = parse_file(path, project.id)
    bus.publish(Event(kind=EventKind.document_parsed, payload={
        "document_id": document.id, "filename": document.filename,
        "chunks": document.chunk_count,
    }))

    # Persist document
    store.save_document(
        doc_id=document.id,
        project_id=project.id,
        filename=document.filename,
        fmt=document.format.value,
        content=document.content,
        chunks=[c.model_dump() for c in document.chunks],
    )
    bus.publish(Event(kind=EventKind.document_created, payload={
        "document_id": document.id, "filename": document.filename,
    }))

    # Stage 2: Extract
    graph = extract_document(document, project.id)
    bus.publish(Event(kind=EventKind.graph_extracted, payload={
        "graph_id": graph.id, "document_id": document.id,
        "nodes": graph.node_count(), "edges": graph.edge_count(),
    }))

    # Stage 3: Persist graph
    store.save_graph(graph)
    bus.publish(Event(kind=EventKind.graph_saved, payload={
        "graph_id": graph.id, "project_id": project.id,
    }))

    store.close()
    return document, graph


def ingest_text(content: str, filename: str, project: Project,
                fmt: str = "txt", bus: EventBus | None = None) -> tuple[Document, CogGraph]:
    """Ingest raw text content directly (no file needed)."""
    bus = bus or get_bus()
    store = project.store()

    # Parse based on format
    from wordis_ingest.parsers import parse_json, parse_md, parse_txt
    if fmt == "md":
        document = parse_md(content, filename, project.id)
    elif fmt == "json":
        document = parse_json(content, filename, project.id)
    else:
        document = parse_txt(content, filename, project.id)

    bus.publish(Event(kind=EventKind.document_parsed, payload={
        "document_id": document.id, "filename": document.filename,
        "chunks": document.chunk_count,
    }))

    store.save_document(
        doc_id=document.id, project_id=project.id,
        filename=document.filename, fmt=document.format.value,
        content=document.content,
        chunks=[c.model_dump() for c in document.chunks],
    )
    bus.publish(Event(kind=EventKind.document_created, payload={
        "document_id": document.id, "filename": document.filename,
    }))

    graph = extract_document(document, project.id)
    bus.publish(Event(kind=EventKind.graph_extracted, payload={
        "graph_id": graph.id, "nodes": graph.node_count(), "edges": graph.edge_count(),
    }))

    store.save_graph(graph)
    bus.publish(Event(kind=EventKind.graph_saved, payload={
        "graph_id": graph.id, "project_id": project.id,
    }))
    store.close()
    return document, graph


# ─── Streaming ingestion for large files ────────────────────────────────


def ingest_file_streaming(
    path: str | Path,
    project: Project,
    bus: EventBus | None = None,
    on_progress: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Document, CogGraph]:
    """Stream-ingest a large file: parse → batch extract → batch persist.

    This is the megabyte-scale ingestion path. It:
    1. Stream-parses the file (reads in 64KB blocks)
    2. Processes chunks in batches of _BATCH_SIZE
    3. Extracts nodes/edges incrementally per batch
    4. Writes to SQLite in batched transactions
    5. Reports progress via on_progress callback

    The progress callback receives a dict with:
    - chunks_processed: int
    - total_chunks: int | None (None if unknown)
    - nodes_extracted: int
    - edges_extracted: int
    - bytes_processed: int
    - phase: "parsing" | "extracting" | "persisting" | "done"

    Returns (document, graph) like ingest_file.
    """
    bus = bus or get_bus()
    store = project.store()
    path = Path(path)

    # ── Stage 1: Stream-parse ──────────────────────────────────────────
    document, chunk_iter = stream_parse_file(path, project.id)
    is_streaming = document.metadata.get("streaming") is not None

    # Read file content for storage (for streaming docs, we read it here
    # rather than during parsing — this is a single read for SQLite storage)
    if is_streaming:
        document.content = path.read_text(encoding="utf-8")
        # For streaming docs, chunks start empty — we'll append as we process
    else:
        # Small file fallback: doc.chunks is already populated.
        # We must NOT append to it while iterating (would cause infinite loop).
        # Materialize the iterator first.
        chunk_iter = iter(list(chunk_iter))

    bus.publish(Event(kind=EventKind.document_parsed, payload={
        "document_id": document.id, "filename": document.filename,
        "streaming": True, "file_size": path.stat().st_size,
    }))

    # ── Stage 2: Extract ───────────────────────────────────────────────
    # Collect all chunks first, then use the full extractor (which has
    # math paper support, theorem detection, cross-refs, etc.)
    extractor = DeterministicExtractor(project.id)
    all_nodes: list[Node] = []
    all_edges: list[Edge] = []
    chunks_processed = 0
    total_bytes = 0
    file_size = path.stat().st_size

    all_chunks: list[Chunk] = []

    for chunk in chunk_iter:
        all_chunks.append(chunk)
        if is_streaming:
            document.chunks.append(chunk)
        chunks_processed += 1
        total_bytes = chunk.char_end

        # Report progress during chunk collection
        if on_progress and chunks_processed % 100 == 0:
            on_progress({
                "phase": "parsing",
                "chunks_processed": chunks_processed,
                "nodes_extracted": 0,
                "edges_extracted": 0,
                "bytes_processed": total_bytes,
                "file_size": file_size,
                "progress_pct": round((total_bytes / file_size) * 100, 1) if file_size else 0,
            })

    # Set document chunks and run the full extractor
    document.chunks = all_chunks
    graph_result = extractor.extract(document)
    all_nodes = graph_result.nodes
    all_edges = graph_result.edges

    if on_progress:
        on_progress({
            "phase": "persisting",
            "chunks_processed": chunks_processed,
            "nodes_extracted": len(all_nodes),
            "edges_extracted": len(all_edges),
            "bytes_processed": total_bytes,
            "file_size": file_size,
            "progress_pct": 100.0 if file_size else 0,
        })

    # ── Stage 3: Persist ───────────────────────────────────────────────
    from wordis_core.graph.models import ExtractionMeta

    meta = ExtractionMeta(
        model="deterministic",
        provider="deterministic",
        method="deterministic",
        prompt_id="deterministic:v1",
    )

    graph = CogGraph(
        project_id=project.id,
        document_ids=[document.id],
        nodes=all_nodes,
        edges=all_edges,
        meta=meta,
    )

    store.save_document(
        doc_id=document.id, project_id=project.id,
        filename=document.filename, fmt=document.format.value,
        content=document.content,
        chunks=[c.model_dump() for c in document.chunks],
    )
    bus.publish(Event(kind=EventKind.document_created, payload={
        "document_id": document.id, "filename": document.filename,
    }))

    bus.publish(Event(kind=EventKind.graph_extracted, payload={
        "graph_id": graph.id, "document_id": document.id,
        "nodes": graph.node_count(), "edges": graph.edge_count(),
        "streaming": True,
    }))

    # Use batched save for large graphs
    if len(all_nodes) > 500:
        store.save_graph_batched(graph)
    else:
        store.save_graph(graph)
    bus.publish(Event(kind=EventKind.graph_saved, payload={
        "graph_id": graph.id, "project_id": project.id,
    }))

    if on_progress:
        on_progress({
            "phase": "done",
            "chunks_processed": chunks_processed,
            "nodes_extracted": len(all_nodes),
            "edges_extracted": len(all_edges),
            "bytes_processed": total_bytes,
            "file_size": file_size,
            "progress_pct": 100.0,
        })

    store.close()
    return document, graph
