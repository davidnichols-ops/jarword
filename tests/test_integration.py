"""Integration tests — end-to-end pipeline from raw text to queryable graph.

These tests exercise the full stack:
1. Create a project
2. Ingest a document
3. Query the graph
4. Submit a patch
5. Export the graph
6. Run widgets
7. Run the gauntlet
"""

import json

import pytest
from jarword_cli.main import app as cli_app
from jarword_core.events import EventBus, EventKind
from jarword_core.graph.models import EdgeKind, GraphPatch, NodeKind, Provenance
from jarword_core.graph.patch import apply_patch
from jarword_core.project import create_project
from jarword_gauntlet import generate_gauntlet, run_gauntlet
from jarword_ingest.pipeline import ingest_text
from jarword_widgets import default_registry
from typer.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def project(tmp_path, runner):
    """Create a project via the CLI."""
    p = str(tmp_path / "integration-proj")
    result = runner.invoke(cli_app, ["init", p, "--name", "Integration Test"])
    assert result.exit_code == 0
    return p


SAMPLE_TEXT = """# Object Detection System

The detection system uses YOLO11 for real-time object detection.
YOLO11 runs on CoreML for inference on Apple Silicon. The system
depends on OpenCV for image preprocessing. We chose YOLO11 over
EfficientNet due to the speed-accuracy tradeoff. YOLO11 achieves
45 FPS while EfficientNet only reaches 12 FPS.

The main risk is the real-time requirement: if FPS drops below 30,
the pipeline fails. We assume a GPU is available for inference.
"""


class TestEndToEndPipeline:
    """Full pipeline: create -> ingest -> query -> patch -> export."""

    def test_full_pipeline_cli(self, runner, project, tmp_path):
        """Test the full pipeline through the CLI."""
        # Write a test document
        doc_file = tmp_path / "test.md"
        doc_file.write_text(SAMPLE_TEXT)

        # Ingest
        result = runner.invoke(cli_app, ["ingest", project, str(doc_file)])
        assert result.exit_code == 0
        assert "Nodes" in result.stdout

        # Query
        result = runner.invoke(cli_app, ["query", project, "search:YOLO11"])
        assert result.exit_code == 0
        assert "YOLO11" in result.stdout

        # Graph
        result = runner.invoke(cli_app, ["graph", project])
        assert result.exit_code == 0
        assert "Nodes" in result.stdout

        # Export
        export_file = tmp_path / "export.json"
        result = runner.invoke(cli_app, ["export", project, str(export_file)])
        assert result.exit_code == 0
        assert export_file.exists()

        # Verify export
        data = json.loads(export_file.read_text())
        assert len(data["nodes"]) > 0
        assert any(n["label"] == "YOLO11" for n in data["nodes"])

    def test_full_pipeline_programmatic(self, tmp_path):
        """Test the full pipeline programmatically."""
        # Create project
        project = create_project(tmp_path / "prog-proj", "Programmatic Test")

        # Ingest with event bus
        bus = EventBus()
        events = []
        for kind in [EventKind.document_created, EventKind.document_parsed,
                     EventKind.graph_extracted, EventKind.graph_saved]:
            bus.subscribe(kind, lambda e: events.append(e.kind))

        doc, graph = ingest_text(SAMPLE_TEXT, "test.md", project, fmt="md", bus=bus)

        # Verify events were published
        assert EventKind.document_parsed in events
        assert EventKind.graph_extracted in events
        assert EventKind.graph_saved in events

        # Verify graph has expected nodes
        labels = [n.label for n in graph.nodes]
        assert "YOLO11" in labels
        assert "CoreML" in labels

        # Verify node kinds — YOLO11 is extracted as tool, others as entity
        tools = graph.nodes_by_kind(NodeKind.tool)
        assert len(tools) >= 1  # YOLO11
        entities = graph.nodes_by_kind(NodeKind.entity)
        assert len(entities) >= 2  # CoreML, OpenCV, etc.

        # Verify edges
        dep_edges = [e for e in graph.edges if e.kind == EdgeKind.depends_on]
        assert len(dep_edges) > 0

    def test_patch_workflow(self, tmp_path):
        """Test the patch workflow: ingest -> patch -> verify new graph."""
        project = create_project(tmp_path / "patch-proj", "Patch Test")
        doc, graph = ingest_text(SAMPLE_TEXT, "test.md", project, fmt="md")

        # Create a patch to add a new node
        patch = GraphPatch(
            base_id=graph.id,
            author="integration_test",
            intent="add missing component",
            reason="the preprocessing component was not explicitly extracted",
            verification="OpenCV is mentioned as handling preprocessing",
            add_nodes=[graph.nodes[0].__class__(
                id="n_integration_new",
                label="PreprocessingComponent",
                kind=NodeKind.component,
                content="Image preprocessing component",
                provenance=[Provenance(
                    document_id=doc.id,
                    chunk_id=doc.chunks[0].id,
                    char_start=100,
                    char_end=120,
                    snippet="OpenCV for image preprocessing",
                )],
                confidence=0.8,
            )],
            add_edges=[],
            update_nodes=[],
            remove_nodes=[],
            remove_edges=[],
        )

        new_graph, record = apply_patch(graph, patch)
        assert record.accepted
        assert new_graph.node_count() == graph.node_count() + 1
        assert new_graph.node_by_id("n_integration_new") is not None

    def test_widgets_on_real_graph(self, tmp_path):
        """Test that widgets produce results on a real extracted graph."""
        project = create_project(tmp_path / "widget-proj", "Widget Test")
        doc, graph = ingest_text(SAMPLE_TEXT, "test.md", project, fmt="md")

        registry = default_registry()
        results = registry.render_all(graph)

        assert len(results) == 4
        for result in results:
            assert result.widget_name
            assert result.render_type
            assert isinstance(result.data, dict)
            assert len(result.data) > 0

    def test_gauntlet_on_real_pipeline(self):
        """Test that the gauntlet runs against the real pipeline."""
        gauntlet = generate_gauntlet()
        report = run_gauntlet(gauntlet)

        assert report.total_scenarios == 3
        assert report.total_properties > 0
        # The easy scenario should pass at least some properties
        assert report.total_properties_passed > 0

        # Verify the report structure
        d = report.to_dict()
        assert "scenario_results" in d
        assert len(d["scenario_results"]) == 3


class TestServerIntegration:
    """Test the server with a real project."""

    def test_server_full_workflow(self, tmp_path):
        """Test the full server workflow: create -> ingest -> query."""
        from fastapi.testclient import TestClient
        from jarword_server.app import _projects_by_id, app

        _projects_by_id.clear()
        client = TestClient(app)

        # Create project
        p = str(tmp_path / "server-proj")
        resp = client.post("/projects", json={"path": p, "name": "Server Test"})
        assert resp.status_code == 200
        pid = resp.json()["id"]

        # Ingest
        resp = client.post(f"/projects/{pid}/documents/text", json={
            "content": SAMPLE_TEXT,
            "filename": "test.md",
            "format": "md",
        })
        assert resp.status_code == 200
        graph_id = resp.json()["graph"]["id"]

        # Query
        resp = client.post(f"/projects/{pid}/query", json={"q": "kind:tool"})
        assert resp.status_code == 200
        tools = resp.json()["results"]
        assert len(tools) >= 1  # YOLO11

        # Get node details
        node_id = resp.json()["results"][0]["id"]
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/{node_id}")
        assert resp.status_code == 200
        assert "node" in resp.json()

        # Get neighborhood
        resp = client.get(f"/projects/{pid}/graphs/{graph_id}/nodes/{node_id}/neighborhood?radius=2")
        assert resp.status_code == 200
        assert "nodes" in resp.json()

        # Submit a patch
        patch = {
            "base_id": graph_id,
            "author": "integration",
            "intent": "add node",
            "reason": "testing patch workflow",
            "verification": "verified from source",
            "add_nodes": [{
                "id": "n_server_test",
                "label": "ServerTestNode",
                "kind": "concept",
                "content": "test",
                "provenance": [{
                    "document_id": resp.json().get("document_id", "doc1"),
                    "chunk_id": "c1",
                    "char_start": 0,
                    "char_end": 10,
                    "snippet": "test",
                }],
                "confidence": 0.7,
            }],
        }
        resp = client.post(f"/projects/{pid}/patches", json={"patch": patch})
        assert resp.status_code == 200
        assert resp.json()["accepted"] is True
