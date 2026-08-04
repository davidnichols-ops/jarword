"""Widget framework — the extension system for cognitive visualizations.

Each widget:
- takes a CogGraph input
- returns a WidgetResult (visualization specification)
- declares which node/edge kinds it consumes

Widgets are registered in a WidgetRegistry. The web UI and CLI can enumerate
available widgets and render them. New widgets are added by implementing the
Widget protocol and registering them — no core changes needed.

This is the extension system. Not every widget needs to be built. The
framework itself is the deliverable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from jarword_core.graph.models import CogGraph, EdgeKind, NodeKind


@dataclass
class WidgetResult:
    """The output of a widget — a visualization specification.

    The `data` dict is widget-specific. The `render_type` tells the frontend
    how to render it (graph, tree, table, timeline, etc.).
    """

    widget_name: str
    render_type: str  # "graph" | "tree" | "table" | "timeline" | "list" | "custom"
    title: str
    description: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class Widget(Protocol):
    """The widget protocol. Implement this in your widget class."""

    name: str
    display_name: str
    description: str
    node_kinds: list[NodeKind]  # which node kinds this widget consumes
    edge_kinds: list[EdgeKind]  # which edge kinds this widget uses

    def render(self, graph: CogGraph) -> WidgetResult:
        """Transform a CogGraph into a visualization specification."""
        ...


class WidgetRegistry:
    """Manages registered widgets."""

    def __init__(self) -> None:
        self._widgets: dict[str, Widget] = {}

    def register(self, widget: Widget) -> None:
        self._widgets[widget.name] = widget

    def unregister(self, name: str) -> None:
        self._widgets.pop(name, None)

    def get(self, name: str) -> Widget | None:
        return self._widgets.get(name)

    def all(self) -> list[Widget]:
        return list(self._widgets.values())

    def names(self) -> list[str]:
        return list(self._widgets.keys())

    def render(self, name: str, graph: CogGraph) -> WidgetResult | None:
        widget = self.get(name)
        if not widget:
            return None
        return widget.render(graph)

    def render_all(self, graph: CogGraph) -> list[WidgetResult]:
        return [w.render(graph) for w in self._widgets.values()]
