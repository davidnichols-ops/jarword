"""Tests for the POST /projects/{id}/grid/formula endpoint."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _projects_by_id, app


@pytest.fixture
def client():
    _projects_by_id.clear()
    return TestClient(app)


@pytest.fixture
def project(client, tmp_path):
    """Create a bare project (no graph) for formula tests."""
    resp = client.post("/projects", json={"path": str(tmp_path / "formula-proj"), "name": "Formula"})
    assert resp.status_code == 200
    return resp.json()["id"]


@pytest.fixture
def project_with_graph(client, tmp_path):
    """Create a project and ingest text so it has a head graph."""
    resp = client.post("/projects", json={"path": str(tmp_path / "fg-proj"), "name": "Formula Graph"})
    assert resp.status_code == 200
    project_id = resp.json()["id"]
    resp = client.post(
        f"/projects/{project_id}/documents/text",
        json={
            "content": "# Doc\n\nNeural Networks are a set of layered algorithms. CoreML runs inference.",
            "filename": "test.md",
            "format": "md",
        },
    )
    assert resp.status_code == 200
    return project_id


# ─── Basic arithmetic ────────────────────────────────────────────────────


class TestArithmeticFormulas:
    def test_simple_addition(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=1 + 2", "cell_context": {"row": 1, "col": 0, "sheet": "Nodes"}},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"] == 3
        assert body["error"] is None
        assert body["type"] == "number"

    def test_multiplication(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=4 * 5"},
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == 20
        assert resp.json()["type"] == "number"

    def test_plain_text_without_equals_is_returned(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "hello world"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"] == "hello world"
        assert body["type"] == "string"
        assert body["error"] is None

    def test_empty_formula_returns_error(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "="},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert body["error"] is not None


# ─── Cell references ─────────────────────────────────────────────────────


class TestCellReferences:
    def test_resolves_cell_refs_from_provided_cells(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={
                "formula": "=A1 + B1",
                "cells": {"A1": 10, "B1": 32},
            },
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == 42
        assert resp.json()["type"] == "number"

    def test_missing_cell_ref_defaults_to_zero(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=A1 + 5", "cells": {}},
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == 5

    def test_falls_back_to_graph_cells_when_none_provided(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/grid/formula",
            json={"formula": "=LEN(A1)"},
        )
        assert resp.status_code == 200
        body = resp.json()
        # A1 is the first node's label; LEN should be a positive number
        assert body["type"] == "number"
        assert body["result"] > 0


# ─── Built-in functions ──────────────────────────────────────────────────


class TestBuiltinFunctions:
    def test_sum_function(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=SUM(1, 2, 3, 4)", "cells": {}},
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == 10

    def test_concat_function(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": '=CONCAT("Hello", " ", "World")'},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"] == "Hello World"
        assert body["type"] == "string"

    def test_upper_function(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": '=UPPER("abc")'},
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == "ABC"

    def test_unknown_function_returns_error(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=BOGUS(1, 2)"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert "Unknown function" in (body["error"] or "")


# ─── LLM / GRAPH / NODE ──────────────────────────────────────────────────


class TestSpecialFormulas:
    def test_llm_without_provider_returns_lazy_error(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": '=LLM("Summarize", A1)', "cells": {"A1": "text"}},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert "provider" in (body["error"] or "").lower()

    def test_graph_query_without_graph_returns_error(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": '=GRAPH("depends_on:Neural Networks")'},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert "graph" in (body["error"] or "").lower()

    def test_graph_query_with_graph_returns_labels(self, client, project_with_graph):
        resp = client.post(
            f"/projects/{project_with_graph}/grid/formula",
            json={"formula": '=GRAPH("search:Neural")'},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["error"] is None
        assert isinstance(body["result"], list)


# ─── Error handling ──────────────────────────────────────────────────────


class TestErrorHandling:
    def test_nonexistent_project_returns_404(self, client):
        resp = client.post(
            "/projects/nonexistent/grid/formula",
            json={"formula": "=1+1"},
        )
        assert resp.status_code == 404

    def test_division_by_zero_returns_error(self, client, project):
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=1 / 0"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert body["error"] is not None

    def test_default_cell_context_when_omitted(self, client, project):
        """The endpoint should work with only the formula field."""
        resp = client.post(
            f"/projects/{project}/grid/formula",
            json={"formula": "=2 + 2"},
        )
        assert resp.status_code == 200
        assert resp.json()["result"] == 4
