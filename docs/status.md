# Jarword — Status

## Current State

**Phase 1 complete.** The full cognitive pipeline is functional end-to-end:
raw text → parsed document → chunked → deterministic extraction → CogGraph →
SQLite store → queryable via CLI, server, and web UI.

## What Works

### Core (jarword-core)
- CogGraph IR with 16 node kinds, 17 edge kinds, provenance, confidence, model attribution
- SQLite store with FTS5 full-text search, composite keys for graph versioning
- NetworkX view with topological sort, centrality, shortest path, neighborhood, stats
- GraphPatch system with intent/reason/verification requirements, provenance enforcement
- Typed event bus (sync, async-ready)
- Project management (create, open, store lifecycle)
- Plugin protocol stub

### Ingestion (jarword-ingest)
- Parsers: txt, markdown (with heading/section detection), json
- Chunker: section-aware, paragraph-aware, configurable size
- Deterministic extractor: versioned names, CamelCase, ALL_CAPS, metrics, relations
- Confidence boosting on repeated mentions
- Deduplication across chunks

### Server (server)
- FastAPI with OpenAPI docs at /docs
- Projects: create, list, get
- Documents: ingest text, upload file, list, get, search
- Graphs: list, get head, get by id, stats
- Nodes: list (filtered), get with relationships, neighborhood
- Query: search, kind, depends_on, dependencies, path, default
- Patches: submit (with validation), list, history
- Events: list, kinds

### CLI (cli)
- init, ingest, graph (with detail), query (all modes), export, nodes, patches, info, serve
- Rich-formatted output with tables and panels

### Web UI (apps/web)
- React + TypeScript + Vite + React Flow
- Two-pane layout: document (left) + graph (right)
- Click node → provenance highlights in document
- Node inspector with relationships, provenance, confidence
- Project bar with create/select
- Ingest panel for pasting text
- Zustand state management
- Builds clean (339KB JS gzipped to 109KB)

### Widgets (jarword-widgets)
- Widget protocol + registry
- DecisionWidget: decisions, tradeoffs, risks, alternatives
- TimelineWidget: causal ordering via topological sort
- ArchitectureWidget: system/component/tool hierarchy, bottlenecks
- PuzzleWidget: difficulty, domains, reasoning paths

### Operator Gauntlet (jarword-gauntlet)
- 10-criterion rubric with weighted scoring
- 3 seed scenarios (easy, medium, hard)
- Deterministic property checks (count, label, kind, DAG, edge kind)
- Eval placeholders for human/LLM scoring
- Runner with report generation

## Test Count

- **232 Python tests** passing
- **5 vitest tests** passing (web)
- **6 integration tests** (end-to-end pipeline)

## What's Next

See `docs/roadmap.md` for the full roadmap. Key next steps:
1. LLM-based extraction (Ollama/MLX integration) for richer graphs
2. Vector search (sqlite-vec) for semantic queries
3. Web UI: drag-to-rearrange, multi-graph navigation, patch submission UI
4. More widgets: comparison, contradiction map, evidence chain
5. Gauntlet: LLM judge integration, human baseline graphs
