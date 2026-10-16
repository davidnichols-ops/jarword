> **Unmaintained as of 2026-10-16.** Not a current project. The tree is kept so the history stays public. Do not expect updates, installs, or maintenance. Current work is [trustcard](https://github.com/davidnichols-ops/trustcard) and [apple-quality-recognition-engine](https://github.com/davidnichols-ops/apple-quality-recognition-engine).

# Jarword

**A local-first cognitive computing environment. Optimizes understanding, not creation.**

Jarword is a knowledge tool that turns documents into interactive cognitive graphs. Instead of just reading a paper, you can explore its concepts as a visual network, query relationships, run cognitive cycles to surface insights, and collaboratively annotate with your team.

## What it does

- **Ingest** PDFs, DOCX, Markdown, plain text, Google Drive files, or Obsidian vaults
- **Explore** documents as interactive cognitive graphs (nodes = concepts, edges = relationships)
- **Query** the graph with natural language or structured queries
- **Annotate** with inline comments, track changes, and version history
- **Collaborate** with real-time multiplayer sessions (Yjs)
- **Compute** with embedded Jupyter kernels for code execution
- **Export** to Markdown, LaTeX, HTML, JSON, Mermaid, CSV, or Obsidian vaults
- **Sync** bidirectionally between document text and graph structure

## Quick start

### Prerequisites
- Python 3.11+ with [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ with npm

### Run locally

```bash
# Clone
git clone https://github.com/davidnicholsop/jarword.git
cd jarword

# Install Python deps
uv sync

# Install frontend deps
cd apps/web && npm install && cd ..

# Start the backend (terminal 1)
uv run uvicorn jarword_server.app:app --reload --port 8000

# Start the frontend (terminal 2)
cd apps/web && npm run dev
```

Open http://localhost:5173 — the frontend proxies API calls to the backend on port 8000.

### Run the deployed version

Visit **[jarword.pages.dev](https://jarword.pages.dev)** — the frontend is live, and the backend is hosted on Fly.io. Google Drive integration works out of the box (no manual setup needed).

## Architecture

```
jarvis-word/
├── packages/
│   ├── jarword-core/       # Core library: graph, ingest, cognition, collaboration
│   ├── jarword-ingest/     # Document parsers (PDF, DOCX, Markdown)
│   ├── jarword-widgets/    # UI widget utilities
│   └── jarword-gauntlet/   # Benchmark suite
├── server/                # FastAPI backend (106 endpoints)
├── cli/                   # Command-line interface
├── apps/web/              # React + TipTap frontend (Vite, Vitest)
└── tests/                 # Integration tests
```

**Tech stack:**
- Backend: Python, FastAPI, SQLite, Pydantic
- Frontend: React, TypeScript, TipTap, ReactFlow, Zustand, Vite
- Collaboration: Yjs
- Code execution: Jupyter kernels
- Deploy: Cloudflare Pages (frontend) + Fly.io (backend)

## Contributing

We welcome contributions of all kinds — bug fixes, new features, docs, design, or ideas.

### Ways to contribute

- **Build a feature you want** — see [good first issues](https://github.com/davidnicholsop/jarword/labels/good%20first%20issue) or propose your own
- **Report bugs** — open an issue with steps to reproduce
- **Request features** — open an issue with the `feature-request` label
- **Improve docs** — clarify README, add examples, fix typos
- **Design** — improve UI/UX, suggest layouts, create assets

### How to add a feature

1. **Check existing issues** — someone may have already requested it
2. **Open an issue** describing what you want to build and why
3. **Fork & branch** — `git checkout -b feat/my-feature`
4. **Implement** — follow existing patterns (see `AGENTS.md` for conventions)
5. **Test** — add tests for your feature, run `uv run pytest -q` and `cd apps/web && npx vitest run`
6. **Lint** — run `uv run ruff check packages server --fix` and `cd apps/web && npx tsc --noEmit`
7. **PR** — open a pull request with a clear description

### Feature ideas (open for grabs)

These are features we'd love to see but haven't built yet:

- **Plugin system** — let users write Python plugins that extend the graph
- **Markdown live preview** — side-by-side editor and preview
- **Graph layouts** — force-directed, hierarchical, circular layout options
- **Citation graph** — visualize citation networks across multiple papers
- **Zotero sync** — two-way sync with Zotero libraries
- **Notion import** — import Notion pages as documents
- **Voice notes** — record audio, transcribe, add to graph
- **Mobile app** — React Native wrapper for the frontend
- **Dark mode** — theme system with dark/light/auto
- **Keyboard-driven navigation** — vim-style keybindings for graph exploration
- **AI summarization** — generate summaries at different levels of detail
- **Graph diff** — compare two versions of a graph visually
- **Export to Anki** — generate flashcards from graph nodes
- **Web clipper** — browser extension to clip web pages into the graph

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed setup and conventions.

### Development commands

```bash
# Python tests
uv run pytest -q

# Frontend tests
cd apps/web && npx vitest run

# Lint
uv run ruff check packages server --fix
cd apps/web && npx tsc --noEmit

# Build frontend
cd apps/web && npm run build
```

## Self-hosting

### Frontend (Cloudflare Pages)

```bash
cd apps/web
npm run build
npx wrangler pages deploy dist --project-name=jarword --branch=main
```

### Backend

Deploy the FastAPI server to your preferred host (Fly.io, Railway, Render, etc.):

```bash
uv run uvicorn jarword_server.app:app --host 0.0.0.0 --port 8000
```

Set environment variables for Google Drive (optional):
```bash
export GOOGLE_CLIENT_ID="your-client-id"
export GOOGLE_CLIENT_SECRET="your-client-secret"
```

See [`docs/google-drive-setup.md`](apps/web/public/docs/google-drive-setup.md) for Google Drive configuration.

## License

MIT — see [LICENSE](LICENSE). Do whatever you want with it.

## Status

Jarword is unmaintained as of 2026-10-16. The notes below are historical.
