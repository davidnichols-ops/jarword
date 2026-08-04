"""Tests for the plugin system."""

from __future__ import annotations

from jarword_core.plugins import (
    AgentExtension,
    ExporterExtension,
    ExtractorExtension,
    KindExtension,
    PluginMetadata,
    PluginRegistry,
    TemplateExtension,
    WidgetExtension,
    get_plugin_registry,
    reset_plugin_registry,
)

# ─── Mock Plugin ─────────────────────────────────────────────────────────


class MockPlugin:
    """A mock plugin for testing."""

    def __init__(self, name: str = "test-plugin", version: str = "1.0.0"):
        self.metadata = PluginMetadata(name=name, version=version, description="Test plugin")
        self.activated = False
        self.deactivated = False

    def activate(self, registry: PluginRegistry) -> None:
        self.activated = True
        registry.register_widget(WidgetExtension(
            name=f"{self.metadata.name}_widget",
            node_kind="concept",
            renderer=lambda node, surface: f"rendered {node}",
        ))

    def deactivate(self, registry: PluginRegistry) -> None:
        self.deactivated = True
        registry.unregister_widget(f"{self.metadata.name}_widget")


# ─── Tests ───────────────────────────────────────────────────────────────


class TestPluginRegistry:
    def test_register_and_unregister_plugin(self):
        registry = PluginRegistry()
        plugin = MockPlugin()
        registry.register_plugin(plugin)
        assert plugin.activated
        assert "test-plugin" in registry.list_plugins()

        registry.unregister_plugin("test-plugin")
        assert plugin.deactivated
        assert "test-plugin" not in registry.list_plugins()

    def test_register_replaces_existing(self):
        registry = PluginRegistry()
        plugin1 = MockPlugin(name="test", version="1.0")
        plugin2 = MockPlugin(name="test", version="2.0")
        registry.register_plugin(plugin1)
        registry.register_plugin(plugin2)
        assert plugin1.deactivated
        assert plugin2.activated

    def test_unregister_nonexistent_no_error(self):
        registry = PluginRegistry()
        registry.unregister_plugin("nonexistent")  # should not raise


class TestWidgetExtensions:
    def test_register_and_get_widget(self):
        registry = PluginRegistry()
        ext = WidgetExtension(name="my_widget", node_kind="concept", renderer=lambda n, s: "ok")
        registry.register_widget(ext)
        assert registry.get_widget("my_widget") is ext

    def test_get_widgets_for_kind(self):
        registry = PluginRegistry()
        registry.register_widget(WidgetExtension(name="w1", node_kind="concept", renderer=lambda n, s: "ok"))
        registry.register_widget(WidgetExtension(name="w2", node_kind="claim", renderer=lambda n, s: "ok"))
        registry.register_widget(WidgetExtension(name="w3", node_kind="concept", renderer=lambda n, s: "ok", surface="grid"))
        results = registry.get_widgets_for_kind("concept")
        assert len(results) == 2

    def test_get_widgets_for_kind_and_surface(self):
        registry = PluginRegistry()
        registry.register_widget(WidgetExtension(name="w1", node_kind="concept", renderer=lambda n, s: "ok", surface="graph"))
        registry.register_widget(WidgetExtension(name="w2", node_kind="concept", renderer=lambda n, s: "ok", surface="grid"))
        results = registry.get_widgets_for_kind("concept", surface="grid")
        assert len(results) == 1
        assert results[0].name == "w2"

    def test_unregister_widget(self):
        registry = PluginRegistry()
        registry.register_widget(WidgetExtension(name="w", node_kind="c", renderer=lambda n, s: "ok"))
        registry.unregister_widget("w")
        assert registry.get_widget("w") is None

    def test_list_widgets(self):
        registry = PluginRegistry()
        registry.register_widget(WidgetExtension(name="w1", node_kind="c", renderer=lambda n, s: "ok"))
        registry.register_widget(WidgetExtension(name="w2", node_kind="c", renderer=lambda n, s: "ok"))
        assert set(registry.list_widgets()) == {"w1", "w2"}


class TestAgentExtensions:
    def test_register_and_get_agent(self):
        registry = PluginRegistry()
        ext = AgentExtension(name="my_agent", description="test", analyzer=lambda g: None)
        registry.register_agent(ext)
        assert registry.get_agent("my_agent") is ext

    def test_list_agents(self):
        registry = PluginRegistry()
        registry.register_agent(AgentExtension(name="a1", description="t", analyzer=lambda g: None))
        registry.register_agent(AgentExtension(name="a2", description="t", analyzer=lambda g: None))
        assert set(registry.list_agents()) == {"a1", "a2"}


class TestTemplateExtensions:
    def test_register_and_get_template(self):
        registry = PluginRegistry()
        ext = TemplateExtension(name="my_template", template={"sections": []})
        registry.register_template(ext)
        assert registry.get_template("my_template") is ext


class TestExtractorExtensions:
    def test_register_and_get_extractor(self):
        registry = PluginRegistry()
        ext = ExtractorExtension(name="my_extractor", extractor=lambda doc: None)
        registry.register_extractor(ext)
        assert registry.get_extractor("my_extractor") is ext


class TestExporterExtensions:
    def test_register_and_get_exporter(self):
        registry = PluginRegistry()
        ext = ExporterExtension(name="my_exporter", format="custom", exporter=lambda g: "output")
        registry.register_exporter(ext)
        assert registry.get_exporter("my_exporter") is ext

    def test_get_exporter_for_format(self):
        registry = PluginRegistry()
        ext = ExporterExtension(name="bib_exporter", format="bib", exporter=lambda g: "")
        registry.register_exporter(ext)
        result = registry.get_exporter_for_format("bib")
        assert result is ext

    def test_get_exporter_for_format_not_found(self):
        registry = PluginRegistry()
        assert registry.get_exporter_for_format("nonexistent") is None


class TestKindExtensions:
    def test_register_and_get_kind(self):
        registry = PluginRegistry()
        ext = KindExtension(name="custom_node", kind_type="node", value="theorem", description="Math theorem")
        registry.register_kind(ext)
        result = registry.get_kind("node", "theorem")
        assert result is ext

    def test_list_kinds_by_type(self):
        registry = PluginRegistry()
        registry.register_kind(KindExtension(name="k1", kind_type="node", value="v1"))
        registry.register_kind(KindExtension(name="k2", kind_type="edge", value="v2"))
        node_kinds = registry.list_kinds("node")
        assert len(node_kinds) == 1
        assert "node:v1" in node_kinds

    def test_list_all_kinds(self):
        registry = PluginRegistry()
        registry.register_kind(KindExtension(name="k1", kind_type="node", value="v1"))
        registry.register_kind(KindExtension(name="k2", kind_type="edge", value="v2"))
        all_kinds = registry.list_kinds()
        assert len(all_kinds) == 2


class TestSummary:
    def test_summary_counts(self):
        registry = PluginRegistry()
        registry.register_widget(WidgetExtension(name="w", node_kind="c", renderer=lambda n, s: "ok"))
        registry.register_agent(AgentExtension(name="a", description="t", analyzer=lambda g: None))
        summary = registry.summary()
        assert summary["widgets"] == 1
        assert summary["agents"] == 1
        assert summary["plugins"] == 0


class TestGlobalRegistry:
    def test_get_plugin_registry_singleton(self):
        reset_plugin_registry()
        r1 = get_plugin_registry()
        r2 = get_plugin_registry()
        assert r1 is r2

    def test_reset_plugin_registry(self):
        r1 = get_plugin_registry()
        reset_plugin_registry()
        r2 = get_plugin_registry()
        assert r1 is not r2
