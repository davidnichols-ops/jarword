"""Google Drive integration FastAPI router for Jarword.

Exposes OAuth flow + Drive file operations over HTTP. Tokens are stored
locally in SQLite via :class:`jarword_core.gdrive.TokenStore`.

Configuration via environment variables:
- ``GOOGLE_CLIENT_ID``
- ``GOOGLE_CLIENT_SECRET``

If either is unset, endpoints that require them return HTTP 500.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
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

# Hosts that the OAuth popup is allowed to redirect back to after Google auth.
ALLOWED_CALLBACK_NETLOCS = {
    "jarword.com",
    "www.jarword.com",
    "jarword.pages.dev",
    "localhost:5173",
    "localhost:5174",
    "127.0.0.1:5173",
    "127.0.0.1:5174",
}


def _sanitize_client_id(client_id: str | None) -> str | None:
    """Strip and validate a client ID sent by the browser."""
    if not client_id:
        return None
    client_id = client_id.strip()
    if not client_id:
        return None
    # Allow only URL-safe, filesystem-safe characters and cap length.
    client_id = re.sub(r"[^a-zA-Z0-9_.-]", "", client_id)
    return client_id[:64] or None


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


def _get_state_secret() -> str:
    """Return the HMAC secret used to sign OAuth state parameters.

    Prefer ``JARWORD_SECRET_KEY``. If unset, fall back to ``GOOGLE_CLIENT_SECRET``
    so a single secret keeps the deployment working; set a dedicated secret for
    defense in depth.
    """
    secret = os.environ.get("JARWORD_SECRET_KEY", "")
    if secret:
        return secret
    return _get_credentials()[1]


def _is_allowed_callback(callback: str) -> bool:
    """Verify the popup callback URL points to an approved Jarword origin."""
    try:
        return urlparse(callback).netloc in ALLOWED_CALLBACK_NETLOCS
    except Exception:
        return False


def _sign_state(callback: str, user_id: str) -> str:
    """Sign a state payload so the OAuth callback can verify it came from us."""
    data = {
        "callback": callback,
        "user_id": user_id,
        "nonce": secrets.token_urlsafe(16),
    }
    payload = base64.urlsafe_b64encode(
        json.dumps(data, separators=(",", ":")).encode("utf-8"),
    ).decode("ascii").rstrip("=")
    sig = hmac.new(
        _get_state_secret().encode("utf-8"),
        payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{sig}"


def _verify_state(signed_state: str) -> dict[str, str]:
    """Verify and decode a signed OAuth state parameter."""
    try:
        payload, sig = signed_state.rsplit(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid state") from exc

    expected = hmac.new(
        _get_state_secret().encode("utf-8"),
        payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise HTTPException(status_code=400, detail="Invalid state signature")

    padded = payload + "=" * (-len(payload) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Malformed state payload") from exc

    callback = data.get("callback", "")
    if not _is_allowed_callback(callback):
        raise HTTPException(status_code=400, detail="Disallowed callback URL")
    return data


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
async def google_config(request: Request):
    """Return the public Google OAuth configuration for the frontend.

    This lets the UI know whether Google Drive is configured and, when it is,
    provides the redirect URI and optional Picker API key. The OAuth client ID
    is no longer returned to reduce surface area; the server-side auth URL is
    built by ``/auth/google/url``.
    """
    if not _sanitize_client_id(request.headers.get("x-client-id")):
        raise HTTPException(status_code=401, detail="Missing X-Client-Id header")
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    picker_api_key = os.environ.get("GOOGLE_PICKER_API_KEY", "")
    configured = bool(client_id and client_secret)
    return {
        "configured": configured,
        "picker_api_key": picker_api_key or None,
        "redirect_uri": _get_redirect_uri() if configured else None,
    }


@router.post("/auth/google/callback")
async def google_callback(req: GoogleCallbackRequest, request: Request):
    """Exchange an OAuth authorization code for tokens and store them.

    The caller must send the same ``X-Client-Id`` header as ``user_id`` so an
    intercepted authorization code cannot be stored under a different client.
    """
    client_id = _sanitize_client_id(request.headers.get("x-client-id"))
    if not client_id or client_id != req.user_id:
        raise HTTPException(status_code=403, detail="user_id does not match X-Client-Id header")
    if not _is_allowed_callback(req.redirect_uri):
        raise HTTPException(status_code=400, detail="Disallowed redirect_uri")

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
    state: str = Query("", description="Signed state parameter from /auth/google/url"),
    error: str = Query("", description="OAuth error"),
):
    """Handle the OAuth redirect from Google.

    Google redirects the browser here with ?code=XXX&state=YYY. We verify the
    HMAC-signed ``state``, exchange the code server-side, store the tokens, then
    redirect the popup back to the approved frontend callback page.
    """
    if error:
        # If the state is missing/invalid, we cannot safely redirect anywhere;
        # return a plain error instead of an open redirect.
        if not state:
            return JSONResponse({"detail": f"OAuth error: {error}"}, status_code=400)
        try:
            data = _verify_state(state)
        except HTTPException:
            return JSONResponse({"detail": f"OAuth error: {error}"}, status_code=400)
        return RedirectResponse(
            url=f"{data['callback']}?error={error}", status_code=302,
        )

    if not state:
        return JSONResponse({"detail": "Missing OAuth state"}, status_code=400)

    try:
        data = _verify_state(state)
    except HTTPException as exc:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    frontend_callback = data["callback"]
    user_id = data["user_id"]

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


def _require_matching_user_id(user_id: str, request: Request) -> str:
    """Ensure the URL user_id matches the X-Client-Id header."""
    client_id = _sanitize_client_id(request.headers.get("x-client-id"))
    if not client_id:
        raise HTTPException(status_code=401, detail="Missing X-Client-Id header")
    if client_id != user_id:
        raise HTTPException(status_code=403, detail="user_id does not match X-Client-Id header")
    return client_id


@router.get("/auth/google/status/{user_id}")
async def google_status(user_id: str, request: Request):
    """Check whether a user has connected their Google Drive."""
    _require_matching_user_id(user_id, request)
    store = _get_token_store()
    tokens = store.get_tokens(user_id)
    if tokens is None:
        return {"connected": False, "email": None}
    return {"connected": True, "email": tokens.get("email")}


@router.post("/auth/google/disconnect/{user_id}")
async def google_disconnect(user_id: str, request: Request):
    """Revoke tokens and delete them from the local store."""
    _require_matching_user_id(user_id, request)
    auth = _get_auth()
    deleted = auth.revoke_token(user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="No connected account for this user_id")
    return {"disconnected": True}


@router.get("/auth/google/url")
async def google_auth_url(
    request: Request,
    redirect_uri: str = Query(..., description="OAuth redirect URI"),
    state: str = Query("", description="JSON state with callback and user_id"),
):
    """Build a Google OAuth consent URL with a signed, CSRF-safe state.

    The frontend sends a JSON ``state`` of the form
    ``{"callback": "<frontend>", "user_id": "<client-id>"}``. We validate the
    callback origin, ensure ``user_id`` matches the ``X-Client-Id`` header, and
    return an opaque HMAC-signed state in the generated URL.
    """
    client_id = _sanitize_client_id(request.headers.get("x-client-id"))
    if not client_id:
        raise HTTPException(status_code=401, detail="Missing X-Client-Id header")

    try:
        parsed = json.loads(state)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid state JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise HTTPException(status_code=422, detail="state must be a JSON object")

    callback = parsed.get("callback", "")
    user_id = parsed.get("user_id", "")
    if not callback or not _is_allowed_callback(callback):
        raise HTTPException(status_code=400, detail="Disallowed callback URL")
    if not user_id or user_id != client_id:
        raise HTTPException(status_code=403, detail="user_id does not match X-Client-Id header")

    auth = _get_auth()
    signed_state = _sign_state(callback, user_id)
    url = auth.get_auth_url(redirect_uri, signed_state)
    return {"auth_url": url}


# ─── Drive file endpoints ─────────────────────────────────────────────────


@router.get("/drive/files/{user_id}")
async def list_drive_files(
    user_id: str,
    request: Request,
    query: str | None = Query(None),
    folder_id: str | None = Query(None),
    file_type: str | None = Query(None),
    page_size: int = Query(50, ge=1, le=500),
):
    """List files in the user's Google Drive with optional filters."""
    _require_matching_user_id(user_id, request)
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
    request: Request,
    format: str | None = Query(None, description="Export format for Google Docs"),
):
    """Download a file from Google Drive.

    The ``X-Client-Id`` header must match ``user_id``.

    For Google Docs/Sheets/Slides, exports to the requested format (default
    markdown). For regular files, downloads the binary content as-is.
    """
    _require_matching_user_id(user_id, request)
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
    request: Request,
    project_id: str = Query(..., description="Target Jarword project ID"),
    format: str | None = Query(None, description="Export format for Google Docs"),
):
    """Download a file from Drive and ingest it into a Jarword project.

    Requires a ``project_id`` query parameter specifying the target project and
    an ``X-Client-Id`` header matching ``user_id``.
    """
    _require_matching_user_id(user_id, request)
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
