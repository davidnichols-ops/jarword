"""Tests for the spellcheck endpoint."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project_with_doc(client, tmp_path):
    """Create a project with an ingested document. Returns (project_id, ingest_data)."""
    p = str(tmp_path / "spell-proj")
    resp = client.post("/projects", json={"path": p, "name": "Spell Test"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]

    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "The quick brown fox jumps over teh lazy dog.",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id, resp.json()


# ─── spellcheck ─────────────────────────────────────────────────────────


class TestSpellcheck:
    def test_spellcheck_returns_errors_and_summary(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(f"/projects/{project_id}/documents/{doc_id}/spellcheck")
        assert resp.status_code == 200
        body = resp.json()
        assert "errors" in body
        assert "summary" in body
        assert "errors" in body["summary"]
        assert "grammar" in body["summary"]

    def test_spellcheck_detects_misspelled_word(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(f"/projects/{project_id}/documents/{doc_id}/spellcheck")
        body = resp.json()
        words = [e["word"] for e in body["errors"]]
        assert "teh" in words

    def test_spellcheck_error_has_required_fields(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(f"/projects/{project_id}/documents/{doc_id}/spellcheck")
        body = resp.json()
        assert len(body["errors"]) > 0
        err = body["errors"][0]
        for field in ("word", "line", "column", "context", "suggestions", "type"):
            assert field in err, f"missing field: {field}"
        assert err["type"] in ("spelling", "grammar")

    def test_spellcheck_with_explicit_text(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": "This is a seperate test with recieve."},
        )
        assert resp.status_code == 200
        body = resp.json()
        words = [e["word"] for e in body["errors"]]
        assert "seperate" in words
        assert "recieve" in words

    def test_spellcheck_grammar_detection(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        # Double space triggers a grammar error.
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": "Hello  world."},
        )
        assert resp.status_code == 200
        body = resp.json()
        grammar_errors = [e for e in body["errors"] if e["type"] == "grammar"]
        assert len(grammar_errors) > 0
        assert body["summary"]["grammar"] >= 1

    def test_spellcheck_summary_counts(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": "teh  dog"},
        )
        body = resp.json()
        spelling = [e for e in body["errors"] if e["type"] == "spelling"]
        grammar = [e for e in body["errors"] if e["type"] == "grammar"]
        assert body["summary"]["errors"] == len(spelling)
        assert body["summary"]["grammar"] == len(grammar)

    def test_spellcheck_suggestions_for_known_misspelling(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": "I recieve the package."},
        )
        body = resp.json()
        err = next(e for e in body["errors"] if e["word"] == "recieve")
        assert "receive" in err["suggestions"]

    def test_spellcheck_line_column_are_one_based(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        text = "line one\nline two with teh"
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": text},
        )
        body = resp.json()
        err = next(e for e in body["errors"] if e["word"] == "teh")
        assert err["line"] == 2
        assert err["column"] >= 1

    def test_spellcheck_context_contains_surrounding_text(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        text = "The quick brown fox jumps over teh lazy dog."
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": text},
        )
        body = resp.json()
        err = next(e for e in body["errors"] if e["word"] == "teh")
        assert "teh" in err["context"]

    def test_spellcheck_graph_words_not_flagged(self, client, tmp_path):
        """Words that appear as node labels in the graph should not be flagged."""
        p = str(tmp_path / "graph-proj")
        resp = client.post("/projects", json={"path": p, "name": "Graph Dict"})
        project_id = resp.json()["id"]

        # Ingest content that produces graph nodes.
        resp = client.post(
            f"/projects/{project_id}/documents/text",
            json={
                "content": "# Backpropagation\n\nBackpropagation is a method used in neural networks.",
                "filename": "test.md",
                "format": "md",
            },
        )
        data = resp.json()
        doc_id = data["document"]["id"]
        graph = data["graph"]
        node_labels = [n["label"] for n in graph["nodes"]]
        assert len(node_labels) > 0

        # Build text from graph node labels — none should be flagged.
        text = " ".join(node_labels)
        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": text},
        )
        body = resp.json()
        flagged_words = {e["word"] for e in body["errors"] if e["type"] == "spelling"}
        for label in node_labels:
            for part in label.split():
                if part.isalpha():
                    assert part not in flagged_words, f"graph word '{part}' was flagged"

    def test_spellcheck_nonexistent_document(self, client, tmp_path):
        p = str(tmp_path / "no-doc-proj")
        resp = client.post("/projects", json={"path": p})
        project_id = resp.json()["id"]

        resp = client.post(f"/projects/{project_id}/documents/nonexistent/spellcheck")
        assert resp.status_code == 404
        assert "Document not found" in resp.json()["detail"]

    def test_spellcheck_nonexistent_project(self, client):
        resp = client.post("/projects/nonexistent/documents/doc1/spellcheck")
        assert resp.status_code == 404

    def test_spellcheck_empty_text(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": ""},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["errors"] == []
        assert body["summary"]["errors"] == 0
        assert body["summary"]["grammar"] == 0

    def test_spellcheck_no_errors_for_clean_text(self, client, project_with_doc):
        project_id, data = project_with_doc
        doc_id = data["document"]["id"]

        resp = client.post(
            f"/projects/{project_id}/documents/{doc_id}/spellcheck",
            json={"text": "The quick brown fox jumps over the lazy dog."},
        )
        assert resp.status_code == 200
        body = resp.json()
        spelling = [e for e in body["errors"] if e["type"] == "spelling"]
        assert len(spelling) == 0
