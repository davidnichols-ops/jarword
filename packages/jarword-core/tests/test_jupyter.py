"""Tests for the Jupyter kernel integration module.

These tests exercise every public class and function in
``jarword_core.jupyter``. The real Jupyter stack is never required: the
``JupyterKernelManager`` falls back to mock kernels when ``jupyter_client``
is absent, and the ``CodeExecutor`` produces deterministic mock output.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from jarword_core.graph.models import CogGraph, NodeKind
from jarword_core.jupyter import (
    CellResult,
    CodeExecutor,
    ExecutionResult,
    JupyterKernelManager,
    NotebookExporter,
    cells_to_nodes,
    is_jupyter_available,
)

# ─── is_jupyter_available ───────────────────────────────────────────────


def test_is_jupyter_available_returns_bool() -> None:
    assert isinstance(is_jupyter_available(), bool)


def test_is_jupyter_available_false_when_missing() -> None:
    with patch.dict("sys.modules", {"jupyter_client": None}):
        # Force ImportError by setting the module to None in sys.modules.
        import builtins

        real_import = builtins.__import__

        def fake_import(name: str, *args, **kwargs):  # noqa: ANN002, ANN003
            if name == "jupyter_client":
                raise ImportError("no jupyter")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=fake_import):
            assert is_jupyter_available() is False


# ─── JupyterKernelManager ───────────────────────────────────────────────


def test_start_kernel_returns_id() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    assert isinstance(kid, str)
    assert len(kid) > 0


def test_start_kernel_is_unique() -> None:
    km = JupyterKernelManager()
    a = km.start_kernel()
    b = km.start_kernel()
    assert a != b


def test_start_kernel_custom_name() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel("ir")
    record = next(r for r in km.list_kernels() if r["kernel_id"] == kid)
    assert record["kernel_name"] == "ir"


def test_is_kernel_available_running() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    assert km.is_kernel_available(kid) is True


def test_is_kernel_available_unknown() -> None:
    km = JupyterKernelManager()
    assert km.is_kernel_available("nope") is False


def test_stop_kernel_returns_true() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    assert km.stop_kernel(kid) is True
    assert km.is_kernel_available(kid) is False


def test_stop_kernel_unknown_returns_false() -> None:
    km = JupyterKernelManager()
    assert km.stop_kernel("nope") is False


def test_stop_kernel_already_stopped() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    km.stop_kernel(kid)
    assert km.stop_kernel(kid) is False


def test_list_kernels_shape() -> None:
    km = JupyterKernelManager()
    km.start_kernel()
    km.start_kernel()
    kids = km.list_kernels()
    assert len(kids) == 2
    for r in kids:
        assert {"kernel_id", "kernel_name", "status", "started_at", "mock"} <= set(r)


def test_restart_kernel_running() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    before = next(r for r in km.list_kernels() if r["kernel_id"] == kid)["started_at"]
    assert km.restart_kernel(kid) is True
    after = next(r for r in km.list_kernels() if r["kernel_id"] == kid)["started_at"]
    assert after >= before


def test_restart_kernel_unknown() -> None:
    km = JupyterKernelManager()
    assert km.restart_kernel("nope") is False


def test_restart_kernel_stopped() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    km.stop_kernel(kid)
    assert km.restart_kernel(kid) is False


# ─── CodeExecutor ───────────────────────────────────────────────────────


def test_execute_unavailable_kernel() -> None:
    km = JupyterKernelManager()
    ex = CodeExecutor(km)
    res = ex.execute("nope", "print('hi')")
    assert res.status == "error"
    assert res.error_name == "KernelUnavailable"


def test_execute_print_stdout() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    res = ex.execute(kid, "print('hello world')")
    assert res.status == "ok"
    assert "hello world" in res.stdout


def test_execute_increments_count() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    r1 = ex.execute(kid, "print('a')")
    r2 = ex.execute(kid, "print('b')")
    assert r2.execution_count == r1.execution_count + 1


def test_execute_division_error() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    res = ex.execute(kid, "1 / 0")
    assert res.status == "error"
    assert res.error_name == "ZeroDivisionError"
    assert res.traceback  # non-empty


def test_execute_value_error() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    res = ex.execute(kid, "raise ValueError('boom')")
    assert res.status == "error"
    assert res.error_name == "ValueError"
    assert res.error_value == "boom"


def test_execute_expression_result() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    res = ex.execute(kid, "2 + 3")
    assert res.status == "ok"
    assert res.result == 5


def test_execute_timeout_default() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    res = ex.execute(kid, "print('x')", timeout=5)
    assert res.status == "ok"
    assert res.execution_count >= 1


def test_execute_cell_returns_cell_result() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    cell = ex.execute_cell(kid, "print('hi')")
    assert isinstance(cell, CellResult)
    assert cell.cell_type == "code"
    assert cell.source == "print('hi')"
    assert any(o.get("output_type") == "stream" for o in cell.outputs)


def test_execute_cell_error_output() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    cell = ex.execute_cell(kid, "1 / 0")
    assert any(o.get("output_type") == "error" for o in cell.outputs)


def test_execute_cell_expression_result() -> None:
    km = JupyterKernelManager()
    kid = km.start_kernel()
    ex = CodeExecutor(km)
    cell = ex.execute_cell(kid, "2 + 3")
    assert any(o.get("output_type") == "execute_result" for o in cell.outputs)


# ─── Dataclasses ────────────────────────────────────────────────────────


def test_execution_result_defaults() -> None:
    r = ExecutionResult(status="ok")
    assert r.stdout == ""
    assert r.traceback == []
    assert r.error_name is None


def test_cell_result_defaults() -> None:
    c = CellResult()
    assert c.cell_type == "code"
    assert c.outputs == []
    assert c.metadata == {}


# ─── NotebookExporter ───────────────────────────────────────────────────


def test_export_notebook_structure() -> None:
    exp = NotebookExporter()
    cells = [
        CellResult(cell_type="code", source="print('hi')", outputs=[], execution_count=1),
        CellResult(cell_type="markdown", source="# Title", outputs=[], execution_count=0),
    ]
    nb = exp.export_notebook(cells)
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) == 2
    assert nb["cells"][0]["cell_type"] == "code"
    assert nb["cells"][1]["cell_type"] == "markdown"


def test_export_notebook_code_cell_has_outputs() -> None:
    exp = NotebookExporter()
    cells = [
        CellResult(
            cell_type="code",
            source="print('x')",
            outputs=[{"output_type": "stream", "name": "stdout", "text": "x"}],
            execution_count=1,
        ),
    ]
    nb = exp.export_notebook(cells)
    assert nb["cells"][0]["outputs"][0]["text"] == "x"


def test_export_to_file_roundtrip(tmp_path: Path) -> None:
    exp = NotebookExporter()
    cells = [
        CellResult(cell_type="code", source="print('hi')", outputs=[], execution_count=1),
        CellResult(cell_type="markdown", source="# Hi", outputs=[], execution_count=0),
    ]
    path = tmp_path / "nb.ipynb"
    exp.export_to_file(cells, str(path))
    assert path.exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["nbformat"] == 4


def test_import_notebook(tmp_path: Path) -> None:
    exp = NotebookExporter()
    cells = [
        CellResult(
            cell_type="code",
            source="print('hi')",
            outputs=[{"output_type": "stream", "name": "stdout", "text": "hi"}],
            execution_count=1,
            metadata={"collapsed": False},
        ),
        CellResult(cell_type="markdown", source="# Title", outputs=[], execution_count=0),
    ]
    path = tmp_path / "nb.ipynb"
    exp.export_to_file(cells, str(path))
    imported = exp.import_notebook(str(path))
    assert len(imported) == 2
    assert imported[0].cell_type == "code"
    assert imported[0].source == "print('hi')"
    assert imported[0].execution_count == 1
    assert imported[1].cell_type == "markdown"
    assert imported[1].source == "# Title"


def test_import_notebook_source_as_list(tmp_path: Path) -> None:
    """nbformat stores source as a list of lines sometimes."""
    nb = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {},
        "cells": [
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "source": ["line1\n", "line2"],
                "outputs": [],
            },
        ],
    }
    path = tmp_path / "listsrc.ipynb"
    path.write_text(json.dumps(nb), encoding="utf-8")
    imported = NotebookExporter().import_notebook(str(path))
    assert imported[0].source == "line1\nline2"


# ─── CogGraph integration ───────────────────────────────────────────────


def test_cells_to_nodes_appends_tool_nodes() -> None:
    graph = CogGraph(project_id="proj_1")
    cells = [
        CellResult(cell_type="code", source="print('a')", outputs=[], execution_count=1),
        CellResult(cell_type="markdown", source="# hi", outputs=[], execution_count=0),
        CellResult(cell_type="code", source="print('b')", outputs=[], execution_count=2),
    ]
    nodes = cells_to_nodes(graph, cells)
    assert len(nodes) == 2  # markdown skipped
    assert all(n.kind == NodeKind.tool for n in nodes)
    assert len(graph.nodes) == 2
    assert nodes[0].attributes["execution_count"] == 1


def test_cells_to_nodes_provenance() -> None:
    graph = CogGraph(project_id="proj_1")
    cells = [CellResult(cell_type="code", source="x = 1", outputs=[], execution_count=3)]
    nodes = cells_to_nodes(graph, cells, document_id="doc_42")
    assert nodes[0].provenance[0].document_id == "doc_42"
    assert nodes[0].provenance[0].chunk_id == "cell_3"
