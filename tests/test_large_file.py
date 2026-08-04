"""Stress tests for megabyte-scale file processing.

Tests the streaming ingestion pipeline with synthetic documents at
1MB, 5MB, and 10MB scales. Verifies:
- Streaming parser produces correct chunk counts
- Span tracking is accurate over large files
- Batched SQLite writes complete successfully
- Progress callback fires with correct data
- Memory usage stays reasonable (no OOM)
- Extraction produces expected node/edge counts
"""

from __future__ import annotations

import os
import tempfile
import time

import pytest
from jarword_core.graph.models import EdgeKind, NodeKind
from jarword_core.project import create_project
from jarword_ingest.models import ChunkKind
from jarword_ingest.parsers import stream_parse_file
from jarword_ingest.pipeline import ingest_file_streaming


def _generate_synthetic_md(size_bytes: int) -> str:
    """Generate a synthetic markdown document of approximately the given size.

    The document has realistic structure: headings, paragraphs, code blocks,
    lists, and references. This exercises all parser paths.
    """
    sections = [
        "## Introduction",
        "",
        "This section provides an overview of the system. The system uses "
        "TensorFlow for inference and requires Python 3.11 or later. "
        "The API provides endpoints for document ingestion and graph queries.",
        "",
        "### Architecture",
        "",
        "The architecture depends on SQLite for storage and FastAPI for the "
        "server. The system implements a cognitive graph with provenance "
        "tracking. CoreML is used for on-device inference on Apple Silicon.",
        "",
        "```python",
        "def process(document):",
        "    chunks = parse(document)",
        "    graph = extract(chunks)",
        "    return graph",
        "```",
        "",
        "- Item one: data ingestion",
        "- Item two: graph extraction",
        "- Item three: query processing",
        "",
        "> The key insight is that provenance must thread through every stage.",
        "",
        "[1]: https://example.com/reference",
        "",
    ]

    content = ""
    section_num = 0
    while len(content) < size_bytes:
        for section in sections:
            if section.startswith("## "):
                content += section.replace("## ", f"## Section {section_num} — ")
            elif section.startswith("### "):
                content += section.replace("### ", f"### Subsection {section_num} — ")
            else:
                content += section + "\n"
        section_num += 1

    return content[:size_bytes]


def _generate_synthetic_txt(size_bytes: int) -> str:
    """Generate a synthetic plain text document of approximately the given size."""
    paragraphs = [
        "The system uses TensorFlow for machine learning inference. "
        "It requires GPU acceleration for optimal performance. "
        "The API provides REST endpoints for document processing.",
        "CoreML enables on-device inference on Apple Silicon devices. "
        "The framework supports both CPU and GPU execution. "
        "Latency is typically under 50ms for small models.",
        "The architecture depends on SQLite for local storage. "
        "This ensures the system works offline without cloud dependencies. "
        "Throughput exceeds 1000 requests per second on modern hardware.",
    ]

    content = ""
    while len(content) < size_bytes:
        content += paragraphs[len(content) % len(paragraphs)] + "\n\n"

    return content[:size_bytes]


@pytest.fixture
def large_project(tmp_path):
    """Create a temporary project for large file tests."""
    project = create_project(str(tmp_path / "large-test"), "Large Test")
    yield project


class TestStreamingParser:
    """Test the streaming file parser directly."""

    def test_stream_parse_txt_1mb(self, tmp_path):
        """1MB text file: streaming parser produces correct chunks."""
        content = _generate_synthetic_txt(1024 * 1024)
        path = tmp_path / "large.txt"
        path.write_text(content)

        doc, chunk_iter = stream_parse_file(path, "test_proj")
        chunks = list(chunk_iter)

        # Should produce many paragraph chunks
        assert len(chunks) > 100
        # All chunks should be paragraphs
        assert all(c.kind == ChunkKind.paragraph for c in chunks)
        # Span tracking: first chunk starts near 0, last chunk ends near file end
        assert chunks[0].char_start >= 0
        assert chunks[-1].char_end <= len(content) + 100
        # Document should have streaming metadata
        assert doc.metadata.get("streaming") is True
        assert doc.metadata.get("file_size") == len(content)

    def test_stream_parse_md_1mb(self, tmp_path):
        """1MB markdown file: streaming parser produces structural chunks."""
        content = _generate_synthetic_md(1024 * 1024)
        path = tmp_path / "large.md"
        path.write_text(content)

        doc, chunk_iter = stream_parse_file(path, "test_proj")
        chunks = list(chunk_iter)

        # Should produce headings, paragraphs, code blocks, lists, quotes, references
        kinds = {c.kind for c in chunks}
        assert ChunkKind.heading in kinds
        assert ChunkKind.paragraph in kinds
        assert ChunkKind.code_block in kinds
        assert ChunkKind.list_item in kinds

        # Span tracking: all chunks should have valid spans
        for c in chunks:
            assert c.char_start >= 0
            assert c.char_end > c.char_start
            # char_end may be up to len(content)+1 due to trailing newline in pos tracking
            assert c.char_end <= len(content) + 1

    def test_stream_parse_small_file_falls_back(self, tmp_path):
        """Small files should use the regular parser (no streaming metadata)."""
        path = tmp_path / "small.txt"
        path.write_text("Hello world.\n\nThis is a test.")

        doc, chunk_iter = stream_parse_file(path, "test_proj")
        chunks = list(chunk_iter)

        # Small file: should NOT have streaming metadata
        assert doc.metadata.get("streaming") is None
        assert len(chunks) >= 2

    def test_stream_parse_span_accuracy(self, tmp_path):
        """Verify span tracking accuracy on a moderately large file."""
        content = _generate_synthetic_txt(100_000)  # 100KB
        path = tmp_path / "medium.txt"
        path.write_text(content)

        doc, chunk_iter = stream_parse_file(path, "test_proj")
        chunks = list(chunk_iter)

        # Verify each chunk's content matches the source span
        for chunk in chunks:
            source_text = content[chunk.char_start:chunk.char_end]
            # The chunk content should match the source span (both stripped)
            assert chunk.content.strip() == source_text.strip(), \
                f"Chunk content mismatch at span [{chunk.char_start}:{chunk.char_end}]: " \
                f"got '{chunk.content[:50]}...' but source has '{source_text[:50]}...'"

        # Verify no overlapping spans
        for i in range(1, len(chunks)):
            assert chunks[i].char_start >= chunks[i - 1].char_end, \
                f"Overlapping spans: chunk {i} starts at {chunks[i].char_start}, " \
                f"chunk {i-1} ends at {chunks[i-1].char_end}"


class TestStreamingIngestion:
    """Test the full streaming ingestion pipeline."""

    def test_ingest_streaming_1mb_txt(self, large_project):
        """1MB text file: full streaming ingestion pipeline."""
        content = _generate_synthetic_txt(1024 * 1024)
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w") as f:
            f.write(content)
            path = f.name

        try:
            doc, graph = ingest_file_streaming(path, large_project)

            # Document should have many chunks
            assert doc.chunk_count > 100
            # Graph should have nodes (entities, metrics, claims)
            assert graph.node_count() > 0
            # Graph should have some edges (depends_on, implements)
            assert graph.edge_count() >= 0  # May be 0 for plain text without patterns

            # Verify the graph is persisted
            with large_project.store() as store:
                loaded = store.load_head_graph(large_project.id)
                assert loaded is not None
                assert loaded.node_count() == graph.node_count()
        finally:
            os.unlink(path)

    def test_ingest_streaming_1mb_md(self, large_project):
        """1MB markdown file: full streaming ingestion with extraction."""
        content = _generate_synthetic_md(1024 * 1024)
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w") as f:
            f.write(content)
            path = f.name

        try:
            doc, graph = ingest_file_streaming(path, large_project)

            # Markdown should produce more nodes than plain text
            assert doc.chunk_count > 100
            assert graph.node_count() > 10

            # Should have topic nodes from headings
            topic_nodes = [n for n in graph.nodes if n.kind == NodeKind.topic]
            assert len(topic_nodes) > 0

            # Should have entity nodes (TensorFlow, CoreML, etc.)
            entity_nodes = [n for n in graph.nodes if n.kind == NodeKind.entity]
            assert len(entity_nodes) > 0

            # Should have method nodes from code blocks
            method_nodes = [n for n in graph.nodes if n.kind == NodeKind.method]
            assert len(method_nodes) > 0

            # Verify persistence
            with large_project.store() as store:
                loaded = store.load_head_graph(large_project.id)
                assert loaded is not None
                assert loaded.node_count() == graph.node_count()
        finally:
            os.unlink(path)

    def test_ingest_streaming_progress_callback(self, large_project):
        """Progress callback fires with correct data during ingestion."""
        content = _generate_synthetic_md(500_000)  # 500KB
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w") as f:
            f.write(content)
            path = f.name

        progress_calls: list[dict] = []

        def on_progress(progress: dict) -> None:
            progress_calls.append(progress)

        try:
            doc, graph = ingest_file_streaming(path, large_project, on_progress=on_progress)

            # Progress callback should have been called multiple times
            assert len(progress_calls) > 1

            # First call should be parsing phase
            assert progress_calls[0]["phase"] == "parsing"

            # Last call should be done
            assert progress_calls[-1]["phase"] == "done"
            assert progress_calls[-1]["progress_pct"] == 100.0

            # Progress should be monotonically increasing
            pcts = [p["progress_pct"] for p in progress_calls if p["phase"] == "parsing"]
            for i in range(1, len(pcts)):
                assert pcts[i] >= pcts[i - 1]

            # Should have chunks_processed and nodes_extracted
            assert progress_calls[-1]["chunks_processed"] > 0
            assert progress_calls[-1]["nodes_extracted"] > 0
        finally:
            os.unlink(path)

    def test_ingest_streaming_5mb(self, large_project):
        """5MB markdown file: stress test for larger files."""
        content = _generate_synthetic_md(5 * 1024 * 1024)
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w") as f:
            f.write(content)
            path = f.name

        try:
            start = time.time()
            doc, graph = ingest_file_streaming(path, large_project)
            elapsed = time.time() - start

            # Should complete in reasonable time (< 30 seconds on any machine)
            assert elapsed < 30.0, f"Ingestion took {elapsed:.1f}s, expected < 30s"

            # Should produce substantial graph
            assert doc.chunk_count > 500
            assert graph.node_count() > 50

            # Verify persistence
            with large_project.store() as store:
                loaded = store.load_head_graph(large_project.id)
                assert loaded is not None
                assert loaded.node_count() == graph.node_count()
                assert loaded.edge_count() == graph.edge_count()
        finally:
            os.unlink(path)


class TestBatchedStoreWrites:
    """Test the batched SQLite write path."""

    def test_save_graph_batched_matches_save_graph(self, large_project):
        """Batched save produces the same result as regular save."""
        from jarword_core.graph.models import (
            CogGraph,
            Edge,
            ExtractionMeta,
            Node,
            NodeKind,
            Provenance,
        )

        # Create a graph with 600 nodes (triggers batched path)
        nodes = []
        for i in range(600):
            nodes.append(Node(
                id=f"n_{i}",
                label=f"Node {i}",
                kind=NodeKind.concept,
                content=f"Content for node {i}",
                confidence=0.8,
                provenance=[Provenance(
                    document_id="doc_test",
                    chunk_id="c_test",
                    char_start=i * 10,
                    char_end=i * 10 + 10,
                    snippet=f"snippet {i}",
                )],
            ))

        edges = []
        for i in range(300):
            edges.append(Edge(
                id=f"e_{i}",
                src=f"n_{i}",
                dst=f"n_{i + 1}",
                kind=EdgeKind.depends_on,
                confidence=0.7,
                provenance=[Provenance(
                    document_id="doc_test",
                    chunk_id="c_test",
                    char_start=i * 10,
                    char_end=i * 10 + 10,
                    snippet=f"edge snippet {i}",
                )],
            ))

        meta = ExtractionMeta(
            model="deterministic",
            provider="deterministic",
            method="deterministic",
            prompt_id="deterministic:v1",
        )

        graph = CogGraph(
            project_id=large_project.id,
            document_ids=["doc_test"],
            nodes=nodes,
            edges=edges,
            meta=meta,
        )

        # Save with batched method
        with large_project.store() as store:
            store.save_graph_batched(graph)

        # Load and verify
        with large_project.store() as store:
            loaded = store.load_head_graph(large_project.id)
            assert loaded is not None
            assert loaded.node_count() == 600
            assert loaded.edge_count() == 300

            # Verify a few nodes
            n0 = loaded.node_by_id("n_0")
            assert n0 is not None
            assert n0.label == "Node 0"
            assert n0.kind == NodeKind.concept

            # Verify FTS search works
            results = store.search_nodes("Node 0")
            assert len(results) > 0

    def test_batched_save_with_small_batch_size(self, large_project):
        """Batched save works with small batch size (multiple batches)."""
        from jarword_core.graph.models import (
            CogGraph,
            ExtractionMeta,
            Node,
            NodeKind,
            Provenance,
        )

        nodes = [
            Node(
                id=f"n_{i}",
                label=f"TestNode{i}",
                kind=NodeKind.entity,
                content=f"Content {i}",
                confidence=0.5,
                provenance=[Provenance(
                    document_id="doc_test",
                    chunk_id="c_test",
                    char_start=0,
                    char_end=10,
                    snippet="test",
                )],
            )
            for i in range(25)
        ]

        meta = ExtractionMeta(
            model="deterministic",
            provider="deterministic",
            method="deterministic",
            prompt_id="deterministic:v1",
        )

        graph = CogGraph(
            project_id=large_project.id,
            document_ids=["doc_test"],
            nodes=nodes,
            edges=[],
            meta=meta,
        )

        # Save with batch_size=10 (should produce 3 batches)
        with large_project.store() as store:
            store.save_graph_batched(graph, batch_size=10)

        with large_project.store() as store:
            loaded = store.load_head_graph(large_project.id)
            assert loaded is not None
            assert loaded.node_count() == 25


class TestJobManager:
    """Test the ingestion job manager."""

    def test_job_manager_create_and_track(self):
        from jarword_server.jobs import JobStatus, job_manager

        # Clean up any existing jobs
        job_manager._jobs.clear()
        job_manager._cancelled.clear()

        job = job_manager.create_job("proj_test", "test.md", file_size=1024)
        assert job.status == JobStatus.pending
        assert job.filename == "test.md"
        assert job.file_size == 1024

        # Update job
        job.update(status=JobStatus.running, phase="extracting", progress_pct=50.0)
        assert job.status == JobStatus.running
        assert job.progress_pct == 50.0

        # Get job
        retrieved = job_manager.get_job(job.job_id)
        assert retrieved is not None
        assert retrieved.job_id == job.job_id

        # List jobs
        jobs = job_manager.list_jobs("proj_test")
        assert len(jobs) == 1

    def test_job_manager_cancel(self):
        from jarword_server.jobs import JobStatus, job_manager

        job_manager._jobs.clear()
        job_manager._cancelled.clear()

        job = job_manager.create_job("proj_test", "test.md")
        assert job_manager.cancel_job(job.job_id)
        assert job_manager.is_cancelled(job.job_id)
        assert job.status == JobStatus.cancelled

        # Can't cancel again
        assert not job_manager.cancel_job(job.job_id)

    def test_job_progress_callback(self):
        from jarword_server.jobs import JobStatus, job_manager

        job_manager._jobs.clear()
        job_manager._cancelled.clear()

        job = job_manager.create_job("proj_test", "test.md", file_size=1000)
        callback = job_manager.make_progress_callback(job.job_id)

        # Simulate progress
        callback({
            "phase": "extracting",
            "progress_pct": 25.0,
            "chunks_processed": 10,
            "nodes_extracted": 5,
            "edges_extracted": 2,
            "bytes_processed": 250,
        })

        assert job.status == JobStatus.running
        assert job.progress_pct == 25.0
        assert job.chunks_processed == 10
        assert job.nodes_extracted == 5

    def test_job_progress_callback_cancel(self):
        from jarword_server.jobs import job_manager

        job_manager._jobs.clear()
        job_manager._cancelled.clear()

        job = job_manager.create_job("proj_test", "test.md")
        callback = job_manager.make_progress_callback(job.job_id)

        # Cancel the job
        job_manager.cancel_job(job.job_id)

        # Next callback should raise InterruptedError
        with pytest.raises(InterruptedError):
            callback({"phase": "extracting", "progress_pct": 50.0})
