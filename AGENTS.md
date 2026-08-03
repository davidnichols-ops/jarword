# Jarvis Word — Agent Guide

## Project

Jarvis Word is a local-first cognitive computing environment. It optimizes
**understanding**, not creation. The core primitive is a provenance-bearing
transformation pipeline: raw information → structured cognition → action
surface. The current representation of "structured cognition" is the
CogGraph (a typed graph with provenance on every node and edge).

## Architecture in one paragraph

Documents are ingested and chunked with span tracking. An extractor
(deterministic now, LLM later) produces a CogGraph — Pydantic models
persisted in SQLite, projected into NetworkX for computation. All mutations
flow through GraphPatch (TD-11): patches require author, intent, reason,
verification, and provenance on every added node/edge. The runtime rejects
patches missing any required field. A FastAPI server exposes the graph; a
React + React Flow UI renders it. Widgets, agents, and plugins are all
consumers/producers of the same IR.

## Key decisions (do not violate)

- **TD-11**: GraphPatch is the ONLY mutation path. No direct mutation.
  Patches without reason/verification/provenance are rejected. This is
  enforced in code, not in docs.
- **Local-first**: no cloud, no auth, no sync. SQLite is the only store.
- **No graph database product**: the graph is a representation, not the
  product. The product is the pipeline.
- **Provenance is non-negotiable**: every node and edge traces to a source
  span. Without provenance, extraction is unverifiable.

## Build & test

```bash
# Install everything
uv sync

# Run all tests
uv run pytest

# Run lint
uv run ruff check packages server cli tests

# CLI demo
uv run jarvis init my-project
uv run jarvis ingest my-project file.md
uv run jarvis graph my-project

# Server
uv run uvicorn server.app:app --reload --port 8000

# Web UI
cd apps/web && npm install && npm run dev
```

## Conventions

- Typed Python with Pydantic v2 for all IR models.
- Conventional commits. No AI co-author trailers.
- Run `uv run pytest` before committing.
- Every package has its own pyproject.toml and is independently importable.
- Tests live alongside code (`tests/` in each package) plus root `tests/`
  for integration.

## Lessons learned (updated as we go)

(Recorded at end of each phase.)
