"""Tests for the POST /projects/{project_id}/ingest-file endpoint.

Covers:
- TXT and MD uploads (text formats)
- DOCX upload (real .docx built with python-docx)
- PDF upload (mocked pdfplumber so no PDF writer is required)
- DOC (legacy) upload
- Unsupported extension → 415
- Nonexistent project → 404
- Response shape: {document_id, title, pages, word_count, status}
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_id(client, tmp_path):
    resp = client.post("/projects", json={"path": str(tmp_path / "proj"), "name": "Proj"})
    assert resp.status_code == 200
    return resp.json()["id"]


def _make_docx(path: Path) -> Path:
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.core_properties.title = "Doc Title"
    doc.core_properties.author = "Author"
    doc.add_paragraph("Introduction", style="Heading 1")
    doc.add_paragraph("The system uses YOLO11 for detection.")
    doc.save(str(path))
    return path


class TestIngestFileEndpoint:
    def test_ingest_txt_file(self, client, project_id, tmp_path):
        f = tmp_path / "notes.txt"
        f.write_text("Hello world from a text file.", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("notes.txt", fh, "text/plain")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ingested"
        assert data["document_id"].startswith("doc_")
        assert data["title"] == "notes"
        assert data["pages"] == 1
        assert data["word_count"] > 0

    def test_ingest_md_file(self, client, project_id, tmp_path):
        f = tmp_path / "doc.md"
        f.write_text("# Heading\n\nA paragraph about CoreML.", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("doc.md", fh, "text/markdown")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ingested"
        assert data["title"] == "doc"
        assert data["pages"] == 1

    def test_ingest_docx_file(self, client, project_id, tmp_path):
        f = tmp_path / "paper.docx"
        _make_docx(f)

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("paper.docx", fh, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ingested"
        # Title comes from the DOCX core properties.
        assert data["title"] == "Doc Title"
        assert data["pages"] == 1
        assert data["word_count"] > 0
        # The document should actually be persisted.
        list_resp = client.get(f"/projects/{project_id}/documents")
        assert list_resp.status_code == 200
        assert any(d["filename"] == "paper.docx" for d in list_resp.json()["documents"])

    def test_ingest_pdf_file_mocked(self, client, project_id, tmp_path):
        f = tmp_path / "report.pdf"
        f.write_bytes(b"fake pdf bytes")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = "YOLO11 detects objects efficiently."
        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page, mock_page]
        mock_pdf.metadata = {"Title": "Report", "Author": "Alice"}
        mock_cm = MagicMock()
        mock_cm.__enter__ = MagicMock(return_value=mock_pdf)
        mock_cm.__exit__ = MagicMock(return_value=False)

        with patch("pdfplumber.open", return_value=mock_cm):
            with open(f, "rb") as fh:
                resp = client.post(
                    f"/projects/{project_id}/ingest-file",
                    files={"file": ("report.pdf", fh, "application/pdf")},
                )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ingested"
        assert data["title"] == "Report"
        assert data["pages"] == 2
        assert data["word_count"] > 0

    def test_ingest_doc_legacy_file(self, client, project_id, tmp_path):
        f = tmp_path / "old.doc"
        f.write_bytes(b"\x00Hello legacy doc text\x00")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("old.doc", fh, "application/msword")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ingested"
        assert data["title"] == "old"
        assert data["pages"] == 1

    def test_unsupported_extension_returns_415(self, client, project_id, tmp_path):
        f = tmp_path / "data.csv"
        f.write_text("a,b\n1,2", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("data.csv", fh, "text/csv")},
            )
        assert resp.status_code == 415
        assert "Unsupported" in resp.json()["detail"]

    def test_nonexistent_project_returns_404(self, client, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("hi", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                "/projects/proj_does_not_exist/ingest-file",
                files={"file": ("x.txt", fh, "text/plain")},
            )
        assert resp.status_code == 404

    def test_response_has_exact_required_keys(self, client, project_id, tmp_path):
        f = tmp_path / "k.txt"
        f.write_text("some words here", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("k.txt", fh, "text/plain")},
            )
        data = resp.json()
        assert set(data.keys()) == {"document_id", "title", "pages", "word_count", "status"}

    def test_ingested_text_is_searchable(self, client, project_id, tmp_path):
        f = tmp_path / "searchable.txt"
        f.write_text("UniqueTokenZebra runs fast.", encoding="utf-8")

        with open(f, "rb") as fh:
            resp = client.post(
                f"/projects/{project_id}/ingest-file",
                files={"file": ("searchable.txt", fh, "text/plain")},
            )
        assert resp.status_code == 200

        search = client.get(f"/projects/{project_id}/documents/search?q=UniqueTokenZebra")
        assert search.status_code == 200
        results = search.json()["results"]
        assert any("searchable.txt" in r.get("filename", "") for r in results)
