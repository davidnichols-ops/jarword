"""Tests for the export + template endpoints."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, graph_id)."""
    p = str(tmp_path / "export-proj")
    resp = client.post("/projects", json={"path": p, "name": "Export Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": (
                "# Test Document\n\n"
                "The system uses YOLO11 for detection and CoreML for inference.\n"
            ),
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    graph_id = resp.json()["graph"]["id"]
    return project_id, graph_id


# ─── /templates ──────────────────────────────────────────────────────────


class TestTemplates:
    def test_list_templates(self, client):
        resp = client.get("/templates")
        assert resp.status_code == 200
        data = resp.json()
        assert "templates" in data
        ids = [t["id"] for t in data["templates"]]
        # The five built-in templates should all be present.
        assert "academic" in ids
        assert "technical" in ids
        assert "learning" in ids
        assert "blog" in ids
        assert "blank" in ids

    def test_template_has_required_fields(self, client):
        resp = client.get("/templates")
        data = resp.json()
        for tmpl in data["templates"]:
            assert "id" in tmpl
            assert "name" in tmpl
            assert "sections" in tmpl

    def test_template_count(self, client):
        resp = client.get("/templates")
        data = resp.json()
        assert len(data["templates"]) == 5


# ─── Export endpoint ─────────────────────────────────────────────────────


class TestExportFormats:
    def test_export_markdown(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/markdown"
        )
        assert resp.status_code == 200
        body = resp.text
        assert "# CogGraph:" in body
        assert resp.headers["content-disposition"].startswith("attachment")
        assert ".md" in resp.headers["content-disposition"]

    def test_export_latex(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/latex"
        )
        assert resp.status_code == 200
        body = resp.text
        assert r"\documentclass" in body
        assert r"\begin{document}" in body
        assert ".tex" in resp.headers["content-disposition"]

    def test_export_html(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/html"
        )
        assert resp.status_code == 200
        body = resp.text
        assert "<!DOCTYPE html>" in body
        assert "<html" in body
        assert resp.headers["content-type"].startswith("text/html")
        assert ".html" in resp.headers["content-disposition"]

    def test_export_json(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/json"
        )
        assert resp.status_code == 200
        import json

        data = json.loads(resp.text)
        assert data["id"] == graph_id
        assert "nodes" in data
        assert resp.headers["content-type"].startswith("application/json")

    def test_export_mermaid(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/mermaid"
        )
        assert resp.status_code == 200
        body = resp.text
        assert body.startswith("flowchart")
        assert ".mmd" in resp.headers["content-disposition"]

    def test_export_csv(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/csv"
        )
        assert resp.status_code == 200
        body = resp.text
        assert body.startswith("id,label,kind,content,confidence")
        assert ".csv" in resp.headers["content-disposition"]

    def test_export_with_template(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/markdown"
            "?template=academic"
        )
        assert resp.status_code == 200
        body = resp.text
        # The academic template has an "Abstract" section.
        assert "Abstract" in body

    def test_export_with_technical_template(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/markdown"
            "?template=technical"
        )
        assert resp.status_code == 200
        body = resp.text
        # The technical template has an "Overview" section.
        assert "Overview" in body

    def test_export_html_with_template(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/html"
            "?template=blog"
        )
        assert resp.status_code == 200
        body = resp.text
        # The blog template has a "Hook" section.
        assert "Hook" in body


# ─── Error cases ─────────────────────────────────────────────────────────


class TestExportErrors:
    def test_invalid_format_returns_400(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/xml"
        )
        assert resp.status_code == 400
        assert "Unsupported export format" in resp.json()["detail"]

    def test_nonexistent_graph_returns_404(self, client, project_with_doc):
        project_id, _ = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/nonexistent-graph/export/markdown"
        )
        assert resp.status_code == 404
        assert "Graph not found" in resp.json()["detail"]

    def test_nonexistent_project_returns_404(self, client):
        resp = client.get(
            "/projects/nonexistent/graphs/g1/export/markdown"
        )
        assert resp.status_code == 404

    def test_unknown_template_returns_400(self, client, project_with_doc):
        project_id, graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/markdown"
            "?template=does-not-exist"
        )
        assert resp.status_code == 400
        assert "Unknown template" in resp.json()["detail"]
