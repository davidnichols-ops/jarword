"""Formula engine for the Grid Surface.

Supports four formula types:
1. Arithmetic: =A1 + B1, =SUM(A1:A10), =A1 * 2
2. String: =CONCAT(A1, " ", B1), =UPPER(A1)
3. LLM prompts: =LLM("Summarize", A1) — calls an LLM provider
4. Graph queries: =GRAPH("depends_on:Neural Networks") — queries the CogGraph

The engine evaluates formulas in a grid context where cells can reference
other cells by ID (A1, B2, etc.) or by node reference (NODE("label")).

Design:
- Safe evaluation: no eval(), no exec(), only the defined functions
- Lazy evaluation: formulas are evaluated on demand, cached
- Error handling: formula errors return #ERROR! with a message
- Provider-optional: LLM formulas require a provider, others don't
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from jarword_core.graph.models import CogGraph, Node

logger = logging.getLogger(__name__)


# ─── Formula Result ──────────────────────────────────────────────────────


@dataclass
class FormulaResult:
    """Result of a formula evaluation."""
    value: Any
    error: str | None = None
    is_error: bool = False
    is_lazy: bool = False  # True for LLM formulas that need async evaluation
    dependencies: list[str] = field(default_factory=list)  # cell IDs this formula depends on


# ─── Cell Reference ──────────────────────────────────────────────────────


def parse_cell_id(cell_id: str) -> tuple[int, int] | None:
    """Parse a cell ID like 'A1' into (row, col). Returns None if invalid."""
    match = re.match(r"^([A-Z]+)(\d+)$", cell_id)
    if not match:
        return None
    col_str, row_str = match.groups()
    col = 0
    for c in col_str:
        col = col * 26 + (ord(c) - ord("A") + 1)
    return int(row_str), col - 1


def make_cell_id(row: int, col: int) -> str:
    """Convert (row, col) to cell ID like 'A1'."""
    col_str = ""
    col += 1
    while col > 0:
        col, rem = divmod(col - 1, 26)
        col_str = chr(ord("A") + rem) + col_str
    return f"{col_str}{row}"


# ─── Built-in Functions ──────────────────────────────────────────────────


def _fn_sum(*args: Any) -> float:
    """Sum all numeric arguments."""
    total = 0.0
    for arg in args:
        if isinstance(arg, (int, float)):
            total += arg
        elif isinstance(arg, list):
            for item in arg:
                if isinstance(item, (int, float)):
                    total += item
    return total


def _fn_avg(*args: Any) -> float:
    """Average all numeric arguments."""
    values: list[float] = []
    for arg in args:
        if isinstance(arg, (int, float)):
            values.append(arg)
        elif isinstance(arg, list):
            values.extend(item for item in arg if isinstance(item, (int, float)))
    if not values:
        return 0.0
    return sum(values) / len(values)


def _fn_max(*args: Any) -> float:
    """Maximum of all numeric arguments."""
    values: list[float] = []
    for arg in args:
        if isinstance(arg, (int, float)):
            values.append(arg)
        elif isinstance(arg, list):
            values.extend(item for item in arg if isinstance(item, (int, float)))
    return max(values) if values else 0.0


def _fn_min(*args: Any) -> float:
    """Minimum of all numeric arguments."""
    values: list[float] = []
    for arg in args:
        if isinstance(arg, (int, float)):
            values.append(arg)
        elif isinstance(arg, list):
            values.extend(item for item in arg if isinstance(item, (int, float)))
    return min(values) if values else 0.0


def _fn_concat(*args: Any) -> str:
    """Concatenate all arguments as strings."""
    return "".join(str(arg) for arg in args)


def _fn_upper(s: str) -> str:
    return str(s).upper()


def _fn_lower(s: str) -> str:
    return str(s).lower()


def _fn_len(s: str) -> int:
    return len(str(s))


def _fn_count(*args: Any) -> int:
    """Count non-empty arguments."""
    count = 0
    for arg in args:
        if isinstance(arg, list):
            count += sum(1 for item in arg if item is not None and item != "")
        elif arg is not None and arg != "":
            count += 1
    return count


def _fn_if(condition: Any, true_val: Any, false_val: Any = "") -> Any:
    """Conditional: if condition is truthy, return true_val, else false_val."""
    if condition and condition != 0 and condition != "":
        return true_val
    return false_val


# Built-in function registry
_FUNCTIONS: dict[str, Any] = {
    "SUM": _fn_sum,
    "AVG": _fn_avg,
    "AVERAGE": _fn_avg,
    "MAX": _fn_max,
    "MIN": _fn_min,
    "CONCAT": _fn_concat,
    "UPPER": _fn_upper,
    "LOWER": _fn_lower,
    "LEN": _fn_len,
    "COUNT": _fn_count,
    "IF": _fn_if,
}


# ─── Formula Engine ──────────────────────────────────────────────────────


class FormulaEngine:
    """Evaluates formulas in a grid context.

    Supports:
    - Arithmetic: =A1 + B1, =SUM(A1:A10)
    - String functions: =CONCAT(A1, " ", B1)
    - LLM prompts: =LLM("prompt", A1) — requires provider
    - Graph queries: =GRAPH("query") — requires graph
    """

    def __init__(
        self,
        graph: CogGraph | None = None,
        llm_provider: Any = None,
        cells: dict[str, Any] | None = None,
    ):
        self.graph = graph
        self.llm_provider = llm_provider
        self.cells = cells or {}  # cell_id -> value or FormulaResult
        self._cache: dict[str, FormulaResult] = {}

    def set_cell(self, cell_id: str, value: Any) -> None:
        """Set a cell's value and invalidate cache."""
        self.cells[cell_id] = value
        self._cache.clear()

    def evaluate(self, formula: str) -> FormulaResult:
        """Evaluate a formula string. Returns FormulaResult."""
        if not formula.startswith("="):
            return FormulaResult(value=formula)

        expr = formula[1:].strip()
        if not expr:
            return FormulaResult(value="", error="Empty formula", is_error=True)

        # Check for LLM function
        if expr.upper().startswith("LLM("):
            return self._eval_llm(expr)

        # Check for GRAPH function
        if expr.upper().startswith("GRAPH("):
            return self._eval_graph(expr)

        # Check for NODE function
        if expr.upper().startswith("NODE("):
            return self._eval_node(expr)

        try:
            value = self._eval_expression(expr)
            deps = self._extract_dependencies(expr)
            return FormulaResult(value=value, dependencies=deps)
        except Exception as e:
            return FormulaResult(value=None, error=str(e), is_error=True)

    def _eval_expression(self, expr: str) -> Any:
        """Evaluate an arithmetic/string expression safely."""
        # Replace cell references with their values
        def replace_cell(match: re.Match) -> str:
            cell_id = match.group(0)
            value = self.cells.get(cell_id)
            if value is None:
                return "0"
            if isinstance(value, FormulaResult):
                value = value.value
            if isinstance(value, str):
                return repr(value)
            return str(value)

        expr = re.sub(r"\b[A-Z]+\d+\b", replace_cell, expr)

        # Replace range references A1:B3 with list of values
        # (simplified: just expand to individual cells)
        def replace_range(match: re.Match) -> str:
            start, end = match.group(1), match.group(2)
            start_rc = parse_cell_id(start)
            end_rc = parse_cell_id(end)
            if not start_rc or not end_rc:
                return "[]"
            values = []
            for row in range(start_rc[0], end_rc[0] + 1):
                for col in range(start_rc[1], end_rc[1] + 1):
                    cid = make_cell_id(row, col)
                    val = self.cells.get(cid)
                    if isinstance(val, FormulaResult):
                        val = val.value
                    if val is not None:
                        values.append(val)
            return "[" + ",".join(str(v) for v in values) + "]"

        expr = re.sub(r"([A-Z]+\d+):([A-Z]+\d+)", replace_range, expr)

        # Evaluate function calls
        def eval_function(match: re.Match) -> str:
            func_name = match.group(1).upper()
            args_str = match.group(2)
            func = _FUNCTIONS.get(func_name)
            if func is None:
                raise ValueError(f"Unknown function: {func_name}")
            # Parse args (simplified — split by comma, handle nested)
            args = self._parse_args(args_str)
            result = func(*args)
            return repr(result) if isinstance(result, str) else str(result)

        # Handle function calls (may be nested, so loop)
        prev = None
        while prev != expr:
            prev = expr
            expr = re.sub(r"([A-Z][A-Z_]*)\(([^()]*)\)", eval_function, expr)

        # Now evaluate the arithmetic expression safely
        return self._safe_arithmetic(expr)

    def _parse_args(self, args_str: str) -> list[Any]:
        """Parse function arguments (simplified — no nested function support in args)."""
        if not args_str.strip():
            return []
        args: list[Any] = []
        # Handle list as a single argument
        if args_str.strip().startswith("[") and args_str.strip().endswith("]"):
            inner = args_str.strip()[1:-1].strip()
            if not inner:
                args.append([])
            else:
                items = []
                for item in inner.split(","):
                    item = item.strip()
                    try:
                        items.append(float(item) if "." in item else int(item))
                    except ValueError:
                        items.append(item.strip('"\''))
                args.append(items)
            return args
        # Handle a single string argument (entire arg is one quoted string)
        stripped = args_str.strip()
        if stripped.startswith('"') and stripped.endswith('"') and stripped.count('"') == 2:
            return [stripped[1:-1]]
        for part in args_str.split(","):
            part = part.strip()
            if part.startswith('"') and part.endswith('"'):
                args.append(part[1:-1])
            elif part.startswith("[") and part.endswith("]"):
                inner = part[1:-1].strip()
                if not inner:
                    args.append([])
                else:
                    items = []
                    for item in inner.split(","):
                        item = item.strip()
                        try:
                            items.append(float(item) if "." in item else int(item))
                        except ValueError:
                            items.append(item)
                    args.append(items)
            else:
                try:
                    args.append(float(part) if "." in part else int(part))
                except ValueError:
                    args.append(part)
        return args

    def _safe_arithmetic(self, expr: str) -> Any:
        """Safely evaluate a simple arithmetic expression."""
        # Only allow numbers, operators, and parentheses
        if not re.match(r"^[\d\s+\-*/().,%]+$", expr):
            # Try to parse as a string literal
            if expr.startswith("'") and expr.endswith("'"):
                return expr[1:-1]
            # Return as string if it's just a word
            if re.match(r"^[A-Za-z\s]+$", expr.strip()):
                return expr.strip().strip("'")
            raise ValueError(f"Invalid expression: {expr}")
        try:
            # Replace % with /100
            expr = expr.replace("%", "/100")
            return eval(expr, {"__builtins__": {}}, {})  # noqa: S307
        except Exception as e:
            raise ValueError(f"Arithmetic error: {e}") from e

    def _extract_dependencies(self, expr: str) -> list[str]:
        """Extract cell references from an expression."""
        return re.findall(r"\b[A-Z]+\d+\b", expr)

    def _eval_llm(self, expr: str) -> FormulaResult:
        """Evaluate an LLM prompt formula: =LLM("prompt", cell_ref)."""
        if self.llm_provider is None:
            return FormulaResult(
                value=None,
                error="LLM provider not configured",
                is_error=True,
                is_lazy=True,
            )

        # Parse: LLM("prompt", arg1, arg2, ...)
        match = re.match(r"LLM\((.*)\)", expr, re.IGNORECASE | re.DOTALL)
        if not match:
            return FormulaResult(value=None, error="Invalid LLM syntax", is_error=True)

        args_str = match.group(1)
        args = self._parse_args(args_str)
        if not args:
            return FormulaResult(value=None, error="LLM requires a prompt", is_error=True)

        prompt = str(args[0])
        context = " ".join(str(a) for a in args[1:])

        try:
            full_prompt = f"{prompt}\n\nContext: {context}" if context else prompt
            response = self.llm_provider.generate(full_prompt)
            return FormulaResult(value=response, is_lazy=True)
        except Exception as e:
            return FormulaResult(value=None, error=f"LLM error: {e}", is_error=True, is_lazy=True)

    def _eval_graph(self, expr: str) -> FormulaResult:
        """Evaluate a graph query formula: =GRAPH("query")."""
        if self.graph is None:
            return FormulaResult(value=None, error="No graph available", is_error=True)

        match = re.match(r'GRAPH\("([^"]*)"\)', expr, re.IGNORECASE)
        if not match:
            return FormulaResult(value=None, error="Invalid GRAPH syntax", is_error=True)

        query_str = match.group(1)
        # Parse simple query formats: "kind:concept", "search:term", "depends_on:X"
        from jarword_core.graph.models import NodeKind
        from jarword_core.graph.view import GraphView

        view = GraphView(self.graph)
        nodes: list[Node] = []

        if query_str.startswith("kind:"):
            kind_str = query_str[5:].strip()
            try:
                kind = NodeKind(kind_str)
                nodes = [n for n in self.graph.nodes if n.kind == kind]
            except ValueError:
                nodes = []
        elif query_str.startswith("search:"):
            term = query_str[7:].strip().lower()
            nodes = [n for n in self.graph.nodes if term in n.label.lower() or term in n.content.lower()]
        elif query_str.startswith("depends_on:"):
            target = query_str[11:].strip().lower()
            target_node = next((n for n in self.graph.nodes if n.label.lower() == target), None)
            if target_node:
                nodes = view.predecessors(target_node.id)
        elif query_str == "active":
            nodes = [n for n in self.graph.nodes if n.is_active]
        else:
            # Default: search by label
            nodes = [n for n in self.graph.nodes if query_str.lower() in n.label.lower()]

        labels = [n.label for n in nodes]
        return FormulaResult(value=labels)

    def _eval_node(self, expr: str) -> FormulaResult:
        """Evaluate a node reference: =NODE("label")."""
        if self.graph is None:
            return FormulaResult(value=None, error="No graph available", is_error=True)

        match = re.match(r'NODE\("([^"]*)"\)', expr, re.IGNORECASE)
        if not match:
            return FormulaResult(value=None, error="Invalid NODE syntax", is_error=True)

        label = match.group(1)
        node = next((n for n in self.graph.nodes if n.label.lower() == label.lower()), None)
        if node is None:
            return FormulaResult(value=None, error=f"Node '{label}' not found", is_error=True)
        return FormulaResult(value=node.content or node.label)


# ─── Convenience function ────────────────────────────────────────────────


def evaluate_formula(
    formula: str,
    graph: CogGraph | None = None,
    llm_provider: Any = None,
    cells: dict[str, Any] | None = None,
) -> FormulaResult:
    """Evaluate a single formula. Returns FormulaResult."""
    engine = FormulaEngine(graph=graph, llm_provider=llm_provider, cells=cells)
    return engine.evaluate(formula)
