"""Google Drive OAuth + API client for Jarword.

Local-first: OAuth tokens are stored in a SQLite database at
``~/.jarword/tokens.db``. The ``googleapiclient`` package is imported lazily so
that the module can be imported (and tested) without the Google API client
library installed — tests mock the lazy import.

Three classes:

- :class:`TokenStore` — SQLite-backed OAuth token storage.
- :class:`GoogleDriveAuth` — OAuth code exchange, refresh, revoke, userinfo.
- :class:`GoogleDriveClient` — file/folder operations against the Drive API.

This module performs no CogGraph mutations (TD-11); it is purely a Drive
client. Graph ingestion is handled by callers.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# ─── Constants ──────────────────────────────────────────────────────────────

DRIVE_SCOPES: list[str] = ["https://www.googleapis.com/auth/drive.readonly"]

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"

#: Mapping of friendly export format names to Google Drive export MIME types.
EXPORT_MIME_TYPES: dict[str, str] = {
    "markdown": "text/markdown",
    "text": "text/plain",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "csv": "text/csv",
}


# ─── Dataclasses ────────────────────────────────────────────────────────────


@dataclass
class TokenRecord:
    """A stored OAuth token record."""

    user_id: str
    access_token: str
    refresh_token: str
    expires_at: float  # epoch seconds
    scope: str
    email: str

    @property
    def expired(self) -> bool:
        """True if the access token has expired (with a 60s safety margin)."""
        return time.time() >= (self.expires_at - 60)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "scope": self.scope,
            "email": self.email,
        }


@dataclass
class DriveFile:
    """A Google Drive file metadata snapshot."""

    id: str
    name: str
    mime_type: str
    modified_time: str = ""
    created_time: str = ""
    size: str = ""
    parents: list[str] = field(default_factory=list)
    trashed: bool = False
    starred: bool = False
    is_google_doc: bool = False

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> DriveFile:
        mime = item.get("mimeType", "")
        return cls(
            id=item.get("id", ""),
            name=item.get("name", ""),
            mime_type=mime,
            modified_time=item.get("modifiedTime", ""),
            created_time=item.get("createdTime", ""),
            size=item.get("size", ""),
            parents=list(item.get("parents", [])),
            trashed=bool(item.get("trashed", False)),
            starred=bool(item.get("starred", False)),
            is_google_doc=mime.startswith("application/vnd.google-apps."),
        )


# ─── HTTP helper ────────────────────────────────────────────────────────────


def _http_post(url: str, data: dict[str, str], timeout: float = 30.0) -> dict[str, Any]:
    """POST form-encoded data and return parsed JSON.

    Uses ``httpx`` if available, otherwise falls back to ``urllib.request``.
    """
    try:
        import httpx  # type: ignore[import-not-found]

        resp = httpx.post(url, data=data, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except ImportError:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(  # noqa: S310 — Google HTTPS endpoint
            url, data=encoded, method="POST"
        )
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))


def _http_get(url: str, headers: dict[str, str], timeout: float = 30.0) -> dict[str, Any]:
    """GET JSON with auth headers. Uses httpx if available, else urllib."""
    try:
        import httpx  # type: ignore[import-not-found]

        resp = httpx.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except ImportError:
        req = urllib.request.Request(url, method="GET")  # noqa: S310
        for k, v in headers.items():
            req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))


def _http_post_form(
    url: str, data: dict[str, str], headers: dict[str, str], timeout: float = 30.0
) -> tuple[int, dict[str, Any]]:
    """POST form data with custom headers; return (status_code, parsed_json).

    Used for token revocation where we want the status code even on error.
    """
    try:
        import httpx  # type: ignore[import-not-found]

        resp = httpx.post(url, data=data, headers=headers, timeout=timeout)
        try:
            body = resp.json()
        except Exception:
            body = {}
        return resp.status_code, body
    except ImportError:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(  # noqa: S310
            url, data=encoded, method="POST"
        )
        for k, v in headers.items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                try:
                    body = json.loads(resp.read().decode("utf-8"))
                except Exception:
                    body = {}
                return resp.status, body
        except urllib.error.HTTPError as e:  # type: ignore[attr-defined]
            try:
                body = json.loads(e.read().decode("utf-8"))
            except Exception:
                body = {}
            return e.code, body


# ─── TokenStore ─────────────────────────────────────────────────────────────


class TokenStore:
    """SQLite-backed OAuth token storage.

    Tokens are stored in a single ``google_tokens`` table keyed by ``user_id``
    (which is the Google account email). The database is created on first use.
    """

    def __init__(self, db_path: str = "~/.jarword/tokens.db") -> None:
        self.db_path = os.path.expanduser(db_path)
        self._init_db()

    def _init_db(self) -> None:
        """Create the tokens table if it doesn't exist."""
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS google_tokens (
                    user_id       TEXT PRIMARY KEY,
                    access_token  TEXT NOT NULL,
                    refresh_token TEXT,
                    expires_at    REAL NOT NULL,
                    scope         TEXT,
                    email         TEXT,
                    updated_at    REAL NOT NULL
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def save_tokens(self, user_id: str, tokens: dict[str, Any]) -> None:
        """Store tokens for a user.

        ``tokens`` should contain ``access_token``, ``refresh_token``,
        ``expires_in`` (seconds from now) or ``expires_at`` (epoch), ``scope``,
        and ``email``.
        """
        access_token = tokens.get("access_token", "")
        refresh_token = tokens.get("refresh_token", "")
        if "expires_at" in tokens:
            expires_at = float(tokens["expires_at"])
        else:
            expires_in = float(tokens.get("expires_in", 3600))
            expires_at = time.time() + expires_in
        scope = tokens.get("scope", "")
        email = tokens.get("email", user_id)
        now = time.time()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO google_tokens
                    (user_id, access_token, refresh_token, expires_at, scope, email, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    access_token  = excluded.access_token,
                    refresh_token = CASE
                        WHEN excluded.refresh_token IS NULL OR excluded.refresh_token = ''
                        THEN google_tokens.refresh_token
                        ELSE excluded.refresh_token
                    END,
                    expires_at    = excluded.expires_at,
                    scope         = excluded.scope,
                    email         = excluded.email,
                    updated_at    = excluded.updated_at
                """,
                (user_id, access_token, refresh_token, expires_at, scope, email, now),
            )
            conn.commit()

    def get_tokens(self, user_id: str) -> dict[str, Any] | None:
        """Retrieve tokens for a user, or None if not connected."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM google_tokens WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "access_token": row["access_token"],
            "refresh_token": row["refresh_token"],
            "expires_at": row["expires_at"],
            "scope": row["scope"],
            "email": row["email"],
        }

    def delete_tokens(self, user_id: str) -> bool:
        """Delete tokens for a user. Returns True if a row was removed."""
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM google_tokens WHERE user_id = ?", (user_id,)
            )
            conn.commit()
            return cur.rowcount > 0

    def list_accounts(self) -> list[dict[str, Any]]:
        """List all connected accounts (without access_token for safety)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id, email, scope, expires_at, updated_at FROM google_tokens"
            ).fetchall()
        return [
            {
                "user_id": r["user_id"],
                "email": r["email"],
                "scope": r["scope"],
                "expires_at": r["expires_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def is_connected(self, user_id: str) -> bool:
        """True if we have any tokens stored for this user."""
        return self.get_tokens(user_id) is not None


# ─── GoogleDriveAuth ────────────────────────────────────────────────────────


class GoogleDriveAuth:
    """OAuth flow for Google Drive (read-only scope)."""

    def __init__(self, client_id: str, client_secret: str, token_store: TokenStore) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_store = token_store

    def get_auth_url(self, redirect_uri: str, state: str = "") -> str:
        """Build the OAuth consent URL with ``drive.readonly`` scope."""
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(DRIVE_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
        }
        if state:
            params["state"] = state
        return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"

    def exchange_code(self, code: str, redirect_uri: str) -> dict[str, Any]:
        """Exchange an authorization code for tokens.

        Returns the raw token response dict from Google, augmented with
        ``expires_at`` (epoch seconds) for storage convenience.
        """
        data = {
            "code": code,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        result = _http_post(GOOGLE_TOKEN_URL, data)
        # Augment with expires_at for downstream storage.
        if "expires_in" in result and "expires_at" not in result:
            result["expires_at"] = time.time() + float(result["expires_in"])
        return result

    def refresh_token(self, user_id: str) -> dict[str, Any] | None:
        """Refresh an expired access token for a user.

        On success, the new tokens are persisted to the store and the updated
        token dict is returned. Returns ``None`` if the user has no stored
        refresh token or the refresh fails.
        """
        existing = self.token_store.get_tokens(user_id)
        if not existing or not existing.get("refresh_token"):
            logger.warning("No refresh token for user %s", user_id)
            return None

        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": existing["refresh_token"],
            "grant_type": "refresh_token",
        }
        try:
            result = _http_post(GOOGLE_TOKEN_URL, data)
        except Exception as e:  # noqa: BLE001
            logger.error("Token refresh failed for %s: %s", user_id, e)
            return None

        if "access_token" not in result:
            logger.error("Refresh response missing access_token for %s: %s", user_id, result)
            return None

        # Merge: keep the existing refresh_token (Google doesn't always return it again).
        updated = {
            "access_token": result["access_token"],
            "refresh_token": existing["refresh_token"],
            "expires_in": result.get("expires_in", 3600),
            "scope": result.get("scope", existing.get("scope", "")),
            "email": existing.get("email", user_id),
        }
        self.token_store.save_tokens(user_id, updated)
        return self.token_store.get_tokens(user_id)

    def revoke_token(self, user_id: str) -> bool:
        """Revoke the user's access token at Google and delete from store.

        Returns True if the local tokens were deleted (revocation best-effort).
        """
        tokens = self.token_store.get_tokens(user_id)
        if not tokens:
            return False

        token_to_revoke = tokens.get("refresh_token") or tokens.get("access_token")
        if token_to_revoke:
            try:
                status, _ = _http_post_form(
                    "https://oauth2.googleapis.com/revoke",
                    data={"token": token_to_revoke},
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                logger.info("Revoke status %s for user %s", status, user_id)
            except Exception as e:  # noqa: BLE001
                logger.warning("Revoke HTTP call failed for %s: %s", user_id, e)

        return self.token_store.delete_tokens(user_id)

    def get_user_info(self, access_token: str) -> dict[str, Any]:
        """Fetch the user's profile (email) from the userinfo endpoint."""
        headers = {"Authorization": f"Bearer {access_token}"}
        return _http_get(GOOGLE_USERINFO_URL, headers)

    def ensure_valid_token(self, user_id: str) -> dict[str, Any] | None:
        """Return valid tokens for ``user_id``, refreshing if expired.

        Returns ``None`` if the user is not connected or refresh fails.
        """
        tokens = self.token_store.get_tokens(user_id)
        if not tokens:
            return None
        record = TokenRecord(
            user_id=tokens["user_id"],
            access_token=tokens["access_token"],
            refresh_token=tokens.get("refresh_token", ""),
            expires_at=float(tokens["expires_at"]),
            scope=tokens.get("scope", ""),
            email=tokens.get("email", ""),
        )
        if record.expired:
            refreshed = self.refresh_token(user_id)
            return refreshed
        return tokens


# ─── GoogleDriveClient ──────────────────────────────────────────────────────


class GoogleDriveClient:
    """File operations against the Google Drive API.

    The ``googleapiclient`` package is imported lazily so this module can be
    imported without it. Use :meth:`is_gdrive_available` to check availability.
    """

    def __init__(self, auth: GoogleDriveAuth, token_store: TokenStore) -> None:
        self.auth = auth
        self.token_store = token_store
        self._client_id = auth.client_id
        self._client_secret = auth.client_secret

    @staticmethod
    def is_gdrive_available() -> bool:
        """True if ``googleapiclient`` is importable."""
        try:
            import googleapiclient  # type: ignore[import-not-found]  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_service(self, user_id: str):
        """Build an authenticated Drive v3 service for ``user_id``.

        Refreshes the access token automatically if expired. Raises
        ``RuntimeError`` if googleapiclient is not installed or the user is
        not connected.
        """
        if not self.is_gdrive_available():
            raise RuntimeError(
                "googleapiclient is not installed. "
                "Install with: pip install google-api-python-client"
            )

        tokens = self.auth.ensure_valid_token(user_id)
        if not tokens:
            raise RuntimeError(f"No valid Google Drive tokens for user {user_id!r}")

        from googleapiclient.discovery import build  # type: ignore[import-not-found]

        credentials = _build_credentials(tokens, self._client_id, self._client_secret)
        return build("drive", "v3", credentials=credentials, cache_discovery=False)

    # ─── file listing ────────────────────────────────────────────────────

    def list_files(
        self,
        user_id: str,
        query: str | None = None,
        page_size: int = 50,
        folder_id: str | None = None,
        file_type: str | None = None,
        order_by: str = "modifiedTime desc",
    ) -> list[dict[str, Any]]:
        """List files with optional filters.

        Filters are combined with the ``query`` parameter (if given) using AND.
        Returns a list of file metadata dicts.
        """
        service = self._get_service(user_id)
        q = self._build_query(query=query, folder_id=folder_id, file_type=file_type)
        kwargs: dict[str, Any] = {
            "pageSize": page_size,
            "orderBy": order_by,
            "fields": _LIST_FIELDS,
        }
        if q:
            kwargs["q"] = q
        result = service.files().list(**kwargs).execute()
        return list(result.get("files", []))

    def list_folders(self, user_id: str) -> list[dict[str, Any]]:
        """List all folders (mimeType = application/vnd.google-apps.folder)."""
        service = self._get_service(user_id)
        q = "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
        result = (
            service.files()
            .list(
                q=q,
                pageSize=200,
                orderBy="name",
                fields=_LIST_FIELDS,
            )
            .execute()
        )
        return list(result.get("files", []))

    def search_files(self, user_id: str, name_contains: str) -> list[dict[str, Any]]:
        """Search files by name substring (case-insensitive via Drive API)."""
        service = self._get_service(user_id)
        escaped = name_contains.replace("'", "\\'")
        q = f"name contains '{escaped}' and trashed = false"
        result = (
            service.files()
            .list(
                q=q,
                pageSize=50,
                orderBy="modifiedTime desc",
                fields=_LIST_FIELDS,
            )
            .execute()
        )
        return list(result.get("files", []))

    # ─── single file ─────────────────────────────────────────────────────

    def get_file_metadata(self, user_id: str, file_id: str) -> dict[str, Any]:
        """Fetch full metadata for a single file."""
        service = self._get_service(user_id)
        return (
            service.files()
            .get(
                fileId=file_id,
                fields=",".join(_FILE_FIELDS),
            )
            .execute()
        )

    def download_file(self, user_id: str, file_id: str) -> bytes:
        """Download a regular file's binary content (PDF, TXT, etc.)."""
        service = self._get_service(user_id)
        return service.files().get(fileId=file_id, alt="media").execute()

    def export_file(self, user_id: str, file_id: str, mime_type: str = "text/markdown") -> bytes:
        """Export a Google Doc/Sheet/Slide to the given MIME type."""
        service = self._get_service(user_id)
        return (
            service.files()
            .export(fileId=file_id, mimeType=mime_type)
            .execute()
        )

    # ─── query building ──────────────────────────────────────────────────

    @staticmethod
    def _build_query(
        query: str | None = None,
        folder_id: str | None = None,
        file_type: str | None = None,
    ) -> str:
        """Build a Drive API query string from optional filters.

        - ``folder_id``: restrict to children of this folder.
        - ``file_type``: ``"folder"``, a MIME type, or a Google Doc kind
          (``"document"``, ``"spreadsheet"``, ``"presentation"``).
        - ``query``: raw query fragment, ANDed with the others.
        Always excludes trashed files.
        """
        parts: list[str] = ["trashed = false"]
        if query:
            parts.append(f"({query})")
        if folder_id:
            parts.append(f"'{folder_id}' in parents")
        if file_type:
            mime = _FILE_TYPE_TO_MIME.get(file_type, file_type)
            parts.append(f"mimeType = '{mime}'")
        return " and ".join(parts)


# ─── Module-private helpers ─────────────────────────────────────────────────

_LIST_FIELDS = "nextPageToken, files(id, name, mimeType, modifiedTime, createdTime, size, parents, trashed, starred)"
_FILE_FIELDS = [
    "id",
    "name",
    "mimeType",
    "modifiedTime",
    "createdTime",
    "size",
    "parents",
    "trashed",
    "starred",
    "description",
    "webViewLink",
    "exportLinks",
]

_FILE_TYPE_TO_MIME: dict[str, str] = {
    "folder": "application/vnd.google-apps.folder",
    "document": "application/vnd.google-apps.document",
    "spreadsheet": "application/vnd.google-apps.spreadsheet",
    "presentation": "application/vnd.google-apps.presentation",
}


def _build_credentials(tokens: dict[str, Any], client_id: str = "", client_secret: str = ""):
    """Build a googleapiclient-compatible Credentials object from stored tokens."""
    from google.oauth2.credentials import Credentials  # type: ignore[import-not-found]

    return Credentials(
        token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
        token_uri=GOOGLE_TOKEN_URL,
        client_id=client_id or None,
        client_secret=client_secret or None,
        scopes=tokens.get("scope", "").split() if tokens.get("scope") else DRIVE_SCOPES,
    )
