"""wordis-widgets — cognitive widget framework for Wordis."""

from wordis_widgets.registry import Widget, WidgetRegistry, WidgetResult
from wordis_widgets.widgets import (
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
