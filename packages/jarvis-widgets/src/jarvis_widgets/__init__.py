"""jarvis-widgets — cognitive widget framework for Jarvis Word."""

from jarvis_widgets.registry import Widget, WidgetRegistry, WidgetResult
from jarvis_widgets.widgets import (
    ArchitectureWidget,
    DecisionWidget,
    PuzzleWidget,
    TimelineWidget,
    default_registry,
)

__all__ = [
    "Widget",
    "WidgetRegistry",
    "WidgetResult",
    "DecisionWidget",
    "TimelineWidget",
    "ArchitectureWidget",
    "PuzzleWidget",
    "default_registry",
]
