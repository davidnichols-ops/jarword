# Jarword — Development Guide

## Setup

```bash
# Clone
git clone <repo>
cd jarword

# Install all Python packages (uv workspace)
uv sync --all-packages

# Install web dependencies
cd apps/web && npm install && cd ..

# Verify
uv run pytest -q          # 232 tests
cd apps/web && npx vitest run  # 5 tests
```

## Project Structure

```
jarword/
├── docs/                    # Architecture, vision, roadmap, decisions
├── packages/
│   ├── jarword-core/         # CogGraph IR, store, view, patch, events, project
│   ├── jarword-ingest/       # Parsers, chunker, deterministic extractor
│   ├── jarword-widgets/      # Widget framework + 4 built-in widgets
│   └── jarword-gauntlet/     # Evaluation rubric, scenarios, runner
├── server/                  # FastAPI server
├── cli/                     # Typer CLI
├── apps/
│   └── web/                 # React + TypeScript + Vite + React Flow
├── tests/                   # Integration tests
├── pyproject.toml           # uv workspace coordinator
└── AGENTS.md                # Agent instructions
```

## Common Commands

```bash
# Python
uv run pytest                                    # All tests
uv run pytest packages/jarword-core/tests/ -q     # Just core
uv run pytest tests/test_integration.py -v       # Integration
uv run ruff check .                              # Lint
uv run ruff format .                             # Format

# Web
cd apps/web && npx tsc --noEmit                  # Typecheck
cd apps/web && npx vite build                    # Build
cd apps/web && npx vitest run                    # Test

# CLI
uv run jarword --help
uv run jarword init test-proj
uv run jarword ingest test-proj some-file.md
uv run jarword graph test-proj --detail
uv run jarword query test-proj "search:YOLO11"

# Server
uv run uvicorn jarword_server.app:app --reload --port 8000
# Or via CLI:
uv run jarword serve test-proj
```

## Adding a New Widget

```python
from jarword_widgets.registry import Widget, WidgetResult
from jarword_core.graph.models import CogGraph, NodeKind, EdgeKind

class MyWidget:
    name = "my_widget"
    display_name = "My Widget"
    description = "Does something cool"
    node_kinds = [NodeKind.concept]
    edge_kinds = [EdgeKind.depends_on]

    def render(self, graph: CogGraph) -> WidgetResult:
        # Analyze the graph
        concepts = graph.nodes_by_kind(NodeKind.concept)
        return WidgetResult(
            widget_name=self.name,
            render_type="list",
            title="My Widget",
            data={"concepts": [c.label for c in concepts]},
        )

# Register
from jarword_widgets import default_registry
registry = default_registry()
registry.register(MyWidget())
```

## Adding a Gauntlet Scenario

```python
from jarword_gauntlet import GauntletScenario, ExpectedProperty, generate_gauntlet

scenario = GauntletScenario(
    id="scenario_04_custom",
    name="My Custom Scenario",
    description="Tests X",
    difficulty="medium",
    document_format="md",
    document_content="# Your document text here...",
    expected_properties=[
        ExpectedProperty("min_nodes", "At least 5 nodes", "count_min", 5),
        ExpectedProperty("has_concept", "Has concept nodes", "contains_kind", "concept"),
    ],
)

run = generate_gauntlet()
run.add_scenario(scenario)
```

## Architecture Notes

- The **CogGraph IR** is the product. Everything else (CLI, server, web, widgets)
  is a projection over it.
- All graph mutations go through **GraphPatch** — no direct mutation.
- The SQLite store uses **composite keys** (id, graph_id) so the same node can
  appear in multiple graph versions.
- The extractor is **deterministic** — no LLM required for Phase 1. LLM
  extraction is a future pluggable provider.
- The event bus is **sync now, async-ready** — subscribers are called inline,
  but the API supports future async dispatch.
