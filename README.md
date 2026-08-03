# Jarvis Word

> A local-first cognitive computing environment. Optimizes **understanding**, not creation.

Jarvis Word transforms raw information into an interactive cognitive
environment. Paste a document, get a graph of its concepts, claims, and
dependencies — with provenance on every node. Explore, query, and extend
understanding, all locally.

## Status

**Phase 1 complete.** Core pipeline, server, CLI, web UI, widgets, and
evaluation gauntlet are all functional. 232 tests passing.

See `docs/status.md` and `docs/roadmap.md`.

## Quick start

```bash
# Install all packages
uv sync --all-packages

# Create a project
uv run jarvis init my-project

# Ingest a document
uv run jarvis ingest my-project docs/vision.md

# View the graph
uv run jarvis graph my-project

# Query the graph
uv run jarvis query my-project "search:YOLO11"
uv run jarvis query my-project "kind:tool"
uv run jarvis query my-project "depends_on:YOLO11"

# Export the graph
uv run jarvis export my-project graph.json

# Start the server + web UI
uv run jarvis serve my-project
cd apps/web && npm install && npm run dev
# Open http://localhost:5173
```

## Packages

| Package | Description |
|---------|-------------|
| `jarvis-core` | CogGraph IR, SQLite store, NetworkX view, GraphPatch system |
| `jarvis-ingest` | Deterministic ingestion: parsers, chunker, entity/relation extraction |
| `jarvis-widgets` | Cognitive widget framework: Decision, Timeline, Architecture, Puzzle |
| `jarvis-gauntlet` | Operator Gauntlet: evaluation rubric, scenario generator, runner |
| `server` | FastAPI server: projects, documents, graphs, nodes, patches, events |
| `cli` | Typer CLI: init, ingest, graph, query, export, nodes, patches, serve |
| `apps/web` | React + TypeScript + Vite + React Flow: two-pane document + graph UI |

## Architecture

The core primitive is a **provenance-bearing transformation pipeline**:
raw information → structured cognition → action surface. The current
representation of "structured cognition" is the **CogGraph** — a typed
graph where every node and edge carries provenance (source text span),
confidence, and model attribution.

Key design decisions:
- **CogGraph IR is the product** — not the UI. The intermediate representation
  is serializable, versioned, and editable.
- **GraphPatch system** — all mutations happen through audited patches with
  required intent, reason, verification, and provenance.
- **Local-first** — SQLite + sqlite-vec + FTS5. No cloud required.
- **Pluggable providers** — Ollama, MLX, OpenAI-compatible APIs.

See `docs/architecture.md` for the full architecture and `docs/technical-decisions.md`
for decision records.

## Testing

```bash
# Run all Python tests
uv run pytest

# Run web tests
cd apps/web && npx vitest run

# Run the Operator Gauntlet
uv run python -c "from jarvis_gauntlet import generate_gauntlet, run_gauntlet; print(run_gauntlet(generate_gauntlet()).to_dict())"
```

## License

MIT
