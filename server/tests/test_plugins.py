"""Tests for the plugin manager endpoints."""

import pytest
from fastapi.testclient import TestClient
from jarword_server.app import _installed_plugins, app


@pytest.fixture
def client():
    _installed_plugins.clear()
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_plugins():
    """Ensure the in-memory plugin store is clean for every test."""
    _installed_plugins.clear()
    yield
    _installed_plugins.clear()


# ─── GET /plugins ─────────────────────────────────────────────────────────


class TestListPlugins:
    def test_empty_when_none_installed(self, client):
        resp = client.get("/plugins")
        assert resp.status_code == 200
        assert resp.json() == {"plugins": []}

    def test_lists_installed_plugins(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.get("/plugins")
        assert resp.status_code == 200
        plugins = resp.json()["plugins"]
        assert len(plugins) == 1
        assert plugins[0]["id"] == "cognitive-summary"
        assert plugins[0]["name"] == "Cognitive Summary"
        assert plugins[0]["enabled"] is False
        assert plugins[0]["status"] == "inactive"


# ─── GET /plugins/registry ────────────────────────────────────────────────


class TestRegistry:
    def test_lists_all_registry_plugins(self, client):
        resp = client.get("/plugins/registry")
        assert resp.status_code == 200
        plugins = resp.json()["plugins"]
        assert len(plugins) == 4
        ids = [p["id"] for p in plugins]
        assert "cognitive-summary" in ids
        assert "auto-tag" in ids
        assert "graph-viz-plus" in ids
        assert "export-bundle" in ids

    def test_registry_entries_have_installed_flag(self, client):
        resp = client.get("/plugins/registry")
        for p in resp.json()["plugins"]:
            assert "installed" in p
            assert p["installed"] is False

    def test_installed_flag_true_after_install(self, client):
        client.post("/plugins/auto-tag/install")
        resp = client.get("/plugins/registry")
        auto_tag = next(p for p in resp.json()["plugins"] if p["id"] == "auto-tag")
        assert auto_tag["installed"] is True


# ─── POST /plugins/{id}/install ───────────────────────────────────────────


class TestInstallPlugin:
    def test_install_success(self, client):
        resp = client.post("/plugins/cognitive-summary/install")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == "cognitive-summary"
        assert data["enabled"] is False
        assert data["status"] == "inactive"
        assert data["config"] == {"max_sentences": 5, "style": "concise"}
        assert len(data["config_schema"]) == 2

    def test_install_populates_default_config(self, client):
        resp = client.post("/plugins/auto-tag/install")
        config = resp.json()["config"]
        assert config["confidence_threshold"] == 0.7
        assert config["auto_apply"] is False

    def test_install_already_installed_returns_409(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.post("/plugins/cognitive-summary/install")
        assert resp.status_code == 409
        assert "already installed" in resp.json()["detail"]

    def test_install_unknown_plugin_returns_404(self, client):
        resp = client.post("/plugins/does-not-exist/install")
        assert resp.status_code == 404
        assert "not found in registry" in resp.json()["detail"]


# ─── DELETE /plugins/{id} ─────────────────────────────────────────────────


class TestUninstallPlugin:
    def test_uninstall_success(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.delete("/plugins/cognitive-summary")
        assert resp.status_code == 200
        assert resp.json() == {"uninstalled": True, "id": "cognitive-summary"}

    def test_uninstall_removes_from_list(self, client):
        client.post("/plugins/cognitive-summary/install")
        client.delete("/plugins/cognitive-summary")
        resp = client.get("/plugins")
        assert resp.json() == {"plugins": []}

    def test_uninstall_not_installed_returns_404(self, client):
        resp = client.delete("/plugins/cognitive-summary")
        assert resp.status_code == 404
        assert "not installed" in resp.json()["detail"]


# ─── PATCH /plugins/{id} ──────────────────────────────────────────────────


class TestPatchPlugin:
    def test_toggle_enable(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.patch("/plugins/cognitive-summary", json={"enabled": True})
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
        assert data["status"] == "active"

    def test_toggle_disable(self, client):
        client.post("/plugins/cognitive-summary/install")
        client.patch("/plugins/cognitive-summary", json={"enabled": True})
        resp = client.patch("/plugins/cognitive-summary", json={"enabled": False})
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False
        assert resp.json()["status"] == "inactive"

    def test_configure_plugin(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.patch(
            "/plugins/cognitive-summary",
            json={"config": {"max_sentences": 10, "style": "detailed"}},
        )
        assert resp.status_code == 200
        config = resp.json()["config"]
        assert config["max_sentences"] == 10
        assert config["style"] == "detailed"

    def test_configure_merges_with_existing(self, client):
        client.post("/plugins/cognitive-summary/install")
        # Update only one field.
        client.patch("/plugins/cognitive-summary", json={"config": {"max_sentences": 8}})
        resp = client.get("/plugins")
        config = resp.json()["plugins"][0]["config"]
        # The other field should be preserved.
        assert config["max_sentences"] == 8
        assert config["style"] == "concise"

    def test_toggle_and_configure_in_one_request(self, client):
        client.post("/plugins/cognitive-summary/install")
        resp = client.patch(
            "/plugins/cognitive-summary",
            json={"enabled": True, "config": {"style": "bullet"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
        assert data["config"]["style"] == "bullet"

    def test_patch_not_installed_returns_404(self, client):
        resp = client.patch("/plugins/cognitive-summary", json={"enabled": True})
        assert resp.status_code == 404
        assert "not installed" in resp.json()["detail"]

    def test_error_status_overrides_active(self, client):
        client.post("/plugins/cognitive-summary/install")
        # Simulate an error by directly setting the error field.
        from jarword_server.app import _installed_plugins

        _installed_plugins["cognitive-summary"]["error"] = "Failed to load"
        _installed_plugins["cognitive-summary"]["enabled"] = True
        resp = client.get("/plugins")
        plugin = resp.json()["plugins"][0]
        assert plugin["status"] == "error"
        assert plugin["error"] == "Failed to load"

    def test_re_enabling_clears_error(self, client):
        client.post("/plugins/cognitive-summary/install")
        from jarword_server.app import _installed_plugins

        _installed_plugins["cognitive-summary"]["error"] = "Boom"
        resp = client.patch("/plugins/cognitive-summary", json={"enabled": True})
        assert resp.json()["error"] is None
        assert resp.json()["status"] == "active"
