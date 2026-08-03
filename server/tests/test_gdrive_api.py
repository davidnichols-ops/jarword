"""Tests for the Google Drive FastAPI router."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    """TestClient with Google credentials configured and an isolated token store."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")

    # Reset the module-level token store so each test gets a fresh mock store.
    import wordis_server.gdrive_api as gdrive_api

    mock_store = MagicMock(spec=gdrive_api.TokenStore)
    monkeypatch.setattr(gdrive_api, "_token_store", mock_store)

    # Build a minimal FastAPI app that includes only the Drive router.
    app = FastAPI()
    app.include_router(gdrive_api.router)
    return TestClient(app)


@pytest.fixture
def mock_store(client):
    """The mocked TokenStore instance."""
    import wordis_server.gdrive_api as gdrive_api

    return gdrive_api._token_store


@pytest.fixture
def mock_auth(monkeypatch):
    """Patch GoogleDriveAuth so no real HTTP calls happen."""
    auth = MagicMock()
    monkeypatch.setattr(
        "wordis_server.gdrive_api.GoogleDriveAuth",
        lambda *a, **k: auth,
    )
    return auth


@pytest.fixture
def mock_client(monkeypatch):
    """Patch GoogleDriveClient."""
    client = MagicMock()
    monkeypatch.setattr(
        "wordis_server.gdrive_api.GoogleDriveClient",
        lambda *a, **k: client,
    )
    return client


# ─── POST /auth/google/callback ──────────────────────────────────────────


class TestGoogleCallback:
    def test_callback_success(self, client, mock_auth, mock_store):
        mock_auth.exchange_code.return_value = {
            "access_token": "tok123",
            "refresh_token": "ref456",
            "expires_in": 3600,
            "scope": "drive.readonly",
        }
        mock_auth.get_user_info.return_value = {"email": "user@example.com"}

        resp = client.post("/auth/google/callback", json={
            "code": "valid-code",
            "redirect_uri": "http://localhost:5173/callback",
            "user_id": "user-1",
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["connected"] is True
        assert data["email"] == "user@example.com"
        mock_auth.exchange_code.assert_called_once_with("valid-code", "http://localhost:5173/callback")
        mock_store.save_tokens.assert_called_once()
        # Verify email was injected into tokens before saving.
        saved_tokens = mock_store.save_tokens.call_args[0][1]
        assert saved_tokens["email"] == "user@example.com"

    def test_callback_invalid_code(self, client, mock_auth, mock_store):
        mock_auth.exchange_code.side_effect = Exception("invalid_grant")

        resp = client.post("/auth/google/callback", json={
            "code": "bad-code",
            "redirect_uri": "http://localhost:5173/callback",
            "user_id": "user-1",
        })

        assert resp.status_code == 400
        assert "Code exchange failed" in resp.json()["detail"]
        mock_store.save_tokens.assert_not_called()

    def test_callback_no_access_token(self, client, mock_auth, mock_store):
        mock_auth.exchange_code.return_value = {"error": "invalid_grant"}

        resp = client.post("/auth/google/callback", json={
            "code": "code",
            "redirect_uri": "http://localhost:5173/callback",
            "user_id": "user-1",
        })

        assert resp.status_code == 400
        mock_store.save_tokens.assert_not_called()

    def test_callback_missing_fields(self, client):
        resp = client.post("/auth/google/callback", json={"code": "x"})
        assert resp.status_code == 422  # Pydantic validation error

    def test_callback_userinfo_failure_still_succeeds(self, client, mock_auth, mock_store):
        """If userinfo fetch fails, we still store tokens with user_id as email."""
        mock_auth.exchange_code.return_value = {
            "access_token": "tok",
            "refresh_token": "ref",
            "expires_in": 3600,
        }
        mock_auth.get_user_info.side_effect = Exception("network error")

        resp = client.post("/auth/google/callback", json={
            "code": "c",
            "redirect_uri": "uri",
            "user_id": "fallback-user",
        })

        assert resp.status_code == 200
        assert resp.json()["email"] == "fallback-user"


# ─── GET /auth/google/status/{user_id} ───────────────────────────────────


class TestGoogleStatus:
    def test_status_connected(self, client, mock_store):
        mock_store.get_tokens.return_value = {
            "user_id": "u1",
            "email": "connected@example.com",
            "access_token": "tok",
        }

        resp = client.get("/auth/google/status/u1")

        assert resp.status_code == 200
        data = resp.json()
        assert data["connected"] is True
        assert data["email"] == "connected@example.com"

    def test_status_not_connected(self, client, mock_store):
        mock_store.get_tokens.return_value = None

        resp = client.get("/auth/google/status/unknown-user")

        assert resp.status_code == 200
        data = resp.json()
        assert data["connected"] is False
        assert data["email"] is None


# ─── POST /auth/google/disconnect/{user_id} ──────────────────────────────


class TestGoogleDisconnect:
    def test_disconnect_success(self, client, mock_auth, mock_store):
        mock_auth.revoke_token.return_value = True

        resp = client.post("/auth/google/disconnect/u1")

        assert resp.status_code == 200
        assert resp.json()["disconnected"] is True
        mock_auth.revoke_token.assert_called_once_with("u1")

    def test_disconnect_not_connected(self, client, mock_auth, mock_store):
        mock_auth.revoke_token.return_value = False

        resp = client.post("/auth/google/disconnect/unknown")

        assert resp.status_code == 404
        assert "No connected account" in resp.json()["detail"]


# ─── GET /auth/google/url ────────────────────────────────────────────────


class TestGoogleAuthUrl:
    def test_auth_url_with_state(self, client, mock_auth):
        mock_auth.get_auth_url.return_value = "https://accounts.google.com/o/oauth2/v2/auth?client_id=x"

        resp = client.get("/auth/google/url", params={
            "redirect_uri": "http://localhost:5173/cb",
            "state": "abc123",
        })

        assert resp.status_code == 200
        assert resp.json()["auth_url"].startswith("https://accounts.google.com")
        mock_auth.get_auth_url.assert_called_once_with("http://localhost:5173/cb", "abc123")

    def test_auth_url_without_state(self, client, mock_auth):
        mock_auth.get_auth_url.return_value = "https://accounts.google.com/auth"

        resp = client.get("/auth/google/url", params={"redirect_uri": "http://localhost:5173/cb"})

        assert resp.status_code == 200
        mock_auth.get_auth_url.assert_called_once_with("http://localhost:5173/cb", "")

    def test_auth_url_missing_redirect_uri(self, client):
        resp = client.get("/auth/google/url")
        assert resp.status_code == 422


# ─── GET /drive/files/{user_id} ──────────────────────────────────────────


class TestListFiles:
    def test_list_files(self, client, mock_client):
        mock_client.list_files.return_value = [
            {"id": "f1", "name": "doc.md", "mimeType": "text/markdown"},
            {"id": "f2", "name": "notes.txt", "mimeType": "text/plain"},
        ]

        resp = client.get("/drive/files/u1")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["files"]) == 2
        assert data["files"][0]["id"] == "f1"
        mock_client.list_files.assert_called_once()
        call_kwargs = mock_client.list_files.call_args
        assert call_kwargs[0][0] == "u1"  # user_id positional

    def test_list_files_with_filters(self, client, mock_client):
        mock_client.list_files.return_value = []

        resp = client.get("/drive/files/u1", params={
            "query": "name contains 'test'",
            "folder_id": "folder-1",
            "file_type": "document",
            "page_size": 10,
        })

        assert resp.status_code == 200
        _, kwargs = mock_client.list_files.call_args
        assert kwargs["query"] == "name contains 'test'"
        assert kwargs["folder_id"] == "folder-1"
        assert kwargs["file_type"] == "document"
        assert kwargs["page_size"] == 10

    def test_list_files_empty(self, client, mock_client):
        mock_client.list_files.return_value = []

        resp = client.get("/drive/files/u1")

        assert resp.status_code == 200
        assert resp.json()["files"] == []

    def test_list_files_not_connected(self, client, mock_client):
        mock_client.list_files.side_effect = RuntimeError("No valid Google Drive tokens")

        resp = client.get("/drive/files/u1")

        assert resp.status_code == 401
        assert "No valid Google Drive tokens" in resp.json()["detail"]


# ─── GET /drive/download/{user_id}/{file_id} ─────────────────────────────


class TestDownloadFile:
    def test_download_regular_file(self, client, mock_client):
        mock_client.get_file_metadata.return_value = {
            "id": "f1",
            "name": "report.pdf",
            "mimeType": "application/pdf",
        }
        mock_client.download_file.return_value = b"%PDF-1.4 fake content"

        resp = client.get("/drive/download/u1/f1")

        assert resp.status_code == 200
        assert resp.content == b"%PDF-1.4 fake content"
        assert resp.headers["content-type"].startswith("application/pdf")
        assert "report.pdf" in resp.headers["content-disposition"]
        mock_client.download_file.assert_called_once_with("u1", "f1")

    def test_download_google_doc_export_markdown(self, client, mock_client):
        mock_client.get_file_metadata.return_value = {
            "id": "f2",
            "name": "My Doc",
            "mimeType": "application/vnd.google-apps.document",
        }
        mock_client.export_file.return_value = b"# My Doc\n\nContent here"

        resp = client.get("/drive/download/u1/f2")

        assert resp.status_code == 200
        assert resp.content == b"# My Doc\n\nContent here"
        assert resp.headers["content-type"].startswith("text/markdown")
        mock_client.export_file.assert_called_once()
        _, kwargs = mock_client.export_file.call_args
        assert kwargs["mime_type"] == "text/markdown"

    def test_download_google_doc_export_pdf(self, client, mock_client):
        mock_client.get_file_metadata.return_value = {
            "id": "f3",
            "name": "Slides",
            "mimeType": "application/vnd.google-apps.presentation",
        }
        mock_client.export_file.return_value = b"%PDF-1.4"

        resp = client.get("/drive/download/u1/f3", params={"format": "pdf"})

        assert resp.status_code == 200
        assert resp.content == b"%PDF-1.4"
        _, kwargs = mock_client.export_file.call_args
        assert kwargs["mime_type"] == "application/pdf"

    def test_download_not_connected(self, client, mock_client):
        mock_client.get_file_metadata.side_effect = RuntimeError("No valid tokens")

        resp = client.get("/drive/download/u1/f1")

        assert resp.status_code == 401


# ─── POST /drive/import/{user_id}/{file_id} ──────────────────────────────


class TestImportFile:
    def test_import_success(self, client, mock_client, monkeypatch, tmp_path):
        mock_client.get_file_metadata.return_value = {
            "id": "f1",
            "name": "doc.md",
            "mimeType": "text/markdown",
        }
        mock_client.download_file.return_value = b"# Title\n\nBody text"

        # Mock the project lookup and ingest pipeline.
        fake_project = MagicMock()
        monkeypatch.setattr(
            "wordis_server.gdrive_api._project_resolver",
            lambda pid: fake_project,
        )
        fake_doc = MagicMock()
        fake_doc.id = "doc_123"
        fake_graph = MagicMock()
        fake_graph.id = "graph_456"
        monkeypatch.setattr(
            "wordis_server.gdrive_api.ingest_file",
            lambda path, project: (fake_doc, fake_graph),
        )

        resp = client.post("/drive/import/u1/f1", params={"project_id": "proj_1"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["imported"] is True
        assert data["document_id"] == "doc_123"
        assert data["graph_id"] == "graph_456"

    def test_import_google_doc(self, client, mock_client, monkeypatch):
        mock_client.get_file_metadata.return_value = {
            "id": "f2",
            "name": "GDoc",
            "mimeType": "application/vnd.google-apps.document",
        }
        mock_client.export_file.return_value = b"# Exported\n\ncontent"

        fake_project = MagicMock()
        monkeypatch.setattr(
            "wordis_server.gdrive_api._project_resolver",
            lambda pid: fake_project,
        )
        fake_doc = MagicMock()
        fake_doc.id = "doc_g"
        fake_graph = MagicMock()
        fake_graph.id = "graph_g"
        monkeypatch.setattr(
            "wordis_server.gdrive_api.ingest_file",
            lambda path, project: (fake_doc, fake_graph),
        )

        resp = client.post("/drive/import/u1/f2", params={"project_id": "proj_1"})

        assert resp.status_code == 200
        assert resp.json()["document_id"] == "doc_g"
        mock_client.export_file.assert_called_once()

    def test_import_project_not_found(self, client, mock_client, monkeypatch):
        mock_client.get_file_metadata.return_value = {
            "id": "f1",
            "name": "doc.md",
            "mimeType": "text/markdown",
        }
        mock_client.download_file.return_value = b"content"

        def _raise(pid):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Project not found")

        monkeypatch.setattr("wordis_server.gdrive_api._project_resolver", _raise)

        resp = client.post("/drive/import/u1/f1", params={"project_id": "missing"})

        assert resp.status_code == 404

    def test_import_file_not_found_on_drive(self, client, mock_client, monkeypatch):
        fake_project = MagicMock()
        monkeypatch.setattr(
            "wordis_server.gdrive_api._project_resolver",
            lambda pid: fake_project,
        )
        mock_client.get_file_metadata.side_effect = Exception("File not found on Drive")

        resp = client.post("/drive/import/u1/f1", params={"project_id": "proj_1"})

        assert resp.status_code == 500

    def test_import_ingest_failure(self, client, mock_client, monkeypatch):
        mock_client.get_file_metadata.return_value = {
            "id": "f1",
            "name": "doc.md",
            "mimeType": "text/markdown",
        }
        mock_client.download_file.return_value = b"content"

        fake_project = MagicMock()
        monkeypatch.setattr(
            "wordis_server.gdrive_api._project_resolver",
            lambda pid: fake_project,
        )
        monkeypatch.setattr(
            "wordis_server.gdrive_api.ingest_file",
            lambda path, project: (_ for _ in ()).throw(RuntimeError("parse error")),
        )

        resp = client.post("/drive/import/u1/f1", params={"project_id": "proj_1"})

        assert resp.status_code == 500
        assert "Ingest failed" in resp.json()["detail"]


# ─── Error handling: missing config ──────────────────────────────────────


class TestMissingConfig:
    def test_callback_without_config(self, client, monkeypatch):
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

        resp = client.post("/auth/google/callback", json={
            "code": "c",
            "redirect_uri": "r",
            "user_id": "u",
        })

        assert resp.status_code == 500
        assert "not configured" in resp.json()["detail"]

    def test_auth_url_without_config(self, client, monkeypatch):
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

        resp = client.get("/auth/google/url", params={"redirect_uri": "r"})

        assert resp.status_code == 500

    def test_disconnect_without_config(self, client, monkeypatch):
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)

        resp = client.post("/auth/google/disconnect/u1")

        assert resp.status_code == 500
