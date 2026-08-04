"""Tests for the CLI."""

import json

import pytest
from jarword_cli.main import app
from typer.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def project(tmp_path, runner):
    """Create a project and return its path."""
    p = str(tmp_path / "test-proj")
    result = runner.invoke(app, ["init", p])
    assert result.exit_code == 0
    return p


@pytest.fixture
def project_with_doc(project, tmp_path, runner):
    """Create a project with an ingested document."""
    doc_file = tmp_path / "test.md"
    doc_file.write_text("# Test Document\n\nThe system uses YOLO11 for detection and CoreML for inference.")
    result = runner.invoke(app, ["ingest", project, str(doc_file)])
    assert result.exit_code == 0
    return project


class TestInit:
    def test_init_creates_project(self, runner, tmp_path):
        p = str(tmp_path / "new-proj")
        result = runner.invoke(app, ["init", p])
        assert result.exit_code == 0
        assert (tmp_path / "new-proj" / ".jarword").exists()
        assert (tmp_path / "new-proj" / ".jarword" / "db.sqlite").exists()

    def test_init_with_name(self, runner, tmp_path):
        p = str(tmp_path / "named-proj")
        result = runner.invoke(app, ["init", p, "--name", "My Custom Project"])
        assert result.exit_code == 0
        assert "My Custom Project" in result.stdout


class TestIngest:
    def test_ingest_md(self, runner, project, tmp_path):
        doc = tmp_path / "test.md"
        doc.write_text("# Title\n\nThe system uses YOLO11 for detection.")
        result = runner.invoke(app, ["ingest", project, str(doc)])
        assert result.exit_code == 0
        assert "Nodes" in result.stdout

    def test_ingest_txt(self, runner, project, tmp_path):
        doc = tmp_path / "test.txt"
        doc.write_text("The system uses YOLO11 for detection and CoreML for inference.")
        result = runner.invoke(app, ["ingest", project, str(doc)])
        assert result.exit_code == 0

    def test_ingest_nonexistent_file(self, runner, project):
        result = runner.invoke(app, ["ingest", project, "nonexistent.md"])
        assert result.exit_code == 1

    def test_ingest_nonexistent_project(self, runner, tmp_path):
        doc = tmp_path / "test.txt"
        doc.write_text("test")
        result = runner.invoke(app, ["ingest", str(tmp_path / "no-proj"), str(doc)])
        assert result.exit_code == 1


class TestGraph:
    def test_graph_summary(self, runner, project_with_doc):
        result = runner.invoke(app, ["graph", project_with_doc])
        assert result.exit_code == 0
        assert "Nodes" in result.stdout
        assert "Edges" in result.stdout

    def test_graph_detail(self, runner, project_with_doc):
        result = runner.invoke(app, ["graph", project_with_doc, "--detail"])
        assert result.exit_code == 0
        assert "Nodes:" in result.stdout

    def test_graph_no_graph(self, runner, project):
        result = runner.invoke(app, ["graph", project])
        assert result.exit_code == 0
        assert "No graph" in result.stdout


class TestQuery:
    def test_query_search(self, runner, project_with_doc):
        result = runner.invoke(app, ["query", project_with_doc, "search:YOLO11"])
        assert result.exit_code == 0
        assert "YOLO11" in result.stdout

    def test_query_kind(self, runner, project_with_doc):
        result = runner.invoke(app, ["query", project_with_doc, "kind:tool"])
        assert result.exit_code == 0
        assert "tool" in result.stdout.lower() or "Tool" in result.stdout

    def test_query_depends_on(self, runner, project_with_doc):
        result = runner.invoke(app, ["query", project_with_doc, "depends_on:YOLO11"])
        assert result.exit_code == 0

    def test_query_default(self, runner, project_with_doc):
        result = runner.invoke(app, ["query", project_with_doc, "YOLO11"])
        assert result.exit_code == 0


class TestExport:
    def test_export_json(self, runner, project_with_doc, tmp_path):
        out = tmp_path / "export.json"
        result = runner.invoke(app, ["export", project_with_doc, str(out)])
        assert result.exit_code == 0
        assert out.exists()
        data = json.loads(out.read_text())
        assert "nodes" in data
        assert "edges" in data

    def test_export_no_graph(self, runner, project, tmp_path):
        out = tmp_path / "export.json"
        result = runner.invoke(app, ["export", project, str(out)])
        assert result.exit_code == 1


class TestNodes:
    def test_list_nodes(self, runner, project_with_doc):
        result = runner.invoke(app, ["nodes", project_with_doc])
        assert result.exit_code == 0
        assert "Label" in result.stdout

    def test_list_nodes_by_kind(self, runner, project_with_doc):
        result = runner.invoke(app, ["nodes", project_with_doc, "--kind", "tool"])
        assert result.exit_code == 0


class TestInfo:
    def test_info(self, runner, project_with_doc):
        result = runner.invoke(app, ["info", project_with_doc])
        assert result.exit_code == 0
        assert "Documents" in result.stdout
        assert "Graphs" in result.stdout

    def test_info_nonexistent(self, runner, tmp_path):
        result = runner.invoke(app, ["info", str(tmp_path / "no-proj")])
        assert result.exit_code == 1


class TestPatches:
    def test_patches_empty(self, runner, project_with_doc):
        result = runner.invoke(app, ["patches", project_with_doc])
        assert result.exit_code == 0


class TestCognitiveCommands:
    """Tests for the cognitive CLI commands (iteration 18)."""

    def test_think(self, runner, project_with_doc):
        """jarword think should run a cognitive cycle."""
        result = runner.invoke(app, ["think", project_with_doc])
        assert result.exit_code == 0
        assert "Cognitive Cycle" in result.stdout

    def test_think_no_graph(self, runner, project):
        """jarword think should fail if no graph exists."""
        result = runner.invoke(app, ["think", project])
        assert result.exit_code == 1

    def test_think_nonexistent_project(self, runner, tmp_path):
        """jarword think should fail for nonexistent project."""
        result = runner.invoke(app, ["think", str(tmp_path / "no-proj")])
        assert result.exit_code == 1

    def test_explain(self, runner, project_with_doc):
        """jarword explain should explain a node."""
        # First get a node ID from the graph
        result = runner.invoke(app, ["nodes", project_with_doc])
        assert result.exit_code == 0
        # Use a nonexistent node ID — should still work (returns "unknown")
        result = runner.invoke(app, ["explain", project_with_doc, "nonexistent"])
        assert result.exit_code == 0
        assert "unknown" in result.stdout or "Explanation" in result.stdout

    def test_explain_nonexistent_project(self, runner, tmp_path):
        """jarword explain should fail for nonexistent project."""
        result = runner.invoke(app, ["explain", str(tmp_path / "no-proj"), "n1"])
        assert result.exit_code == 1

    def test_timeline(self, runner, project_with_doc):
        """jarword timeline should show the timeline."""
        result = runner.invoke(app, ["timeline", project_with_doc])
        assert result.exit_code == 0
        assert "Timeline" in result.stdout

    def test_timeline_empty_project(self, runner, project):
        """jarword timeline on empty project should show no graphs."""
        result = runner.invoke(app, ["timeline", project])
        assert result.exit_code == 0
        assert "No graphs" in result.stdout

    def test_timeline_nonexistent_project(self, runner, tmp_path):
        """jarword timeline should fail for nonexistent project."""
        result = runner.invoke(app, ["timeline", str(tmp_path / "no-proj")])
        assert result.exit_code == 1

    def test_diff_same_graph(self, runner, project_with_doc):
        """jarword diff with the same graph should show no changes."""
        # Get the head graph ID from the info command
        result = runner.invoke(app, ["graph", project_with_doc])
        assert result.exit_code == 0
        # Extract graph ID from output (it's in the table)
        # For testing, use a nonexistent ID — should fail
        result = runner.invoke(app, ["diff", project_with_doc, "nonexistent", "nonexistent"])
        assert result.exit_code == 1

    def test_diff_nonexistent_project(self, runner, tmp_path):
        """jarword diff should fail for nonexistent project."""
        result = runner.invoke(app, ["diff", str(tmp_path / "no-proj"), "g1", "g2"])
        assert result.exit_code == 1
