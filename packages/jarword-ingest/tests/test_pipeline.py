"""Tests for the full ingestion pipeline."""


from jarword_core.events import EventBus, EventKind
from jarword_core.project import create_project
from jarword_ingest.pipeline import ingest_file, ingest_text


class TestPipeline:
    def test_ingest_text(self, tmp_path):
        project = create_project(tmp_path / "test-proj")
        doc, graph = ingest_text(
            "# Test Document\n\nThe system uses YOLO11 for detection.",
            "test.md", project, fmt="md",
        )
        assert doc.chunk_count > 0
        assert graph.node_count() > 0
        assert "YOLO11" in {n.label for n in graph.nodes}

    def test_ingest_file(self, tmp_path):
        project = create_project(tmp_path / "test-proj")
        # Write a test file
        test_file = tmp_path / "input.md"
        test_file.write_text("# Title\n\nSome content about YOLO11.")
        doc, graph = ingest_file(test_file, project)
        assert doc.filename == "input.md"
        assert graph.node_count() > 0

    def test_ingest_persists_to_store(self, tmp_path):
        project = create_project(tmp_path / "test-proj")
        ingest_text("Some text about YOLO11.", "test.txt", project, fmt="txt")
        with project.store() as store:
            docs = store.list_documents(project.id)
            assert len(docs) == 1
            graphs = store.list_graphs(project.id)
            assert len(graphs) == 1

    def test_ingest_publishes_events(self, tmp_path):
        project = create_project(tmp_path / "test-proj")
        bus = EventBus()
        events_received = []
        for kind in [EventKind.document_created, EventKind.document_parsed,
                     EventKind.graph_extracted, EventKind.graph_saved]:
            bus.subscribe(kind, lambda e: events_received.append(e.kind))
        ingest_text("Test content.", "test.txt", project, fmt="txt", bus=bus)
        assert EventKind.document_parsed in events_received
        assert EventKind.graph_extracted in events_received
        assert EventKind.graph_saved in events_received

    def test_ingest_multiple_documents(self, tmp_path):
        project = create_project(tmp_path / "test-proj")
        ingest_text("First doc about YOLO11.", "a.txt", project, fmt="txt")
        ingest_text("Second doc about CoreML.", "b.txt", project, fmt="txt")
        with project.store() as store:
            assert len(store.list_documents(project.id)) == 2
            assert len(store.list_graphs(project.id)) == 2
