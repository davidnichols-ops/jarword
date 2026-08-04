# Jarword — Roadmap

Each phase ends with: **working demo + tests + architecture review +
lessons learned**. No phase is "done" until those four exist. After every
milestone we ask: *what limitation prevents this becoming a 10-year
platform?* and fix the highest-leverage one before the next phase.

The IR (CogGraph) is the spine. Phases 2–8 are additive on top of it.

## Phase 0 — Research & Architecture  ✅ (this document set)

- `docs/vision.md` — thesis, wedge, what it is NOT
- `docs/architecture.md` — CogGraph IR, subsystem map, event bus, agents
- `docs/competitive-analysis.md` — gap analysis
- `docs/technical-decisions.md` — 15 recorded decisions with alternatives
- `docs/roadmap.md` — this file

**Demo:** the architecture proposal itself.
**Tests:** none yet (no code).
**Architecture review:** this is the architecture review.
**Lessons:** recorded at end of phase in `AGENTS.md`.

## Phase 1 — Core Runtime

**Goal:** the IR exists, persists, and is queryable. No UI, no LLM yet.

- `jarword-core/graph/models.py` — Pydantic CogGraph, Node, Edge,
  Provenance, GraphPatch, ExtractionMeta.
- `jarword-core/graph/store.py` — SQLite persistence (round-trip).
- `jarword-core/graph/view.py` — NetworkX view + algorithms.
- `jarword-core/graph/patch.py` — apply/diff GraphPatch; reject patches
  missing reason/verification/provenance.
- `jarword-core/events/` — typed async event bus.
- `jarword-core/project/` — Project model, open/create/list.
- `jarword-core/plugins/` — Plugin protocol + entry-point registry (stub).
- `jarword-core/config.py` — pydantic-settings + TOML.

**Demo:** a Python script builds a CogGraph by hand, persists it, reloads
it, runs a query, applies a patch, diffs.
**Tests:** pytest — models, store round-trip, view algorithms, patch
apply/reject, event bus pub/sub, project lifecycle.
**Architecture review:** is the IR sufficient for Phase 2–8? (Check at end.)
**Lessons:** recorded.

## Phase 2 — Document Intelligence Engine

**Goal:** ingest text → extract a CogGraph with provenance, locally.

- `jarword-ingest` — `.txt` + `.md` parsers, chunker with span tracking.
- `jarword-extract` — `Provider` protocol + `OllamaProvider` + versioned
  extraction prompt → validated CogGraph. Per-chunk extraction with
  provenance, then merge.
- `jarword-extract/providers/mlx.py` — MLX provider (macOS fast path).
- `jarword-extract/providers/openai_compat.py` — OpenAI-compatible endpoint.
- Merge strategy: node dedup by (label, kind) with confidence fusion.
- PDF (pypdf) + DOCX (python-docx) parsers, marked `lossy=True`.

**Demo:** `jarword ingest paper.txt && jarword extract` → a CogGraph JSON
with nodes, edges, and provenance spans, viewable via `jarword graph show`.
**Tests:** parser span correctness, extractor with a **mock provider**
(deterministic, no model required), merge dedup, provenance attachment,
lossy-flag on PDF.
**Architecture review:** does extraction quality + provenance hold up
against a real paper with a real Ollama model? (Manual verification step.)
**Lessons:** recorded.

## Phase 3 — Visual Understanding Interface

**Goal:** localhost web UI — document pane (left) ↔ graph pane (right).

- `apps/web` — Vite + React + TS + React Flow + Tailwind + Zustand.
- `server/` — FastAPI: `POST /ingest`, `POST /extract`, `GET /graph`,
  `GET /document`, `GET /query`, plus static serve.
- Click a node → highlight provenance spans in the document pane.
- `GET /query?q=depends_on:YOLO11` → subgraph.

**Demo:** paste a paper in the UI, watch the graph render, click nodes,
run a query.
**Tests:** vitest (components), FastAPI TestClient (routes), one Playwright
e2e (paste → graph renders) — Playwright optional in Phase 3, required by
Phase 6.
**Architecture review:** is the IR→UI contract stable enough to build
widgets on?
**Lessons:** recorded.

## Phase 4 — Cognitive Widgets

**Goal:** modular visual components, each a view over the CogGraph.

- `jarword-widgets` (FE) — widget registry; each widget declares the
  node/edge kinds it consumes.
- Widgets (build graph view first, then one or two more):
  - **Concept/Dependency graph** (already the core viz — formalize as a widget)
  - **Decision Widget** — options, probabilities, unknown variables
  - **Architecture Widget** — components, dependencies, bottlenecks
  - **Learning Widget** — prerequisite tree, mastery map
  - **Puzzle Widget** — difficulty, domains, reasoning path, assumptions
- Widgets are plugins: `WidgetSpec` in the plugin protocol.

**Demo:** switch the right pane between graph/decision/architecture views
on the same document.
**Tests:** per-widget unit tests on a fixture CogGraph.
**Architecture review:** do widgets need IR extensions (new node kinds)?
**Lessons:** recorded.

## Phase 5 — Agent System

**Goal:** agents as constrained `GraphPatch` producers.

- `jarword-agents` — Agent protocol, runtime that enforces
  intent/reason/output/verification + provenance on every patch.
- Agents (start with one or two, fleet emerges):
  - **Extractor** (already exists; formalize as an agent)
  - **Critic** — flags low-confidence nodes, contradictions, missing
    provenance
  - **Research** — extends graph with related concepts (cited)
  - **Architecture** — specializes in system-description graphs
  - **Teacher** — generates prerequisite trees + explanations
- Shared workspace = the project's CogGraph + event bus.

**Demo:** run the Critic agent on an extracted graph; it produces a patch
flagging 3 unsupported claims; user accepts/rejects via UI.
**Tests:** agent emits valid patch; runtime rejects patches missing
required fields; provenance check rejects unprovenanced nodes.
**Architecture review:** is the verification gate actually unavoidable?
**Lessons:** recorded.

## Phase 6 — 20-Minute Cognitive Puzzle System

**Goal:** the example use case — "Operator Gauntlet."

- Puzzle generator: timed challenge, domain allocation, scoring rubric,
  reasoning analysis — all derived from a CogGraph.
- Post-completion evaluation: technical reasoning, strategic thinking,
  systems thinking, decision quality.
- **Cognitive profile v1** — simple rubric, not full psychometrics. The
  full longitudinal profile is a later milestone.

**Demo:** user starts the Gauntlet, completes within 20 min, receives a
scored profile.
**Tests:** generator determinism with a seed; rubric scoring on a fixture
response; profile serialization.
**Architecture review:** does the puzzle produce *measurement* or
*theater*? Be honest.
**Lessons:** recorded.

## Phase 7 — Local AI Integration (hardening)

**Goal:** providers are robust, swappable, and auditable.

- Provider health checks, fallback, timeout, retry with backoff.
- Model comparison view: same document, two models, diff the graphs.
- Embedding-backed semantic search over nodes/edges (sqlite-vec).
- `jarword models list/check/benchmark`.

**Demo:** switch provider mid-project; compare two models' graphs on one
paper.
**Tests:** provider failover; embedding index build; semantic search
recall on a fixture.
**Architecture review:** is provider variance captured well enough to
trust?
**Lessons:** recorded.

## Phase 8 — Ecosystem Layer

**Goal:** install cognitive environments.

- Plugin protocol finalized: entry points, `WidgetSpec`, event
  subscriptions, manifest.
- Example plugins: `plugins/research`, `plugins/coding`,
  `plugins/education`, `plugins/lifeos`.
- `jarword plugin install/list/enable` (from local path or git URL —
  **not** a marketplace yet).
- Plugin sandboxing: a plugin runs in-process but its patch submissions go
  through the same verification gate as agents.

**Demo:** `jarword plugin install ./plugins/research` → research widget +
research agent available in the UI.
**Tests:** plugin load/registry; a plugin's patch is verified; bad plugin
with empty reason is rejected.
**Architecture review:** is the protocol stable enough to freeze for v1?
**Lessons:** recorded.

## Post-MVP limitations to attack (the 10-year question)

After each phase, the highest-leverage limitation likely is:

1. **After Phase 1:** IR expressiveness — can it represent claims vs
   concepts vs evidence distinctly? (Fix node kinds.)
2. **After Phase 2:** extraction quality — confidence + provenance must
   actually be useful, not decorative. (Fix the merge + confidence
   fusion.)
3. **After Phase 3:** IR→UI contract stability — if the UI keeps breaking
   on IR changes, the contract is wrong. (Freeze the JSON schema.)
4. **After Phase 5:** agent verification — is the gate unavoidable, or
   can an agent route around it? (Wire it into every patch path.)
5. **After Phase 8:** the round-trip (graph → prose) — without it, Jarword
   Word is read-only understanding. This is the capability that makes it a
   10-year platform. Design the IR now so it's possible; build it after
   Phase 8.

## MVP definition (the bar for "thesis works")

A user pastes a technical paper as `.txt`. With one local command they get:

1. A rendered document on the left.
2. An interactive concept/dependency graph on the right.
3. Clicking a graph node highlights the source span that produced it.
4. A query ("what depends on YOLO11?") returns a subgraph.
5. All offline with a local Ollama model. No cloud. No account.

MVP = Phase 0 + 1 + 2 + 3, minimal. Everything else extends it.
