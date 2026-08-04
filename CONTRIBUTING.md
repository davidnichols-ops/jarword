# Contributing to Jarword

Thanks for your interest in contributing! Jarword is a local-first cognitive computing environment — we welcome features, bug fixes, docs, and ideas.

## Quick start

```bash
# Clone your fork
git clone https://github.com/YOUR-USERNAME/jarword.git
cd jarword

# Install Python deps
uv sync

# Install frontend deps
cd apps/web && npm install && cd ..

# Start backend + frontend (two terminals)
uv run uvicorn jarword_server.app:app --reload --port 8000
cd apps/web && npm run dev
```

Open http://localhost:5173.

## Project structure

```
packages/
  jarword-core/       # Graph, ingest, cognition, collaboration, comments, track changes
  jarword-ingest/     # PDF, DOCX, Markdown parsers
  jarword-widgets/    # UI utilities
  jarword-gauntlet/   # Benchmarks
server/              # FastAPI backend — all REST endpoints
cli/                 # CLI tool (jarvis)
apps/web/            # React frontend (Vite, TipTap, ReactFlow)
tests/               # Integration tests
```

## Adding a feature

### 1. Pick something to build

- Browse [open issues](https://github.com/davidnicholsop/jarword/issues) for `good first issue` or `feature-request` labels
- Or open a new issue describing what you want to build

### 2. Follow existing patterns

**Backend (Python):**
- Endpoints go in `server/src/jarword_server/app.py`
- Core logic goes in `packages/jarword-core/src/jarword_core/`
- Use Pydantic v2 for all models
- All graph mutations go through `GraphPatch` (never direct mutation)
- Tests: `server/tests/test_<feature>.py` or `packages/jarword-core/tests/test_<feature>.py`

**Frontend (React/TypeScript):**
- Components go in `apps/web/src/components/`
- API methods go in `apps/web/src/api/client.ts`
- State management uses Zustand (`apps/web/src/store.ts`)
- Editor extensions use TipTap
- Tests: `apps/web/src/components/<Component>.test.tsx`

### 3. Test your changes

```bash
# Python tests
uv run pytest -q

# Frontend tests
cd apps/web && npx vitest run

# Lint
uv run ruff check packages server --fix
cd apps/web && npx tsc --noEmit
```

All tests must pass and lint must be clean before opening a PR.

### 4. Open a PR

```bash
git checkout -b feat/my-feature
git add -A
git commit -m "feat: short description of the feature"
git push origin feat/my-feature
```

Open a PR with:
- **Summary**: what changed
- **Why**: why it changed
- **Test plan**: how you verified it works

## Conventions

- **Conventional commits**: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`
- **No AI co-author trailers** — commits should look like they came from you
- **Typed Python**: Pydantic v2 for all IR models
- **Typed TypeScript**: strict mode, no `any` without justification
- **Tests alongside code**: every new feature needs tests
- **Provenance is sacred**: every graph node/edge must trace to a source span

## Reporting bugs

Open an issue with:
1. What you expected to happen
2. What actually happened
3. Steps to reproduce (be specific — include file types, graph state, etc.)
4. Browser/OS if it's a frontend issue

## Requesting features

Open an issue with the `feature-request` label:
1. What problem does this feature solve?
2. What would the ideal UX look like?
3. Any references or examples from other tools?

## Self-hosting

See the [README](README.md#self-hosting) for deployment instructions (Cloudflare Pages + Fly.io).

## License

By contributing, you agree that your contributions are licensed under the MIT License.
