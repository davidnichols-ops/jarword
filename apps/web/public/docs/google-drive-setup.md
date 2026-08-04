# Google Drive Setup Guide

Google Drive integration requires the Jarword backend server running locally or on a server you control. The static site at jarword.pages.dev does not include a backend.

## Prerequisites

1. **Python 3.12+** with `uv` installed
2. **The Jarword backend server** running locally
3. **A Google Cloud Project** with Drive API enabled

## Step 1: Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Navigate to **APIs & Services > Library**
4. Search for **Google Drive API** and click **Enable**

## Step 2: Create OAuth 2.0 Credentials

1. Go to **APIs & Services > Credentials**
2. Click **Create Credentials > OAuth client ID**
3. Select **Web application**
4. Add authorized redirect URI: `http://localhost:8000/auth/google/callback`
5. Copy the **Client ID** and **Client Secret**

## Step 3: Set Environment Variables

```bash
export GOOGLE_CLIENT_ID="your-client-id.apps.googleusercontent.com"
export GOOGLE_CLIENT_SECRET="your-client-secret"
```

Add these to your `~/.zshrc` or `~/.bashrc` for persistence.

## Step 4: Start the Backend Server

```bash
cd /path/to/jarvis-word
uv run uvicorn jarword_server.app:app --reload --port 8000
```

## Step 5: Run the Frontend Locally

```bash
cd apps/web
npm run dev
```

The frontend at `http://localhost:5173` will proxy API calls to `http://localhost:8000`.

## Step 6: Connect

1. Open the app in your browser
2. Click **Connect to Google Drive**
3. Authorize in the popup
4. You're connected — you can now browse and import Drive files

## Troubleshooting

### "Server not available" error
The backend server is not running. Start it with `uv run uvicorn jarword_server.app:app --port 8000`.

### "Popup blocked" error
Allow popups for the site in your browser settings.

### "Authentication failed" error
Check that your redirect URI matches exactly: `http://localhost:8000/auth/google/callback`

### Using the deployed site (jarword.pages.dev)
The deployed site is static-only — there's no backend. To use Google Drive, you must run the backend server locally and use the local frontend (`npm run dev`).
