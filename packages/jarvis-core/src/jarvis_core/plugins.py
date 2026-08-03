"""Plugin protocol — entry-point-based extension system.

Plugins are Python entry points, not a marketplace. A plugin declares which
event kinds it subscribes to and which widget(s) it contributes. No store,
no signing (yet). Just a protocol and an entry-point registry.

Usage in a plugin's pyproject.toml:
    [project.entry-points."jarvis.plugins"]
    research = "jarvis_research.plugin:ResearchPlugin"

The plugin loader discovers all registered entry points at startup.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from jarvis_core.events import Event, EventBus, EventKind


@dataclass
class WidgetSpec:
    """A widget contributed by a plugin."""

    name: str
    display_name: str
    description: str = ""
    node_kinds: list[str] = field(default_factory=list)  # which node kinds this widget consumes
    edge_kinds: list[str] = field(default_factory=list)
    component: str = ""  # frontend component name (registered in the web app)


@runtime_checkable
class Plugin(Protocol):
    """The plugin protocol. Implement this in your plugin class."""

    name: str
    version: str

    def events(self) -> list[EventKind]:
        """Which event kinds this plugin subscribes to."""
        ...

    async def handle(self, event: Event, ctx: Any) -> None:
        """Handle an event. ctx is the runtime context (store, bus, etc.)."""
        ...

    def widgets(self) -> list[WidgetSpec]:
        """Widgets this plugin contributes to the UI."""
        ...


class PluginRegistry:
    """Manages loaded plugins and their subscriptions."""

    def __init__(self) -> None:
        self._plugins: dict[str, Plugin] = {}
        self._widgets: list[WidgetSpec] = []

    def register(self, plugin: Plugin) -> None:
        self._plugins[plugin.name] = plugin
        self._widgets.extend(plugin.widgets())

    def unregister(self, name: str) -> None:
        plugin = self._plugins.pop(name, None)
        if plugin:
            self._widgets = [w for w in self._widgets if w.name not in {pw.name for pw in plugin.widgets()}]

    def get(self, name: str) -> Plugin | None:
        return self._plugins.get(name)

    def all(self) -> list[Plugin]:
        return list(self._plugins.values())

    def widgets(self) -> list[WidgetSpec]:
        return list(self._widgets)

    def wire(self, bus: EventBus, ctx: Any) -> None:
        """Subscribe all plugins to their declared events on the given bus."""
        for plugin in self._plugins.values():
            for kind in plugin.events():
                bus.subscribe(kind, lambda e, p=plugin: _wrap_handler(p, e, ctx))


def _wrap_handler(plugin: Plugin, event: Event, ctx: Any) -> None:
    """Wrap an async handler for sync bus usage."""
    import asyncio
    result = plugin.handle(event, ctx)
    if asyncio.iscoroutine(result):
        # Run in event loop if one exists, otherwise create one
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Schedule it
                asyncio.ensure_future(result)
            else:
                loop.run_until_complete(result)
        except RuntimeError:
            asyncio.run(result)


def discover_plugins() -> PluginRegistry:
    """Discover plugins via entry points. Returns a registry."""
    registry = PluginRegistry()
    try:
        from importlib.metadata import entry_points
        eps = entry_points(group="jarvis.plugins")
        for ep in eps:
            try:
                plugin_cls = ep.load()
                plugin = plugin_cls()
                registry.register(plugin)
            except Exception as e:
                import warnings
                warnings.warn(f"Failed to load plugin {ep.name}: {e}", stacklevel=2)
    except Exception:
        pass  # No entry points installed — that's fine
    return registry
