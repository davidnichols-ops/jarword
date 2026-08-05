"""Google Drive integration FastAPI router for Jarword.

Exposes OAuth flow + Drive file operations over HTTP. Tokens are stored
locally in SQLite via :class:`jarword_core.gdrive.TokenStore`.

Configuration via environment variables:
- ``GOOGLE_CLIENT_ID``
- ``GOOGLE_CLIENT_SECRET``

If either is unset, endpoints that require them return HTTP 500.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse, Response
from jarword_core.gdrive import (
    EXPORT_MIME_TYPES,
    GoogleDriveAuth,
    GoogleDriveClient,
    TokenStore,
)
from jarword_ingest.pipeline import ingest_file
from pydantic import BaseModel

router = APIRouter()

# ─── Configuration ────────────────────────────────────────────────────────

ALLOWED_ORIGINS = [
    "https://jarword.com",
    "https://www.jarword.com",
    "https://jarword.pages.dev",
    "http://localhost:5173",
    "http://localhost:5174",
]


def _get_redirect_uri() -> str:
    """Public OAuth callback URL for this backend.

    Defaults to the Fly.io backend URL so the deployed jarword.com frontend
    works out of the box. Override with ``GOOGLE_REDIRECT_URI`` for local
    tunnels or custom deployments.
    """
    return os.environ.get(
        "GOOGLE_REDIRECT_URI",
        "https://jarword.fly.dev/auth/google/callback",
    )


def _get_credentials() -> tuple[str, str]:
    """Read Google OAuth credentials from the environment.

    Raises HTTPException 500 if not configured.
    """
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=500,
            detail="Google Drive not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.",
        )
    return client_id, client_secret


# Module-level shared token store (lazy-init on first use).
_token_store: TokenStore | None = None

# Project resolver callback — set by app.py to avoid a circular import.
# Signature: (project_id: str) -> Project
_project_resolver: Any = None


def set_project_resolver(resolver: Any) -> None:
    """Register the project lookup function (called from app.py)."""
    global _project_resolver
    _project_resolver = resolver


def _get_token_store() -> TokenStore:
    global _token_store
    if _token_store is None:
        _token_store = TokenStore()
    return _token_store


def _get_auth() -> GoogleDriveAuth:
    client_id, client_secret = _get_credentials()
    return GoogleDriveAuth(client_id, client_secret, _get_token_store())


def _get_client() -> GoogleDriveClient:
    return GoogleDriveClient(_get_auth(), _get_token_store())


# ─── Request models ───────────────────────────────────────────────────────


class GoogleCallbackRequest(BaseModel):
    code: str
    redirect_uri: str
    user_id: str


# ─── Auth endpoints ───────────────────────────────────────────────────────


@router.get("/auth/google/config")
async def google_config():
    """Return the public Google OAuth configuration for the frontend.

    This lets the UI know whether Google Drive is configured and, when it is,
    provides the client ID (and optional Picker API key) needed to initialize
    the Google Identity Services / Picker libraries client-side. The client
    secret is never exposed.

    Response::

        {
          "client_id": "xxx.apps.googleusercontent.com",
          "configured": true,
          "picker_api_key": "AIza..." | null
        }
    """
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    picker_api_key = os.environ.get("GOOGLE_PICKER_API_KEY", "")
    configured = bool(client_id and client_secret)
    return {
        "client_id": client_id,
        "configured": configured,
        "picker_api_key": picker_api_key or None,
        "redirect_uri": _get_redirect_uri() if configured else None,
    }


@router.post("/auth/google/callback")
async def google_callback(req: GoogleCallbackRequest):
    """Exchange an OAuth authorization code for tokens and store them."""
    auth = _get_auth()
    try:
        tokens = auth.exchange_code(req.code, req.redirect_uri)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Code exchange failed: {e}") from e

    if "access_token" not in tokens:
        raise HTTPException(
            status_code=400,
            detail=f"Code exchange did not return an access token: {tokens.get('error', tokens)}",
        )

    # Fetch user email via userinfo endpoint.
    email = ""
    try:
        user_info = auth.get_user_info(tokens["access_token"])
        email = user_info.get("email", "")
    except Exception:  # noqa: BLE001
        # Non-fatal: we can still store tokens with user_id as email fallback.
        email = ""

    tokens["email"] = email or req.user_id
    _get_token_store().save_tokens(req.user_id, tokens)

    return {"connected": True, "email": email or req.user_id}


@router.get("/auth/google/callback")
async def google_callback_get(
    code: str = Query("", description="OAuth authorization code"),
    state: str = Query("", description="Frontend callback URL and user_id (JSON or legacy URL)"),
    error: str = Query("", description="OAuth error"),
):
    """Handle the OAuth redirect from Google.

    Google redirects the browser here with ?code=XXX. We exchange the code
    server-side, store the tokens, then redirect the browser to the frontend
    callback page with the result.

    ``state`` is a JSON object ``{"callback": "<frontend callback>", "user_id": "<client-id>"}``
    so the popup can return to the right origin and tokens are isolated per
    browser client. Legacy plain-URL states still default to ``local-user``.
    """
    frontend_callback = "https://jarword.com/callback"
    user_id = "local-user"
    if state:
        try:
            parsed_state = json.loads(state)
            if isinstance(parsed_state, dict):
                frontend_callback = parsed_state.get("callback") or frontend_callback
                user_id = parsed_state.get("user_id") or user_id
            else:
                frontend_callback = state
        except Exception:  # noqa: BLE001
            # Legacy state was a raw frontend callback URL.
            frontend_callback = state

    if error:
        return RedirectResponse(
            url=f"{frontend_callback}?error={error}", status_code=302,
        )

    if not code:
        return RedirectResponse(
            url=f"{frontend_callback}?error=no_code", status_code=302,
        )

    auth = _get_auth()
    try:
        tokens = auth.exchange_code(code, _get_redirect_uri())
    except Exception as e:  # noqa: BLE001
        return RedirectResponse(
            url=f"{frontend_callback}?error=code_exchange_failed:{e}",
            status_code=302,
        )

    if "access_token" not in tokens:
        return RedirectResponse(
            url=f"{frontend_callback}?error=no_access_token",
            status_code=302,
        )

    # Fetch user email.
    email = ""
    try:
        user_info = auth.get_user_info(tokens["access_token"])
        email = user_info.get("email", "")
    except Exception:  # noqa: BLE001
        email = ""

    tokens["email"] = email or user_id
    _get_token_store().save_tokens(user_id, tokens)

    # Redirect to the frontend callback with success status.
    from urllib.parse import urlencode
    params = urlencode({"status": "success", "email": email})
    return RedirectResponse(
        url=f"{frontend_callback}?{params}", status_code=302,
    )


@router.get("/auth/google/status/{user_id}")
async def google_status(user_id: str):
    """Check whether a user has connected their Google Drive."""
    store = _get_token_store()
    tokens = store.get_tokens(user_id)
    if tokens is None:
        return {"connected": False, "email": None}
    return {"connected": True, "email": tokens.get("email")}


@router.post("/auth/google/disconnect/{user_id}")
async def google_disconnect(user_id: str):
    """Revoke tokens and delete them from the local store."""
    auth = _get_auth()
    deleted = auth.revoke_token(user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="No connected account for this user_id")
    return {"disconnected": True}


@router.get("/auth/google/url")
async def google_auth_url(
    redirect_uri: str = Query(..., description="OAuth redirect URI"),
    state: str = Query("", description="Optional opaque state parameter"),
):
    """Build the Google OAuth consent URL."""
    auth = _get_auth()
    url = auth.get_auth_url(redirect_uri, state)
    return {"auth_url": url}


# ─── Drive file endpoints ─────────────────────────────────────────────────


@router.get("/drive/files/{user_id}")
async def list_drive_files(
    user_id: str,
    query: str | None = Query(None),
    folder_id: str | None = Query(None),
    file_type: str | None = Query(None),
    page_size: int = Query(50, ge=1, le=500),
):
    """List files in the user's Google Drive with optional filters."""
    client = _get_client()
    try:
        files = client.list_files(
            user_id,
            query=query,
            folder_id=folder_id,
            file_type=file_type,
            page_size=page_size,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Drive API error: {e}") from e
    return {"files": files}


@router.get("/drive/download/{user_id}/{file_id}")
async def download_drive_file(
    user_id: str,
    file_id: str,
    format: str | None = Query(None, description="Export format for Google Docs"),
):
    """Download a file from Google Drive.

    For Google Docs/Sheets/Slides, exports to the requested format (default
    markdown). For regular files, downloads the binary content as-is.
    """
    client = _get_client()

    # Fetch metadata to determine whether this is a Google Doc.
    try:
        meta = client.get_file_metadata(user_id, file_id)
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Drive API error: {e}") from e

    mime_type = meta.get("mimeType", "")
    name = meta.get("name", file_id)

    is_google_doc = mime_type.startswith("application/vnd.google-apps.")

    try:
        if is_google_doc:
            fmt, export_mime, suffix = _export_settings_for_mime(mime_type, format)
            content = client.export_file(user_id, file_id, mime_type=export_mime)
            media_type = export_mime
        else:
            content = client.download_file(user_id, file_id)
            media_type = mime_type or "application/octet-stream"
            suffix = Path(name).suffix or ".bin"
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Download failed: {e}") from e

    if isinstance(content, str):
        content = content.encode("utf-8")

    download_name = Path(name).stem + suffix
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


def _suffix_for_format(fmt: str) -> str:
    return {
        "markdown": ".md",
        "text": ".txt",
        "pdf": ".pdf",
        "docx": ".docx",
        "csv": ".csv",
    }.get(fmt, ".md")


def _export_settings_for_mime(mime_type: str, requested_format: str | None = None) -> tuple[str, str, str]:
    """Pick export format name, MIME type, and file suffix for a Google Drive file.

    ``requested_format`` overrides the default when supplied by the caller.
    """
    if requested_format:
        export_mime = EXPORT_MIME_TYPES.get(requested_format, "text/markdown")
        return requested_format, export_mime, _suffix_for_format(requested_format)

    google_apps_kind = mime_type.split(".")[-1] if mime_type.startswith("application/vnd.google-apps.") else ""
    kind_to_format = {
        "document": "markdown",
        "spreadsheet": "csv",
        "presentation": "text",
    }
    fmt = kind_to_format.get(google_apps_kind, "markdown")
    export_mime = EXPORT_MIME_TYPES.get(fmt, "text/markdown")
    return fmt, export_mime, _suffix_for_format(fmt)


# ─── Import endpoint ──────────────────────────────────────────────────────


@router.post("/drive/import/{user_id}/{file_id}")
async def import_drive_file(
    user_id: str,
    file_id: str,
    project_id: str = Query(..., description="Target Jarword project ID"),
    format: str | None = Query(None, description="Export format for Google Docs"),
):
    """Download a file from Drive and ingest it into a Jarword project.

    Requires a ``project_id`` query parameter specifying the target project.
    """
    if _project_resolver is None:
        raise HTTPException(
            status_code=500,
            detail="Project resolver not configured.",
        )
    project = _project_resolver(project_id)

    client = _get_client()

    # Fetch metadata to determine file type and name.
    try:
        meta = client.get_file_metadata(user_id, file_id)
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Drive API error: {e}") from e

    mime_type = meta.get("mimeType", "")
    name = meta.get("name", file_id)
    is_google_doc = mime_type.startswith("application/vnd.google-apps.")

    try:
        if is_google_doc:
            fmt, export_mime, suffix = _export_settings_for_mime(mime_type, format)
            content = client.export_file(user_id, file_id, mime_type=export_mime)
        else:
            content = client.download_file(user_id, file_id)
            suffix = Path(name).suffix or ".bin"
    except RuntimeError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Download failed: {e}") from e

    if isinstance(content, str):
        content = content.encode("utf-8")

    # Write to a temp file and run the ingest pipeline.
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False, mode="wb") as f:
        f.write(content)
        temp_path = f.name

    try:
        doc, graph = ingest_file(temp_path, project)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Ingest failed: {e}") from e
    finally:
        Path(temp_path).unlink(missing_ok=True)

    return {
        "imported": True,
        "document_id": doc.id,
        "graph_id": graph.id,
    }


# ─── Helpers ──────────────────────────────────────────────────────────────


def get_cors_origins() -> list[str]:
    """Return the list of allowed CORS origins for the Drive router."""
    return list(ALLOWED_ORIGINS)


def configure_app(app: Any) -> None:
    """Attach the Drive router (and tighten CORS) to a FastAPI app.

    Call from the main app module to include the Drive endpoints.
    """
    app.include_router(router)
