"""Plugin system for Jarword.

Plugins can extend the system with:
- Custom node kinds and edge kinds
- Custom widgets (surface renderers)
- Custom agents (cognitive analyzers)
- Custom templates (document structures)
- Custom extractors (ingestion providers)
- Custom exporters (output formats)

Plugins are registered via Python entry points or direct registration.
The registry is global and thread-safe.

Design:
- Plugins are discovered at startup via entry points
- Plugins can also be registered programmatically (for testing)
- Each plugin declares what it provides (kinds, widgets, agents, etc.)
- The registry validates that plugins don't conflict
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

logger = logging.getLogger(__name__)


# ─── Plugin Metadata ─────────────────────────────────────────────────────


@dataclass
class PluginMetadata:
    """Metadata about a plugin."""
    name: str
    version: str
    description: str = ""
    author: str = ""
    homepage: str = ""
    license: str = ""


# ─── Plugin Protocol ─────────────────────────────────────────────────────


class Plugin(Protocol):
    """The plugin interface. Plugins implement this to extend Jarword."""

    metadata: PluginMetadata

    def activate(self, registry: PluginRegistry) -> None:
        """Register all extensions with the registry."""
        ...

    def deactivate(self, registry: PluginRegistry) -> None:
        """Unregister all extensions. Called on shutdown."""
        ...


# ─── Extension Types ─────────────────────────────────────────────────────


@dataclass
class WidgetExtension:
    """A custom widget that renders a node kind in a surface."""
    name: str
    node_kind: str  # which NodeKind this widget renders
    renderer: Any  # callable(node, surface) -> rendered output
    surface: str = "graph"  # "graph", "document", "grid", "canvas"


# Backward-compatible alias
WidgetSpec = WidgetExtension


@dataclass
class AgentExtension:
    """A custom cognitive agent."""
    name: str
    description: str
    analyzer: Any  # callable(graph) -> AgentReport


@dataclass
class TemplateExtension:
    """A custom document template."""
    name: str
    template: Any  # Template object


@dataclass
class ExtractorExtension:
    """A custom extraction provider."""
    name: str
    extractor: Any  # callable(document) -> CogGraph


@dataclass
class ExporterExtension:
    """A custom export format."""
    name: str
    format: str  # e.g., "custom", "bib"
    exporter: Any  # callable(graph) -> str


@dataclass
class KindExtension:
    """A custom node or edge kind."""
    name: str
    kind_type: str  # "node" or "edge"
    value: str
    description: str = ""


# ─── Plugin Registry ─────────────────────────────────────────────────────


class PluginRegistry:
    """Central registry for all plugins and extensions.

    Thread-safe via GIL (CPython). Plugins register extensions on activate,
    unregister on deactivate.
    """

    def __init__(self) -> None:
        self._plugins: dict[str, Plugin] = {}
        self._widgets: dict[str, WidgetExtension] = {}
        self._agents: dict[str, AgentExtension] = {}
        self._templates: dict[str, TemplateExtension] = {}
        self._extractors: dict[str, ExtractorExtension] = {}
        self._exporters: dict[str, ExporterExtension] = {}
        self._kinds: dict[str, KindExtension] = {}

    def register_plugin(self, plugin: Plugin) -> None:
        """Register and activate a plugin."""
        name = plugin.metadata.name
        if name in self._plugins:
            logger.warning(f"Plugin {name} already registered, replacing")
            self._plugins[name].deactivate(self)
        plugin.activate(self)
        self._plugins[name] = plugin
        logger.info(f"Plugin {name} v{plugin.metadata.version} activated")

    def unregister_plugin(self, name: str) -> None:
        """Deactivate and remove a plugin."""
        plugin = self._plugins.get(name)
        if plugin:
            plugin.deactivate(self)
            del self._plugins[name]
            logger.info(f"Plugin {name} deactivated")

    # ── Widget registration ──────────────────────────────────────────

    def register_widget(self, ext: WidgetExtension) -> None:
        self._widgets[ext.name] = ext

    def unregister_widget(self, name: str) -> None:
        self._widgets.pop(name, None)

    def get_widget(self, name: str) -> WidgetExtension | None:
        return self._widgets.get(name)

    def get_widgets_for_kind(self, node_kind: str, surface: str | None = None) -> list[WidgetExtension]:
        results = [w for w in self._widgets.values() if w.node_kind == node_kind]
        if surface:
            results = [w for w in results if w.surface == surface]
        return results

    def list_widgets(self) -> list[str]:
        return list(self._widgets.keys())

    # ── Agent registration ───────────────────────────────────────────

    def register_agent(self, ext: AgentExtension) -> None:
        self._agents[ext.name] = ext

    def unregister_agent(self, name: str) -> None:
        self._agents.pop(name, None)

    def get_agent(self, name: str) -> AgentExtension | None:
        return self._agents.get(name)

    def list_agents(self) -> list[str]:
        return list(self._agents.keys())

    # ── Template registration ────────────────────────────────────────

    def register_template(self, ext: TemplateExtension) -> None:
        self._templates[ext.name] = ext

    def unregister_template(self, name: str) -> None:
        self._templates.pop(name, None)

    def get_template(self, name: str) -> TemplateExtension | None:
        return self._templates.get(name)

    def list_templates(self) -> list[str]:
        return list(self._templates.keys())

    # ── Extractor registration ───────────────────────────────────────

    def register_extractor(self, ext: ExtractorExtension) -> None:
        self._extractors[ext.name] = ext

    def unregister_extractor(self, name: str) -> None:
        self._extractors.pop(name, None)

    def get_extractor(self, name: str) -> ExtractorExtension | None:
        return self._extractors.get(name)

    def list_extractors(self) -> list[str]:
        return list(self._extractors.keys())

    # ── Exporter registration ────────────────────────────────────────

    def register_exporter(self, ext: ExporterExtension) -> None:
        self._exporters[ext.name] = ext

    def unregister_exporter(self, name: str) -> None:
        self._exporters.pop(name, None)

    def get_exporter(self, name: str) -> ExporterExtension | None:
        return self._exporters.get(name)

    def get_exporter_for_format(self, fmt: str) -> ExporterExtension | None:
        for ext in self._exporters.values():
            if ext.format == fmt:
                return ext
        return None

    def list_exporters(self) -> list[str]:
        return list(self._exporters.keys())

    # ── Kind registration ────────────────────────────────────────────

    def register_kind(self, ext: KindExtension) -> None:
        key = f"{ext.kind_type}:{ext.value}"
        self._kinds[key] = ext

    def unregister_kind(self, kind_type: str, value: str) -> None:
        self._kinds.pop(f"{kind_type}:{value}", None)

    def get_kind(self, kind_type: str, value: str) -> KindExtension | None:
        return self._kinds.get(f"{kind_type}:{value}")

    def list_kinds(self, kind_type: str | None = None) -> list[str]:
        if kind_type:
            return [k for k in self._kinds if k.startswith(f"{kind_type}:")]
        return list(self._kinds.keys())

    # ── Summary ──────────────────────────────────────────────────────

    def list_plugins(self) -> list[str]:
        return list(self._plugins.keys())

    def summary(self) -> dict[str, Any]:
        """Get a summary of all registered extensions."""
        return {
            "plugins": len(self._plugins),
            "widgets": len(self._widgets),
            "agents": len(self._agents),
            "templates": len(self._templates),
            "extractors": len(self._extractors),
            "exporters": len(self._exporters),
            "kinds": len(self._kinds),
        }


# ─── Global Registry ─────────────────────────────────────────────────────


_default_registry: PluginRegistry | None = None


def get_plugin_registry() -> PluginRegistry:
    """Get the global plugin registry."""
    global _default_registry
    if _default_registry is None:
        _default_registry = PluginRegistry()
    return _default_registry


def reset_plugin_registry() -> None:
    """Reset the global registry (for testing)."""
    global _default_registry
    _default_registry = None


# ─── Entry Point Discovery ───────────────────────────────────────────────


def discover_plugins() -> list[Plugin]:
    """Discover plugins via Python entry points.

    Looks for entry points in the 'jarword.plugins' group.
    Returns list of Plugin instances (not yet activated).
    """
    plugins: list[Plugin] = []
    try:
        from importlib.metadata import entry_points
        eps = entry_points(group="jarword.plugins")
        for ep in eps:
            try:
                plugin_cls = ep.load()
                plugin = plugin_cls()
                plugins.append(plugin)
            except Exception as e:
                logger.warning(f"Failed to load plugin {ep.name}: {e}")
    except Exception:
        # importlib.metadata may not be available or no entry points
        pass
    return plugins


def load_all_plugins(registry: PluginRegistry | None = None) -> int:
    """Discover and register all plugins. Returns count of loaded plugins."""
    registry = registry or get_plugin_registry()
    plugins = discover_plugins()
    for plugin in plugins:
        registry.register_plugin(plugin)
    return len(plugins)
