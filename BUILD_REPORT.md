# Jarword — Build Report

## Summary

Built a complete local-first cognitive computing environment from scratch.
The system transforms raw text documents into interactive, queryable
cognitive graphs with full provenance tracking, version control, and
extensible visualization.

## What Was Built

### 7 packages, 232 tests, 0 budget

| Component | Lines | Tests | Status |
|-----------|-------|-------|--------|
| jarword-core | ~2000 | 101 | Complete |
| jarword-ingest | ~600 | 45 | Complete |
| jarword-widgets | ~400 | 14 | Complete |
| jarword-gauntlet | ~500 | 18 | Complete |
| server | ~400 | 28 | Complete |
| cli | ~300 | 20 | Complete |
| apps/web | ~600 | 5 (vitest) | Builds clean |
| integration | ~250 | 6 | Complete |
| **Total** | **~5000** | **237** | **All passing** |

## Key Achievements

1. **CogGraph IR** — 16 node kinds, 17 edge kinds, provenance on every entity,
   confidence scores, model attribution. Serializable, versioned, editable.

2. **GraphPatch system** — All mutations through audited patches requiring
   intent, reason, verification, and provenance. Reversible cognition.

3. **Deterministic extraction** — No LLM required. Regex-based entity
   extraction (versioned names, CamelCase, ALL_CAPS), metric extraction,
   relation extraction (depends_on, implements, etc.), confidence boosting.

4. **SQLite store** — FTS5 full-text search, composite keys for graph
   versioning, patch history with parent chain.

5. **Full HTTP API** — FastAPI server with OpenAPI docs, covering projects,
   documents, graphs, nodes, patches, events, and queries.

6. **Interactive web UI** — React + React Flow two-pane layout with
   click-to-highlight provenance, node inspector, graph visualization.

7. **Widget framework** — 4 built-in widgets (Decision, Timeline,
   Architecture, Puzzle) demonstrating the extension system.

8. **Operator Gauntlet** — 10-criterion evaluation rubric, 3 seed scenarios,
   deterministic property checks, eval placeholders for human/LLM judging.

## Architecture Decisions

- **CogGraph IR is the product** — not the UI. The intermediate representation
  is the durable asset.
- **Local-first** — SQLite, no cloud, no auth, no external dependencies.
- **Deterministic first** — Phase 1 uses regex extraction. LLM extraction is
  a future pluggable provider, not a prerequisite.
- **Monorepo** — uv workspace with 7 independently installable packages.
- **Composite keys** — SQLite nodes/edges use (id, graph_id) so the same
  entity can appear across graph versions without collision.

## Quality Gates

- [x] All 232 Python tests pass
- [x] All 5 vitest tests pass
- [x] Web UI builds clean (tsc + vite)
- [x] Integration tests cover full pipeline (CLI + server + programmatic)
- [x] Gauntlet runs against real pipeline
- [x] No external API calls required
- [x] No secrets or credentials in code

## Demo Scenarios

### Demo 1: CLI Pipeline
```bash
uv run jarword init demo
uv run jarword ingest demo docs/vision.md
uv run jarword graph demo --detail
uv run jarword query demo "search:YOLO11"
uv run jarword export demo graph.json
```

### Demo 2: Server + API
```bash
uv run jarword serve demo
# Open http://localhost:8000/docs
# Create project, ingest text, query graph
```

### Demo 3: Web UI
```bash
uv run jarword serve demo
cd apps/web && npm run dev
# Open http://localhost:5173
# Paste text, see graph, click nodes, see provenance
```

### Demo 4: Gauntlet
```bash
uv run python -c "
from jarword_gauntlet import generate_gauntlet, run_gauntlet
report = run_gauntlet(generate_gauntlet())
import json
print(json.dumps(report.to_dict(), indent=2))
"
```

## Lessons Learned

1. **Composite keys matter early** — Using `id TEXT PRIMARY KEY` for nodes
   caused failures when patches created new graph versions with the same
   node IDs. Switching to `PRIMARY KEY (id, graph_id)` fixed this.

2. **Route ordering in FastAPI** — `/documents/{doc_id}` shadows
   `/documents/search` because `{doc_id}` matches "search". Fixed by
   declaring specific routes before parameterized ones.

3. **Pydantic validation as API boundary** — Letting Pydantic validation
   errors surface as 422 responses is cleaner than catching and reformatting.
   But for patch validation, explicit handling gives better error messages.

4. **Deterministic extraction is surprisingly effective** — Regex-based
   extraction of versioned names (YOLO11), CamelCase (CoreML), and ALL_CAPS
   (GPU) captures a significant fraction of technical entities without any
   LLM. This validates the "deterministic first" approach.

5. **Widget protocol with runtime_checkable** — Using `Protocol` with
   `@runtime_checkable` allows `isinstance` checks for widget compliance
   without requiring inheritance.
