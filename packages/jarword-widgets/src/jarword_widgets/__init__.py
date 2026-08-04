"""jarword-widgets — cognitive widget framework for Jarword."""

from jarword_widgets.registry import Widget, WidgetRegistry, WidgetResult
from jarword_widgets.widgets import (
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
