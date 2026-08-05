# Google Drive Integration — Setup Guide

Jarword can import documents directly from your Google Drive. This guide walks
you through creating the Google Cloud project, enabling the right APIs,
configuring the OAuth consent screen, and wiring the credentials into Jarword.

The whole flow takes about 10 minutes. You only need a Google account.

---

## Prerequisites

- A Google account with access to [Google Cloud Console](https://console.cloud.google.com/).
- Jarword installed and the server runnable (`uv run uvicorn server.app:app --reload --port 8000`).
- For local development: the web UI on `http://localhost:5173`.
- For production: the deployed UI on `https://jarword.pages.dev`.

---

## Step 1 — Open Google Cloud Console

Go to **<https://console.cloud.google.com/>** and sign in with the Google
account that will own the integration.

> _Screenshot placeholder: Google Cloud Console dashboard._
>
> ![Google Cloud Console dashboard](./screenshots/gcp-console-dashboard.png)

---

## Step 2 — Create or select a project

1. Click the project selector at the top of the page (next to the logo).
2. Click **NEW PROJECT**.
3. Set the project name to something memorable, e.g. `jarword-drive`.
4. Leave the organization as **No organization** (unless you have a Workspace).
5. Click **CREATE**.
6. Once created, make sure the new project is selected in the top bar.

If you already have a project you want to reuse, just select it from the
dropdown and skip to Step 3.

> _Screenshot placeholder: project selector dialog._
>
> ![New project dialog](./screenshots/gcp-new-project.png)

---

## Step 3 — Enable the Google Drive API

1. Open the navigation menu (☰, top-left) → **APIs & Services** → **Library**.
2. Search for **Google Drive API**.
3. Open it and click **ENABLE**.

> _Screenshot placeholder: Drive API library page with ENABLE button._
>
> ![Enable Google Drive API](./screenshots/gcp-enable-drive-api.png)

---

## Step 4 — Enable the Google Picker API

The Google Picker lets users browse their Drive visually from inside Jarword.

1. Still in **APIs & Services** → **Library**.
2. Search for **Google Picker API**.
3. Open it and click **ENABLE**.

> _Screenshot placeholder: Picker API library page with ENABLE button._
>
> ![Enable Google Picker API](./screenshots/gcp-enable-picker-api.png)

---

## Step 5 — Configure the OAuth consent screen

1. Go to **APIs & Services** → **OAuth consent screen**.
2. Choose a user type:
   - **External** — for personal Google accounts (anyone can connect).
   - **Internal** — only available inside a Google Workspace organization.
3. Click **CREATE**.
4. Fill in the app information:
   - **App name**: `Jarword`
   - **User support email**: your email
   - **App logo**: (optional) the Jarword logo
   - **Application home page**: `https://jarword.com`
   - **Application privacy policy**: a link to your privacy policy (can be a
     placeholder for local use)
   - **Authorized domains**: add all three
     - `jarword.com`
     - `jarword.pages.dev`
     - `localhost`
   - **Developer contact information**: your email
5. Click **SAVE AND CONTINUE**.
6. On the **Scopes** step, click **ADD OR REMOVE SCOPES** and add:
   - `https://www.googleapis.com/auth/drive.readonly`
   - `openid`, `email`, `profile` ( userinfo)
7. Click **SAVE AND CONTINUE**.
8. On the **Test users** step, add your own Google account email (required
   while the app is in "Testing" status).
9. Click **SAVE AND CONTINUE** and review the summary.

> _Screenshot placeholder: OAuth consent screen form._
>
> ![OAuth consent screen](./screenshots/gcp-oauth-consent.png)

> **Note:** While the app stays in **Testing** status, only the test users you
> added can complete the OAuth flow. Move it to **In production** when you want
> other people to connect (External apps in production still require Google's
> verification for sensitive scopes, but `drive.readonly` is fine for personal
> use with a limited user base).

---

## Step 6 — Create the OAuth 2.0 Client ID

1. Go to **APIs & Services** → **Credentials**.
2. Click **+ CREATE CREDENTIALS** → **OAuth client ID**.
3. Select **Web application** as the application type.
4. Set the name to `Jarword Web Client`.
5. Under **Authorized JavaScript origins**, add:
   - `https://jarword.com`
   - `https://jarword.pages.dev`
   - `http://localhost:5173`
6. Under **Authorized redirect URIs**, add:
   - `https://jarword.fly.dev/auth/google/callback`
   - `http://localhost:5173/auth/google/callback`
7. Click **CREATE**.
8. A dialog appears with your **Client ID** and **Client Secret**. Copy both
   somewhere safe — you will not be shown the secret again (but you can
   regenerate it later).

> _Screenshot placeholder: OAuth client creation dialog with credentials._
>
> ![OAuth client credentials](./screenshots/gcp-oauth-client.png)

---

## Step 7 — (Optional) Create a Picker API key

The Google Picker also needs an API key. If you want the visual file browser:

1. Go to **APIs & Services** → **Credentials**.
2. Click **+ CREATE CREDENTIALS** → **API key**.
3. Copy the generated key.
4. Restrict it to the **Google Picker API** under **API restrictions**.

This is exposed to the frontend via the `/auth/google/config` endpoint as
`picker_api_key`. If you skip this, the Picker will not render but direct
OAuth import still works.

> **Note:** Jarword uses a server-side OAuth flow. Google redirects to the
> backend (`https://jarword.fly.dev/auth/google/callback` in production), which
> exchanges the code and then redirects the popup back to the frontend at
> `/callback`. Add the backend redirect URI exactly as shown above.

---

## Step 8 — Set environment variables

Jarword reads the credentials from the environment. The easiest way is to
create a `.env` file in the project root (see `.env.example`):

```bash
# .env  — NOT committed to git
GOOGLE_CLIENT_ID="your-client-id.apps.googleusercontent.com"
GOOGLE_CLIENT_SECRET="your-client-secret"
GOOGLE_PICKER_API_KEY="your-picker-api-key"   # optional

# Public OAuth callback URL for this backend (production default shown below).
# Override this if you are proxying a local backend through a public tunnel.
GOOGLE_REDIRECT_URI="https://jarword.fly.dev/auth/google/callback"

# Optional — a long random secret for signing OAuth state. If unset, the server
# falls back to GOOGLE_CLIENT_SECRET, but setting this is recommended for
# production deployments.
JARWORD_SECRET_KEY=""

# Server
JARWORD_SERVER_PORT=8000
```

Or export them in your shell before starting the server:

```bash
export GOOGLE_CLIENT_ID="your-client-id.apps.googleusercontent.com"
export GOOGLE_CLIENT_SECRET="your-client-secret"
export GOOGLE_PICKER_API_KEY="your-picker-api-key"   # optional
export GOOGLE_REDIRECT_URI="https://jarword.fly.dev/auth/google/callback"
export JARWORD_SECRET_KEY=""
```

> **Security:** Never commit `.env` to git. It is already in `.gitignore`.

---

## Step 9 — Restart the Jarword server

The server loads `.env` on startup via `python-dotenv`. Restart it so the new
variables take effect:

```bash
# From the project root
uv run uvicorn server.app:app --reload --port 8000
```

Verify the configuration is loaded by hitting the config endpoint:

```bash
curl -H "X-Client-Id: your-client-id" http://localhost:8000/auth/google/config
# {"configured":true,"picker_api_key":null,"redirect_uri":"https://jarword.fly.dev/auth/google/callback"}
```

If `configured` is `false`, the env vars were not picked up — see
[Troubleshooting](#troubleshooting).

---

## Step 10 — Connect from the Jarword UI

1. Open the Jarword web UI (`http://localhost:5173` in dev, or
   `https://jarword.pages.dev` in production).
2. Open a project and click **Connect to Google Drive**.
3. A Google sign-in popup appears. Approve the `drive.readonly` scope.
4. The popup closes and Jarword shows **Connected as <your-email>**.
5. Use the Google Drive picker to browse and import files into your project.

> _Screenshot placeholder: Jarword UI with the Connect button._
>
> ![Jarword connect button](./screenshots/jarword-connect-button.png)

---

## Troubleshooting

### `configured: false` from `/auth/google/config`

The server did not see `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`. Check:

- The `.env` file is in the **project root** (same directory as `pyproject.toml`).
- The variables are spelled exactly `GOOGLE_CLIENT_ID` and
  `GOOGLE_CLIENT_SECRET` (no extra spaces, no quotes around the key name).
- You restarted the server after editing `.env`.
- You are running the server with `uv run` from the project root so the
  working directory is correct.

### `redirect_uri_mismatch` during OAuth

The redirect URI sent to Google must exactly match one of the **Authorized
redirect URIs** you configured in Step 6. Double-check the scheme (`http` vs
`https`), the host, and the path (`/auth/google/callback`). Common mistakes:

- Forgetting `http://localhost:5173/auth/google/callback` for local dev.
- Using `https://jarword.pages.dev/auth/google/callback` instead of
  the backend callback `https://jarword.fly.dev/auth/google/callback`.

### `access_blocked` / `app not verified`

While the OAuth consent screen is in **Testing** status, only the emails listed
under **Test users** can connect. Either add your email to the test users list,
or move the app to **In production**.

### Popup blocked

Some browsers block the OAuth popup. Allow popups for the Jarword origin
(`localhost:5173` or `jarword.pages.dev`) and click **Connect** again.

### Picker does not render

The Google Picker requires a **Picker API key** (Step 7) and the Picker API
must be enabled (Step 4). Check that `/auth/google/config` returns a non-null
`picker_api_key`.

### `invalid_client` / `unauthorized_client`

The Client ID or Secret is wrong, or the OAuth client was deleted. Regenerate
the credentials in **APIs & Services** → **Credentials** and update `.env`.

### Tokens are not persisted

Jarword stores OAuth tokens in a local SQLite token store. If you see
`connected: false` right after connecting, make sure the server has write
access to its data directory and that the user ID is stable across requests.

---

## Reference

| Setting                    | Value                                            |
| -------------------------- | ------------------------------------------------ |
| App name                   | Jarword                                           |
| OAuth scope                | `https://www.googleapis.com/auth/drive.readonly` |
| JS origin (dev)            | `http://localhost:5173`                          |
| JS origin (prod)           | `https://jarword.com`                             |
| Redirect URI (dev)         | `http://localhost:5173/auth/google/callback`     |
| Redirect URI (prod)        | `https://jarword.fly.dev/auth/google/callback`    |
| Authorized domains         | `jarword.com`, `jarword.pages.dev`, `localhost`   |
| Env var: client ID         | `GOOGLE_CLIENT_ID`                               |
| Env var: client secret     | `GOOGLE_CLIENT_SECRET`                           |
| Env var: picker API key    | `GOOGLE_PICKER_API_KEY` (optional)               |
| Env var: redirect URI      | `GOOGLE_REDIRECT_URI` (optional)                 |
| Env var: state secret      | `JARWORD_SECRET_KEY` (optional)                  |
| Env var: server port       | `JARWORD_SERVER_PORT`                             |
| Config endpoint            | `GET /auth/google/config`                        |
