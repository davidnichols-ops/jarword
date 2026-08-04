"""Tests for Google Drive OAuth + API client."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest
from jarword_core.gdrive import (
    DRIVE_SCOPES,
    EXPORT_MIME_TYPES,
    GOOGLE_AUTH_URL,
    GOOGLE_TOKEN_URL,
    GOOGLE_USERINFO_URL,
    GoogleDriveAuth,
    GoogleDriveClient,
    TokenStore,
)

# ─── Fixtures ───────────────────────────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path) -> str:
    return str(tmp_path / "tokens.db")


@pytest.fixture
def store(tmp_db) -> TokenStore:
    return TokenStore(db_path=tmp_db)


@pytest.fixture
def auth(store) -> GoogleDriveAuth:
    return GoogleDriveAuth(client_id="cid", client_secret="csec", token_store=store)


@pytest.fixture
def client(auth, store) -> GoogleDriveClient:
    return GoogleDriveClient(auth=auth, token_store=store)


def _sample_tokens(expires_in: int = 3600, email: str = "alice@example.com") -> dict:
    return {
        "access_token": "access-123",
        "refresh_token": "refresh-456",
        "expires_in": expires_in,
        "scope": " ".join(DRIVE_SCOPES),
        "email": email,
    }


# ─── Constants ──────────────────────────────────────────────────────────────


class TestConstants:
    def test_drive_scopes_readonly(self):
        assert DRIVE_SCOPES == ["https://www.googleapis.com/auth/drive.readonly"]

    def test_export_mime_types(self):
        assert EXPORT_MIME_TYPES["markdown"] == "text/markdown"
        assert EXPORT_MIME_TYPES["text"] == "text/plain"
        assert EXPORT_MIME_TYPES["pdf"] == "application/pdf"
        assert "docx" in EXPORT_MIME_TYPES

    def test_google_urls(self):
        assert GOOGLE_TOKEN_URL == "https://oauth2.googleapis.com/token"
        assert GOOGLE_USERINFO_URL == "https://www.googleapis.com/oauth2/v2/userinfo"
        assert GOOGLE_AUTH_URL == "https://accounts.google.com/o/oauth2/v2/auth"


# ─── TokenStore ─────────────────────────────────────────────────────────────


class TestTokenStoreInit:
    def test_init_creates_db_file(self, tmp_db):
        assert not os.path.exists(tmp_db)
        TokenStore(db_path=tmp_db)
        assert os.path.exists(tmp_db)

    def test_init_creates_parent_dir(self, tmp_path):
        db = str(tmp_path / "nested" / "deep" / "tokens.db")
        TokenStore(db_path=db)
        assert os.path.exists(db)

    def test_init_idempotent(self, tmp_db):
        s1 = TokenStore(db_path=tmp_db)
        s1.save_tokens("u@x.com", _sample_tokens())
        s2 = TokenStore(db_path=tmp_db)
        assert s2.is_connected("u@x.com")


class TestTokenStoreSaveGet:
    def test_save_and_get_tokens(self, store):
        store.save_tokens("alice@example.com", _sample_tokens())
        got = store.get_tokens("alice@example.com")
        assert got is not None
        assert got["access_token"] == "access-123"
        assert got["refresh_token"] == "refresh-456"
        assert got["email"] == "alice@example.com"
        assert got["scope"] == " ".join(DRIVE_SCOPES)

    def test_get_missing_returns_none(self, store):
        assert store.get_tokens("nobody@example.com") is None

    def test_save_overwrites_existing(self, store):
        store.save_tokens("u@x.com", _sample_tokens())
        store.save_tokens("u@x.com", {**_sample_tokens(), "access_token": "new-token"})
        got = store.get_tokens("u@x.com")
        assert got["access_token"] == "new-token"

    def test_save_preserves_refresh_when_absent(self, store):
        store.save_tokens("u@x.com", _sample_tokens())
        # Refresh response typically omits refresh_token; ensure we keep it.
        store.save_tokens(
            "u@x.com",
            {
                "access_token": "access-2",
                "expires_in": 3600,
                "scope": " ".join(DRIVE_SCOPES),
                "email": "u@x.com",
            },
        )
        got = store.get_tokens("u@x.com")
        assert got["refresh_token"] == "refresh-456"

    def test_save_with_expires_at(self, store):
        store.save_tokens(
            "u@x.com",
            {**_sample_tokens(), "expires_at": 9999999999.0},
        )
        got = store.get_tokens("u@x.com")
        assert got["expires_at"] == 9999999999.0


class TestTokenStoreDelete:
    def test_delete_existing(self, store):
        store.save_tokens("u@x.com", _sample_tokens())
        assert store.delete_tokens("u@x.com") is True
        assert store.get_tokens("u@x.com") is None

    def test_delete_missing_returns_false(self, store):
        assert store.delete_tokens("nobody@x.com") is False


class TestTokenStoreList:
    def test_list_accounts_empty(self, store):
        assert store.list_accounts() == []

    def test_list_accounts_multiple(self, store):
        store.save_tokens("a@x.com", _sample_tokens(email="a@x.com"))
        store.save_tokens("b@x.com", _sample_tokens(email="b@x.com"))
        accounts = store.list_accounts()
        emails = {a["email"] for a in accounts}
        assert emails == {"a@x.com", "b@x.com"}

    def test_list_accounts_excludes_access_token(self, store):
        store.save_tokens("a@x.com", _sample_tokens())
        for a in store.list_accounts():
            assert "access_token" not in a


class TestTokenStoreIsConnected:
    def test_is_connected_true(self, store):
        store.save_tokens("u@x.com", _sample_tokens())
        assert store.is_connected("u@x.com") is True

    def test_is_connected_false(self, store):
        assert store.is_connected("nobody@x.com") is False


# ─── GoogleDriveAuth ────────────────────────────────────────────────────────


class TestGetAuthUrl:
    def test_auth_url_contains_client_id(self, auth):
        url = auth.get_auth_url("http://localhost:8080/cb")
        assert "client_id=cid" in url
        assert GOOGLE_AUTH_URL in url

    def test_auth_url_contains_scope(self, auth):
        url = auth.get_auth_url("http://localhost:8080/cb")
        assert "drive.readonly" in url
        assert "response_type=code" in url

    def test_auth_url_contains_redirect_uri(self, auth):
        url = auth.get_auth_url("http://localhost:8080/cb")
        assert "redirect_uri=http" in url

    def test_auth_url_with_state(self, auth):
        url = auth.get_auth_url("http://localhost:8080/cb", state="xyz123")
        assert "state=xyz123" in url

    def test_auth_url_without_state(self, auth):
        url = auth.get_auth_url("http://localhost:8080/cb")
        assert "state=" not in url


class TestExchangeCode:
    def test_exchange_code_success(self, auth):
        with patch("jarword_core.gdrive._http_post") as mock_post:
            mock_post.return_value = {
                "access_token": "AT",
                "refresh_token": "RT",
                "expires_in": 3600,
                "scope": " ".join(DRIVE_SCOPES),
            }
            result = auth.exchange_code("the-code", "http://localhost:8080/cb")
        assert result["access_token"] == "AT"
        assert result["refresh_token"] == "RT"
        # Should augment with expires_at.
        assert "expires_at" in result
        # Called with correct URL and grant_type.
        args, _ = mock_post.call_args
        assert args[0] == GOOGLE_TOKEN_URL
        assert mock_post.call_args.args[1]["grant_type"] == "authorization_code"
        assert mock_post.call_args.args[1]["code"] == "the-code"

    def test_exchange_code_network_error(self, auth):
        with patch("jarword_core.gdrive._http_post", side_effect=Exception("network")):
            with pytest.raises(Exception, match="network"):
                auth.exchange_code("bad", "http://localhost:8080/cb")


class TestRefreshToken:
    def test_refresh_success_persists(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens(expires_in=-10))  # already expired
        with patch("jarword_core.gdrive._http_post") as mock_post:
            mock_post.return_value = {
                "access_token": "new-AT",
                "expires_in": 3600,
                "scope": " ".join(DRIVE_SCOPES),
            }
            result = auth.refresh_token("u@x.com")
        assert result is not None
        assert result["access_token"] == "new-AT"
        # refresh_token preserved.
        assert result["refresh_token"] == "refresh-456"
        # Store updated.
        stored = store.get_tokens("u@x.com")
        assert stored["access_token"] == "new-AT"

    def test_refresh_no_stored_tokens(self, auth):
        assert auth.refresh_token("nobody@x.com") is None

    def test_refresh_no_refresh_token(self, auth, store):
        store.save_tokens(
            "u@x.com",
            {**_sample_tokens(), "refresh_token": ""},
        )
        assert auth.refresh_token("u@x.com") is None

    def test_refresh_http_failure(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens())
        with patch("jarword_core.gdrive._http_post", side_effect=Exception("boom")):
            assert auth.refresh_token("u@x.com") is None

    def test_refresh_missing_access_in_response(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens())
        with patch("jarword_core.gdrive._http_post", return_value={"error": "invalid"}):
            assert auth.refresh_token("u@x.com") is None


class TestRevokeToken:
    def test_revoke_deletes_from_store(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens())
        with patch("jarword_core.gdrive._http_post_form", return_value=(200, {})):
            assert auth.revoke_token("u@x.com") is True
        assert store.get_tokens("u@x.com") is None

    def test_revoke_missing_user(self, auth):
        assert auth.revoke_token("nobody@x.com") is False

    def test_revoke_best_effort_on_http_error(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens())
        with patch("jarword_core.gdrive._http_post_form", side_effect=Exception("net")):
            # Still deletes locally even if revoke HTTP fails.
            assert auth.revoke_token("u@x.com") is True
        assert store.get_tokens("u@x.com") is None


class TestGetUserInfo:
    def test_get_user_info_success(self, auth):
        with patch("jarword_core.gdrive._http_get") as mock_get:
            mock_get.return_value = {"email": "alice@example.com", "id": "123"}
            info = auth.get_user_info("AT")
        assert info["email"] == "alice@example.com"
        args, _kwargs = mock_get.call_args
        assert args[0] == GOOGLE_USERINFO_URL
        assert args[1]["Authorization"] == "Bearer AT"

    def test_get_user_info_network_error(self, auth):
        with patch("jarword_core.gdrive._http_get", side_effect=Exception("fail")):
            with pytest.raises(Exception, match="fail"):
                auth.get_user_info("AT")


class TestEnsureValidToken:
    def test_ensure_valid_when_fresh(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens(expires_in=3600))
        result = auth.ensure_valid_token("u@x.com")
        assert result is not None
        assert result["access_token"] == "access-123"

    def test_ensure_valid_refreshes_when_expired(self, auth, store):
        store.save_tokens("u@x.com", _sample_tokens(expires_in=-100))
        with patch("jarword_core.gdrive._http_post") as mock_post:
            mock_post.return_value = {
                "access_token": "fresh-AT",
                "expires_in": 3600,
                "scope": " ".join(DRIVE_SCOPES),
            }
            result = auth.ensure_valid_token("u@x.com")
        assert result["access_token"] == "fresh-AT"

    def test_ensure_valid_not_connected(self, auth):
        assert auth.ensure_valid_token("nobody@x.com") is None


# ─── GoogleDriveClient ──────────────────────────────────────────────────────


class TestIsGdriveAvailable:
    def test_available_when_importable(self):
        with patch.dict("sys.modules", {"googleapiclient": MagicMock()}):
            assert GoogleDriveClient.is_gdrive_available() is True

    def test_unavailable_when_not_importable(self):
        import builtins

        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "googleapiclient":
                raise ImportError("no googleapiclient")
            return real_import(name, *args, **kwargs)

        with patch.object(builtins, "__import__", side_effect=fake_import):
            assert GoogleDriveClient.is_gdrive_available() is False


class TestGetService:
    def test_get_service_raises_when_unavailable(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        with patch.object(GoogleDriveClient, "is_gdrive_available", return_value=False):
            with pytest.raises(RuntimeError, match="googleapiclient is not installed"):
                client._get_service("u@x.com")

    def test_get_service_raises_when_not_connected(self, client):
        with patch.object(GoogleDriveClient, "is_gdrive_available", return_value=True):
            with pytest.raises(RuntimeError, match="No valid Google Drive tokens"):
                client._get_service("nobody@x.com")

    def test_get_service_builds_with_credentials(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        mock_build = MagicMock()
        with (
            patch.object(GoogleDriveClient, "is_gdrive_available", return_value=True),
            patch("jarword_core.gdrive._build_credentials", return_value=MagicMock()),
            patch.dict("sys.modules", {"googleapiclient.discovery": MagicMock(build=mock_build)}),
        ):
            client._get_service("u@x.com")
        mock_build.assert_called_once()


# ─── Query building ─────────────────────────────────────────────────────────


class TestQueryBuilding:
    def test_default_excludes_trashed(self):
        q = GoogleDriveClient._build_query()
        assert "trashed = false" in q

    def test_folder_filter(self):
        q = GoogleDriveClient._build_query(folder_id="FOLDER1")
        assert "'FOLDER1' in parents" in q

    def test_file_type_folder(self):
        q = GoogleDriveClient._build_query(file_type="folder")
        assert "application/vnd.google-apps.folder" in q

    def test_file_type_document(self):
        q = GoogleDriveClient._build_query(file_type="document")
        assert "application/vnd.google-apps.document" in q

    def test_file_type_mime_passthrough(self):
        q = GoogleDriveClient._build_query(file_type="application/pdf")
        assert "mimeType = 'application/pdf'" in q

    def test_combined_filters(self):
        q = GoogleDriveClient._build_query(
            query="starred = true", folder_id="F1", file_type="document"
        )
        assert "trashed = false" in q
        assert "(starred = true)" in q
        assert "'F1' in parents" in q
        assert "application/vnd.google-apps.document" in q
        # Joined with ' and '.
        assert " and " in q

    def test_query_none_omitted(self):
        q = GoogleDriveClient._build_query(query=None)
        assert "(" not in q


# ─── File operations (mocked service) ───────────────────────────────────────


def _mock_service():
    """Return a MagicMock that behaves like a Drive v3 service."""
    service = MagicMock()
    files = MagicMock()
    service.files.return_value = files
    return service, files


class TestListFiles:
    def test_list_files_basic(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {
            "files": [{"id": "1", "name": "a.pdf", "mimeType": "application/pdf"}]
        }
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            result = client.list_files("u@x.com")
        assert len(result) == 1
        assert result[0]["name"] == "a.pdf"
        kwargs = files.list.call_args.kwargs
        assert kwargs["pageSize"] == 50

    def test_list_files_with_folder_and_type(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {"files": []}
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            client.list_files("u@x.com", folder_id="F1", file_type="document")
        kwargs = files.list.call_args.kwargs
        assert "'F1' in parents" in kwargs["q"]
        assert "application/vnd.google-apps.document" in kwargs["q"]

    def test_list_files_with_custom_query(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {"files": []}
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            client.list_files("u@x.com", query="starred = true")
        kwargs = files.list.call_args.kwargs
        assert "(starred = true)" in kwargs["q"]

    def test_list_files_empty(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {}
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            assert client.list_files("u@x.com") == []


class TestListFolders:
    def test_list_folders_query(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {
            "files": [{"id": "f1", "name": "My Folder", "mimeType": "application/vnd.google-apps.folder"}]
        }
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            folders = client.list_folders("u@x.com")
        assert len(folders) == 1
        kwargs = files.list.call_args.kwargs
        assert "application/vnd.google-apps.folder" in kwargs["q"]


class TestSearchFiles:
    def test_search_files_escapes_quote(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {"files": []}
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            client.search_files("u@x.com", "it's")
        kwargs = files.list.call_args.kwargs
        assert "name contains 'it\\'s'" in kwargs["q"]

    def test_search_files_returns_results(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {
            "files": [{"id": "1", "name": "report.pdf"}]
        }
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            result = client.search_files("u@x.com", "report")
        assert result[0]["name"] == "report.pdf"


class TestGetFileMetadata:
    def test_get_file_metadata(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.get.return_value.execute.return_value = {"id": "FID", "name": "doc.pdf"}
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            meta = client.get_file_metadata("u@x.com", "FID")
        assert meta["id"] == "FID"
        assert files.get.call_args.kwargs["fileId"] == "FID"


class TestDownloadFile:
    def test_download_file_bytes(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.get.return_value.execute.return_value = b"PDFBYTES"
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            data = client.download_file("u@x.com", "FID")
        assert data == b"PDFBYTES"
        assert files.get.call_args.kwargs["alt"] == "media"


class TestExportFile:
    def test_export_default_markdown(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.export.return_value.execute.return_value = b"# Title"
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            data = client.export_file("u@x.com", "FID")
        assert data == b"# Title"
        assert files.export.call_args.kwargs["mimeType"] == "text/markdown"

    def test_export_custom_mime(self, client, store):
        store.save_tokens("u@x.com", _sample_tokens())
        service, files = _mock_service()
        files.export.return_value.execute.return_value = b"plain"
        with (
            patch.object(client, "_get_service", return_value=service),
            patch.object(client.auth, "ensure_valid_token", return_value=store.get_tokens("u@x.com")),
        ):
            client.export_file("u@x.com", "FID", mime_type="text/plain")
        assert files.export.call_args.kwargs["mimeType"] == "text/plain"


# ─── Token expiry edge cases ────────────────────────────────────────────────


class TestTokenExpiry:
    def test_expired_token_triggers_refresh_before_list(self, client, store):
        # Store an already-expired token; the real refresh path runs inside
        # _get_service via ensure_valid_token. We mock only the HTTP refresh
        # and the googleapiclient build, so we can observe the refresh call.
        store.save_tokens("u@x.com", _sample_tokens(expires_in=-100))
        service, files = _mock_service()
        files.list.return_value.execute.return_value = {"files": []}
        mock_build = MagicMock(return_value=service)
        with (
            patch.object(GoogleDriveClient, "is_gdrive_available", return_value=True),
            patch("jarword_core.gdrive._build_credentials", return_value=MagicMock()),
            patch("jarword_core.gdrive._http_post") as mock_post,
            patch.dict("sys.modules", {"googleapiclient.discovery": MagicMock(build=mock_build)}),
        ):
            mock_post.return_value = {
                "access_token": "refreshed-AT",
                "expires_in": 3600,
                "scope": " ".join(DRIVE_SCOPES),
            }
            client.list_files("u@x.com")
        # The refresh HTTP call was made (token was expired).
        mock_post.assert_called_once()
        assert mock_post.call_args.args[1]["grant_type"] == "refresh_token"
