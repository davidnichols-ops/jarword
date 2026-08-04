"""Tests for the template-switching endpoints.

Covers:
- GET /templates (listing, category field, custom flag)
- POST /templates/custom (saving a user-defined template)
- POST /projects/{project_id}/documents/{doc_id}/apply-template
- GET /projects/{project_id}/documents/{doc_id}/applied-template
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _applied_templates, _projects_by_id, _template_registry, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    _applied_templates.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, doc_id, graph_id)."""
    p = str(tmp_path / "tmpl-proj")
    resp = client.post("/projects", json={"path": p, "name": "Template Test"})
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
    data = resp.json()
    doc_id = data["document"]["id"]
    graph_id = data["graph"]["id"]
    return project_id, doc_id, graph_id


# Track custom template ids registered during tests so we can clean up and
# avoid polluting the shared module-level registry for other test modules.
_CUSTOM_IDS: list[str] = []


def _cleanup_custom_templates() -> None:
    for tid in _CUSTOM_IDS:
        _template_registry._templates.pop(tid, None)
    _CUSTOM_IDS.clear()


@pytest.fixture(autouse=True)
def _reset_registry():
    """Remove any custom templates added during a test after it runs."""
    yield
    _cleanup_custom_templates()


# ─── GET /templates ──────────────────────────────────────────────────────


class TestListTemplates:
    def test_list_templates_includes_categories(self, client):
        resp = client.get("/templates")
        assert resp.status_code == 200
        templates = resp.json()["templates"]
        by_id = {t["id"]: t for t in templates}
        assert by_id["academic"]["category"] == "Academic"
        assert by_id["technical"]["category"] == "Business"
        assert by_id["learning"]["category"] == "Academic"
        assert by_id["blog"]["category"] == "Creative"
        assert by_id["blank"]["category"] == "Minimal"

    def test_builtins_are_not_custom(self, client):
        resp = client.get("/templates")
        for t in resp.json()["templates"]:
            assert t["custom"] is False

    def test_template_count_starts_at_five(self, client):
        resp = client.get("/templates")
        assert len(resp.json()["templates"]) == 5


# ─── POST /templates/custom ──────────────────────────────────────────────


class TestSaveCustomTemplate:
    def test_save_custom_template(self, client):
        resp = client.post(
            "/templates/custom",
            json={
                "id": "my-template",
                "name": "My Template",
                "description": "A user-defined template",
                "category": "Creative",
                "style": "casual",
                "export_format": "markdown",
                "sections": [
                    {
                        "title": "Intro",
                        "node_kinds": ["concept", "topic"],
                        "edge_kinds": ["relates_to"],
                        "order": 0,
                        "required": True,
                    },
                    {
                        "title": "Body",
                        "node_kinds": ["evidence"],
                        "edge_kinds": ["supports"],
                        "order": 1,
                        "required": False,
                    },
                ],
            },
        )
        assert resp.status_code == 200
        tmpl = resp.json()["template"]
        assert tmpl["id"] == "my-template"
        assert tmpl["name"] == "My Template"
        assert tmpl["category"] == "Creative"
        assert tmpl["custom"] is True
        assert len(tmpl["sections"]) == 2
        assert tmpl["sections"][0]["title"] == "Intro"
        _CUSTOM_IDS.append("my-template")

    def test_custom_template_appears_in_list(self, client):
        client.post(
            "/templates/custom",
            json={"id": "listed", "name": "Listed", "category": "Minimal"},
        )
        _CUSTOM_IDS.append("listed")
        resp = client.get("/templates")
        ids = [t["id"] for t in resp.json()["templates"]]
        assert "listed" in ids
        tmpl = next(t for t in resp.json()["templates"] if t["id"] == "listed")
        assert tmpl["custom"] is True
        assert tmpl["category"] == "Minimal"

    def test_custom_template_defaults(self, client):
        resp = client.post(
            "/templates/custom",
            json={"id": "defaults", "name": "Defaults"},
        )
        _CUSTOM_IDS.append("defaults")
        assert resp.status_code == 200
        tmpl = resp.json()["template"]
        assert tmpl["category"] == "Custom"
        assert tmpl["style"] == "casual"
        assert tmpl["export_format"] == "markdown"
        assert tmpl["custom"] is True
        assert tmpl["sections"] == []

    def test_custom_template_can_be_used_for_export(self, client, project_with_doc):
        project_id, _doc_id, graph_id = project_with_doc
        client.post(
            "/templates/custom",
            json={
                "id": "exportable",
                "name": "Exportable",
                "category": "Academic",
                "sections": [
                    {
                        "title": "Intro",
                        "node_kinds": ["concept", "topic"],
                        "order": 0,
                        "required": True,
                    },
                ],
            },
        )
        _CUSTOM_IDS.append("exportable")
        resp = client.get(
            f"/projects/{project_id}/graphs/{graph_id}/export/markdown"
            "?template=exportable"
        )
        assert resp.status_code == 200
        assert "Intro" in resp.text


# ─── POST /documents/{doc_id}/apply-template ─────────────────────────────


class TestApplyTemplate:
    def test_apply_builtin_template(self, client, project_with_doc):
        project_id, doc_id, _graph_id = project_with_doc
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/apply-template",
            json={"template_id": "academic"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] is True
        assert data["document_id"] == doc_id
        assert data["template_id"] == "academic"
        assert data["template"]["id"] == "academic"

    def test_apply_custom_template(self, client, project_with_doc):
        project_id, doc_id, _graph_id = project_with_doc
        client.post(
            "/templates/custom",
            json={"id": "apply-custom", "name": "Apply Custom", "category": "Creative"},
        )
        _CUSTOM_IDS.append("apply-custom")
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/apply-template",
            json={"template_id": "apply-custom"},
        )
        assert resp.status_code == 200
        assert resp.json()["template_id"] == "apply-custom"
        assert resp.json()["template"]["custom"] is True

    def test_apply_unknown_template_returns_400(self, client, project_with_doc):
        project_id, doc_id, _graph_id = project_with_doc
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/apply-template",
            json={"template_id": "no-such-template"},
        )
        assert resp.status_code == 400
        assert "Unknown template" in resp.json()["detail"]

    def test_apply_to_missing_document_returns_404(self, client, project_with_doc):
        project_id, _doc_id, _graph_id = project_with_doc
        resp = client.post(
            f"/projects/{project_id}/documents/nonexistent-doc/apply-template",
            json={"template_id": "academic"},
        )
        assert resp.status_code == 404
        assert "Document not found" in resp.json()["detail"]


# ─── GET /documents/{doc_id}/applied-template ────────────────────────────


class TestGetAppliedTemplate:
    def test_no_applied_template(self, client, project_with_doc):
        project_id, doc_id, _graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/documents/{doc_id}/applied-template"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] is False
        assert data["template_id"] is None
        assert data["template"] is None

    def test_applied_template_after_apply(self, client, project_with_doc):
        project_id, doc_id, _graph_id = project_with_doc
        client.post(
            f"/projects/{project_id}/documents/{doc_id}/apply-template",
            json={"template_id": "technical"},
        )
        resp = client.get(
            f"/projects/{project_id}/documents/{doc_id}/applied-template"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] is True
        assert data["template_id"] == "technical"
        assert data["template"]["id"] == "technical"

    def test_applied_template_missing_document_returns_404(self, client, project_with_doc):
        project_id, _doc_id, _graph_id = project_with_doc
        resp = client.get(
            f"/projects/{project_id}/documents/nonexistent-doc/applied-template"
        )
        assert resp.status_code == 404
