"""Jupyter kernel integration for Jarword code execution cells.

This module provides a backend for executing code in Jupyter kernels from
within the document editor. It is designed to degrade gracefully when
Jupyter is not installed: kernel management and code execution fall back to
mock implementations that return informative results instead of raising.

The module is intentionally framework-light. The real Jupyter stack
(`jupyter_client`, `ipykernel`) is imported lazily and only when available.
All public classes accept a ``JupyterKernelManager`` so they can be unit
tested with mocks.

Public surface:
- ``is_jupyter_available`` — detect the real Jupyter client library.
- ``JupyterKernelManager`` — start/stop/list/restart kernel sessions.
- ``CodeExecutor`` — run code in a kernel, returning ``ExecutionResult`` /
  ``CellResult`` objects.
- ``NotebookExporter`` — serialize executed cells to/from ``.ipynb``.
- ``ExecutionResult`` / ``CellResult`` — typed result containers.
"""

from __future__ import annotations

import ast
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from jarword_core.graph.models import CogGraph, Node, NodeKind

if TYPE_CHECKING:
    from collections.abc import Sequence


# ─── Availability detection ─────────────────────────────────────────────


def is_jupyter_available() -> bool:
    """Return ``True`` when ``jupyter_client`` is importable.

    The check is cheap and side-effect free. It is used by the executor and
    kernel manager to decide whether to use the real Jupyter stack or the
    mock fallback.
    """

    try:
        import jupyter_client  # noqa: F401
    except Exception:  # noqa: BLE001 - any import failure means "not available"
        return False
    return True


# ─── Result dataclasses ─────────────────────────────────────────────────


@dataclass
class ExecutionResult:
    """The outcome of executing a code string in a kernel.

    ``status`` is one of ``"ok"``, ``"error"``, ``"timeout"``. When the
    status is ``"error"``, ``error_name``/``error_value``/``traceback`` are
    populated. ``result`` holds the last expression value when the kernel
    exposes one (mock execution leaves this as ``None``).
    """

    status: str
    stdout: str = ""
    stderr: str = ""
    result: Any = None
    execution_count: int = 0
    error_name: str | None = None
    error_value: str | None = None
    traceback: list[str] = field(default_factory=list)


@dataclass
class CellResult:
    """A single notebook cell after execution.

    ``outputs`` is a list of dicts, each describing one output stream. The
    canonical shapes are::

        {"type": "stream", "name": "stdout", "text": "..."}
        {"type": "stream", "name": "stderr", "text": "..."}
        {"type": "error", "ename": "...", "evalue": "...", "traceback": [...]}
        {"type": "execute_result", "data": {"text/plain": "..."}, "execution_count": 1}

    ``metadata`` is freeform and round-trips through ``.ipynb``.
    """

    cell_type: str = "code"
    source: str = ""
    outputs: list[dict] = field(default_factory=list)
    execution_count: int = 0
    metadata: dict = field(default_factory=dict)


# ─── Kernel manager ─────────────────────────────────────────────────────


class JupyterKernelManager:
    """Manage Jupyter kernel sessions.

    When Jupyter is installed, kernel lifecycle is delegated to
    ``jupyter_client``. When it is not, an in-process mock kernel is
    created so the rest of the editor can still function (and so tests run
    without a Jupyter dependency).

    Each kernel is tracked in ``self._kernels`` as a dict with at least
    ``kernel_id``, ``kernel_name``, ``status``, and ``started_at``.
    """

    def __init__(self) -> None:
        self._kernels: dict[str, dict] = {}
        self._clients: dict[str, Any] = {}
        self._available: bool = is_jupyter_available()

    # ── lifecycle ──────────────────────────────────────────────────────

    def start_kernel(self, kernel_name: str = "python3") -> str:
        """Start a kernel and return its id.

        The id is a short uuid hex. The real implementation uses
        ``jupyter_client.manager.start_new_kernel``; the mock implementation
        records a synthetic session.
        """

        kernel_id = uuid.uuid4().hex[:12]
        record: dict = {
            "kernel_id": kernel_id,
            "kernel_name": kernel_name,
            "status": "running",
            "started_at": time.time(),
            "mock": not self._available,
        }
        self._kernels[kernel_id] = record

        if self._available:
            try:
                from jupyter_client.manager import start_new_kernel

                km, kc = start_new_kernel(kernel_name=kernel_name)
                record["km"] = km
                record["kc"] = kc
                self._clients[kernel_id] = (km, kc)
            except Exception:  # noqa: BLE001 - fall back to mock on failure
                record["mock"] = True
                record["status"] = "running"

        return kernel_id

    def stop_kernel(self, kernel_id: str) -> bool:
        """Stop a kernel. Returns ``True`` if it was running and is now stopped."""

        record = self._kernels.get(kernel_id)
        if record is None:
            return False
        if record.get("status") != "running":
            return False

        if not record.get("mock", False):
            km, kc = self._clients.get(kernel_id, (None, None))
            try:
                if kc is not None:
                    kc.stop_channels()
                if km is not None:
                    km.shutdown_kernel(now=True)
            except Exception:  # noqa: BLE001 - best effort shutdown
                pass
            self._clients.pop(kernel_id, None)

        record["status"] = "stopped"
        return True

    def list_kernels(self) -> list[dict]:
        """Return a list of kernel records (without internal client objects)."""

        out: list[dict] = []
        for record in self._kernels.values():
            out.append(
                {
                    "kernel_id": record["kernel_id"],
                    "kernel_name": record["kernel_name"],
                    "status": record["status"],
                    "started_at": record["started_at"],
                    "mock": record.get("mock", False),
                }
            )
        return out

    def is_kernel_available(self, kernel_id: str) -> bool:
        """Return ``True`` if the kernel exists and is running."""

        record = self._kernels.get(kernel_id)
        return bool(record is not None and record["status"] == "running")

    def restart_kernel(self, kernel_id: str) -> bool:
        """Restart a running kernel. Returns ``True`` on success.

        For mock kernels this is a no-op that keeps the same id. For real
        kernels it delegates to ``KernelManager.restart_kernel``.
        """

        record = self._kernels.get(kernel_id)
        if record is None:
            return False
        if record.get("status") != "running":
            return False

        if not record.get("mock", False):
            km, _ = self._clients.get(kernel_id, (None, None))
            try:
                if km is not None:
                    km.restart_kernel()
            except Exception:  # noqa: BLE001 - fall back to marking restarted
                pass

        record["started_at"] = time.time()
        return True

    # ── internal helpers (used by CodeExecutor) ────────────────────────

    def _get_client(self, kernel_id: str) -> Any:
        """Return the kernel client for real kernels, or ``None`` for mock."""

        if not self._available:
            return None
        pair = self._clients.get(kernel_id)
        return pair[1] if pair else None

    def _is_mock(self, kernel_id: str) -> bool:
        record = self._kernels.get(kernel_id)
        return bool(record is None or record.get("mock", False))


# ─── Code executor ──────────────────────────────────────────────────────


class CodeExecutor:
    """Execute code in a Jupyter kernel.

    The executor is constructed with a ``JupyterKernelManager``. Each call
    to ``execute`` / ``execute_cell`` runs code in the named kernel and
    returns a typed result. When the kernel is a mock (or Jupyter is not
    installed), a deterministic mock result is returned so the editor can
    still show output.
    """

    def __init__(self, kernel_manager: JupyterKernelManager) -> None:
        self.kernel_manager = kernel_manager
        self._execution_counts: dict[str, int] = {}

    # ── public API ──────────────────────────────────────────────────────

    def execute(
        self,
        kernel_id: str,
        code: str,
        timeout: int = 30,
    ) -> ExecutionResult:
        """Execute ``code`` in ``kernel_id`` and return an ``ExecutionResult``.

        Handles stdout, stderr, return values, errors, and timeouts. When
        the kernel is missing or stopped, an ``error`` result is returned
        rather than raising.
        """

        if not self.kernel_manager.is_kernel_available(kernel_id):
            return ExecutionResult(
                status="error",
                stderr=f"kernel {kernel_id} is not available",
                error_name="KernelUnavailable",
                error_value=f"kernel {kernel_id} is not available",
                traceback=[],
            )

        count = self._next_count(kernel_id)

        if self.kernel_manager._is_mock(kernel_id):  # noqa: SLF001
            return self._mock_execute(code, count)

        client = self.kernel_manager._get_client(kernel_id)  # noqa: SLF001
        if client is None:
            return self._mock_execute(code, count)
        return self._real_execute(client, code, count, timeout)

    def execute_cell(self, kernel_id: str, code: str) -> CellResult:
        """Execute a notebook cell and return a ``CellResult``.

        This is a thin wrapper over ``execute`` that packages the execution
        outputs into the ``.ipynb``-compatible output dict format.
        """

        result = self.execute(kernel_id, code)
        outputs: list[dict] = []

        if result.stdout:
            outputs.append(
                {"output_type": "stream", "name": "stdout", "text": result.stdout},
            )
        if result.stderr:
            outputs.append(
                {"output_type": "stream", "name": "stderr", "text": result.stderr},
            )
        if result.status == "error":
            outputs.append(
                {
                    "output_type": "error",
                    "ename": result.error_name or "Error",
                    "evalue": result.error_value or "",
                    "traceback": result.traceback,
                },
            )
        elif result.result is not None:
            outputs.append(
                {
                    "output_type": "execute_result",
                    "data": {"text/plain": str(result.result)},
                    "execution_count": result.execution_count,
                },
            )

        return CellResult(
            cell_type="code",
            source=code,
            outputs=outputs,
            execution_count=result.execution_count,
            metadata={},
        )

    # ── internals ───────────────────────────────────────────────────────

    def _next_count(self, kernel_id: str) -> int:
        count = self._execution_counts.get(kernel_id, 0) + 1
        self._execution_counts[kernel_id] = count
        return count

    def _mock_execute(self, code: str, count: int) -> ExecutionResult:
        """Produce a deterministic mock result for ``code``.

        The mock recognises a few common patterns so tests can assert on
        meaningful output:
        - ``print(...)`` calls are captured as stdout.
        - ``1/0`` raises a ZeroDivisionError.
        - ``raise ValueError(...)`` raises with the given message.
        - An expression statement with no print is returned as ``result``.
        """

        text = code.strip()
        stdout_lines: list[str] = []

        # Simulate print(...) calls line by line.
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("print(") and stripped.endswith(")"):
                inner = stripped[len("print(") : -1]
                # Strip surrounding quotes if present.
                if len(inner) >= 2 and inner[0] in "\"'" and inner[-1] == inner[0]:
                    stdout_lines.append(inner[1:-1])
                else:
                    stdout_lines.append(inner)

        # Error simulation.
        if "1 / 0" in text or "1/0" in text:
            return ExecutionResult(
                status="error",
                stdout="\n".join(stdout_lines),
                stderr="ZeroDivisionError: division by zero",
                execution_count=count,
                error_name="ZeroDivisionError",
                error_value="division by zero",
                traceback=[
                    "Traceback (most recent call last):",
                    '  File "<cell>", line 1, in <module>',
                    "    1 / 0",
                    "ZeroDivisionError: division by zero",
                ],
            )

        if text.startswith("raise ValueError(") and text.endswith(")"):
            inner = text[len("raise ValueError(") : -1]
            if len(inner) >= 2 and inner[0] in "\"'" and inner[-1] == inner[0]:
                inner = inner[1:-1]
            return ExecutionResult(
                status="error",
                stdout="\n".join(stdout_lines),
                stderr=f"ValueError: {inner}",
                execution_count=count,
                error_name="ValueError",
                error_value=inner,
                traceback=[
                    "Traceback (most recent call last):",
                    '  File "<cell>", line 1, in <module>',
                    f"    raise ValueError({inner!r})",
                    f"ValueError: {inner}",
                ],
            )

        if text.startswith("raise "):
            err = text[len("raise ") :].strip()
            return ExecutionResult(
                status="error",
                stdout="\n".join(stdout_lines),
                stderr=err,
                execution_count=count,
                error_name=err.split("(")[0].split(":")[0].strip() or "Error",
                error_value=err,
                traceback=["Traceback (most recent call last):", err],
            )

        # Determine a return value for a trailing expression.
        result: Any = None
        if not stdout_lines:
            # Heuristic: a single bare expression becomes the result.
            if "\n" not in text and not text.endswith(":") and "=" not in text:
                try:
                    result = eval(text, {"__builtins__": {}}, {})  # noqa: S307
                except Exception:  # noqa: BLE001 - not an expression
                    result = None

        return ExecutionResult(
            status="ok",
            stdout="\n".join(stdout_lines),
            stderr="",
            result=result,
            execution_count=count,
        )

    def _real_execute(
        self,
        client: Any,
        code: str,
        count: int,
        timeout: int,
    ) -> ExecutionResult:
        """Execute code against a real ``jupyter_client`` kernel client."""

        stdout: list[str] = []
        stderr: list[str] = []
        result: Any = None
        status = "ok"
        error_name: str | None = None
        error_value: str | None = None
        traceback: list[str] = []

        try:
            client.execute(code)
            try:
                while True:
                    msg = client.get_iopub_msg(timeout=timeout)
                    content = msg.get("content", {})
                    msg_type = msg.get("msg_type")

                    if msg_type == "stream":
                        name = content.get("name", "stdout")
                        text = content.get("text", "")
                        if name == "stderr":
                            stderr.append(text)
                        else:
                            stdout.append(text)
                    elif msg_type == "execute_result":
                        data = content.get("data", {})
                        raw = data.get("text/plain")
                        if isinstance(raw, str):
                            try:
                                result = ast.literal_eval(raw)
                            except (ValueError, SyntaxError):
                                result = raw
                        else:
                            result = raw
                    elif msg_type == "error":
                        status = "error"
                        error_name = content.get("ename", "Error")
                        error_value = content.get("evalue", "")
                        traceback = list(content.get("traceback", []))
                    elif msg_type == "status":
                        if content.get("execution_state") == "idle":
                            break
            except Exception:  # noqa: BLE001 - timeout / channel closed
                status = "timeout"
                stderr.append(f"execution timed out after {timeout}s")
        except Exception as exc:  # noqa: BLE001 - kernel communication failure
            status = "error"
            error_name = type(exc).__name__
            error_value = str(exc)
            traceback = [f"{type(exc).__name__}: {exc}"]

        return ExecutionResult(
            status=status,
            stdout="".join(stdout),
            stderr="".join(stderr),
            result=result,
            execution_count=count,
            error_name=error_name,
            error_value=error_value,
            traceback=traceback,
        )


# ─── Notebook exporter ──────────────────────────────────────────────────


class NotebookExporter:
    """Serialize executed cells to/from Jupyter ``.ipynb`` notebooks.

    The exporter produces nbformat 4-compatible dicts. It does not require
    the ``nbformat`` package; the structure is constructed directly so the
    module stays dependency-light.
    """

    NBFORMAT = 4
    NBFORMAT_MINOR = 5

    def export_notebook(self, cells: Sequence[CellResult]) -> dict:
        """Return a notebook dict (nbformat 4) built from ``cells``."""

        nb_cells: list[dict] = []
        for cell in cells:
            if cell.cell_type == "markdown":
                nb_cells.append(
                    {
                        "cell_type": "markdown",
                        "metadata": dict(cell.metadata),
                        "source": cell.source,
                    },
                )
            else:
                nb_cells.append(
                    {
                        "cell_type": "code",
                        "execution_count": cell.execution_count,
                        "metadata": dict(cell.metadata),
                        "source": cell.source,
                        "outputs": [dict(o) for o in cell.outputs],
                    },
                )

        return {
            "nbformat": self.NBFORMAT,
            "nbformat_minor": self.NBFORMAT_MINOR,
            "metadata": {
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                },
                "language_info": {
                    "name": "python",
                    "version": "3.11",
                    "mimetype": "text/x-python",
                    "file_extension": ".py",
                },
            },
            "cells": nb_cells,
        }

    def export_to_file(self, cells: Sequence[CellResult], path: str) -> None:
        """Write a notebook built from ``cells`` to ``path`` as ``.ipynb`` JSON."""

        notebook = self.export_notebook(cells)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(notebook, fh, indent=1, ensure_ascii=False)
            fh.write("\n")

    def import_notebook(self, path: str) -> list[CellResult]:
        """Read a ``.ipynb`` file and return a list of ``CellResult``."""

        with open(path, encoding="utf-8") as fh:
            notebook = json.load(fh)

        cells: list[CellResult] = []
        for raw in notebook.get("cells", []):
            cell_type = raw.get("cell_type", "code")
            source = raw.get("source", "")
            if isinstance(source, list):
                source = "".join(source)
            outputs = list(raw.get("outputs", []))
            execution_count = raw.get("execution_count") or 0
            metadata = dict(raw.get("metadata", {}))
            cells.append(
                CellResult(
                    cell_type=cell_type,
                    source=source,
                    outputs=outputs,
                    execution_count=execution_count,
                    metadata=metadata,
                ),
            )
        return cells


# ─── CogGraph integration helper ────────────────────────────────────────


def cells_to_nodes(
    graph: CogGraph,
    cells: Sequence[CellResult],
    *,
    document_id: str = "notebook",
) -> list[Node]:
    """Append one ``Node`` (kind ``tool``) per executed code cell to ``graph``.

    This is a convenience bridge between notebook execution and the CogGraph
    IR: each code cell becomes a ``tool`` node whose ``content`` is the cell
    source and whose ``metadata`` carries the execution count and output
    count. Returns the list of created nodes.
    """

    from jarword_core.graph.models import Provenance

    created: list[Node] = []
    for cell in cells:
        if cell.cell_type != "code":
            continue
        prov = Provenance(
            document_id=document_id,
            chunk_id=f"cell_{cell.execution_count}",
            char_start=0,
            char_end=len(cell.source),
            snippet=cell.source[:80],
        )
        node = Node(
            kind=NodeKind.tool,
            label=f"cell[{cell.execution_count}]",
            content=cell.source,
            provenance=[prov],
            confidence=1.0,
            attributes={
                "execution_count": cell.execution_count,
                "output_count": len(cell.outputs),
                "cell_type": cell.cell_type,
            },
        )
        graph.nodes.append(node)
        created.append(node)
    return created
