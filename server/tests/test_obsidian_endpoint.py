"""Tests for the Obsidian import/export endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, doc_id)."""
    p = str(tmp_path / "obsidian-proj")
    resp = client.post("/projects", json={"path": p, "name": "Obsidian Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "# Test Document\n\nThe system uses YOLO11 for detection.\n",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    doc_id = resp.json()["document"]["id"]
    return project_id, doc_id


def test_obsidian_export_vault(client, project_with_doc, tmp_path):
    """Export the project's head graph to an Obsidian vault."""
    project_id, _ = project_with_doc
    output_dir = str(tmp_path / "exported-vault")

    resp = client.post(
        f"/projects/{project_id}/obsidian/export",
        json={"output_dir": output_dir},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["path"] == output_dir
    assert isinstance(data["nodes_exported"], int)
    assert data["nodes_exported"] > 0

    # The vault directory should now contain .md files.
    from pathlib import Path

    md_files = list(Path(output_dir).glob("*.md"))
    assert len(md_files) == data["nodes_exported"]


def test_obsidian_import_vault(client, project_with_doc, tmp_path):
    """Import an Obsidian vault folder as a document."""
    project_id, _ = project_with_doc

    # Create a small vault to import.
    vault_dir = tmp_path / "input-vault"
    vault_dir.mkdir()
    (vault_dir / "note1.md").write_text(
        "---\ntitle: Note One\nkind: concept\n---\n\n# Note One\n\n"
        "Links to [[Note Two]]. #tag1\n",
        encoding="utf-8",
    )
    (vault_dir / "note2.md").write_text(
        "---\ntitle: Note Two\nkind: concept\n---\n\n# Note Two\n\nSome content.\n",
        encoding="utf-8",
    )

    resp = client.post(
        f"/projects/{project_id}/obsidian/import",
        json={"vault_dir": str(vault_dir)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "document" in data
    doc = data["document"]
    assert doc["filename"] == "input-vault"
    assert len(doc["chunks"]) == 2


def test_obsidian_export_no_graph(client, tmp_path):
    """Export should 404 when no graph exists."""
    p = str(tmp_path / "obsidian-no-graph")
    resp = client.post("/projects", json={"path": p, "name": "No Graph"})
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/obsidian/export",
        json={"output_dir": str(tmp_path / "no-graph-vault")},
    )
    assert resp.status_code == 404


def test_obsidian_import_nonexistent_vault(client, project_with_doc, tmp_path):
    """Import should 404 when the vault directory does not exist."""
    project_id, _ = project_with_doc

    resp = client.post(
        f"/projects/{project_id}/obsidian/import",
        json={"vault_dir": str(tmp_path / "does-not-exist")},
    )
    assert resp.status_code == 404
