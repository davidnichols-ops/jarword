# Jarword — Roadmap v2

> 28 tasks in MAOS. 6 phases. Each phase independently useful.

## Phase 1: Cognitive Graph Foundation (DONE)

**Status:** Complete. 36 iterations. 519 tests passing.

- CogGraph IR (16 node kinds, 18 edge kinds, epistemic states, provenance)
- GraphPatch mutation system (TD-11 enforced)
- SQLite + FTS5 + NetworkX
- Deterministic extractor (regex-based)
- FastAPI server + React UI + Typer CLI
- Reasoning engine, belief revision, temporal indexing, explanation system
- Streaming ingestion for megabyte-scale files
- Accessibility (WCAG 2.1 AA), theme system, keyboard navigation
- 519 tests (477 Python + 42 web)

## Phase 2: LLM Intelligence + Chat Controller (NEXT)

**Goal:** Make the graph intelligent. Add LLM-based extraction and a chat controller that can manipulate any surface.

| Task ID | Task | Priority |
|---------|------|----------|
| #533 | LLM-based graph extractor (Ollama + MLX) | P10 |
| #534 | sqlite-vec semantic embeddings | P9 |
| #535 | Chat Surface — LLM controller with tool-use | P10 |
| #536 | Tool-use functions (query_graph, apply_patch, create_view, search_web) | P9 |

**Deliverable:** User can paste a document, get LLM-extracted graph (not just regex), chat with the LLM about the graph, and the LLM can propose patches.

**Why this phase first:** The deterministic extractor is the baseline. LLM extraction is the upgrade that makes the product genuinely useful for understanding. The chat controller is the user's primary interface to LLM intelligence.

## Phase 3: Document Surface + Templates + Export

**Goal:** The round-trip begins. Users can write documents that are projections of the graph, switch templates, and export.

| Task ID | Task | Priority |
|---------|------|----------|
| #537 | Document Surface — ProseMirror/TipTap editor | P8 |
| #538 | Template system (5 built-in) | P8 |
| #539 | KaTeX math rendering | P8 |
| #540 | Export system (Markdown, LaTeX, PDF, DOCX, HTML) | P7 |
| #541 | LLM-assisted template reorganization | P7 |
| #542 | Graph↔prose bidirectional sync | P7 |

**Deliverable:** User can write a document backed by the graph, switch between academic/technical/learning/blog templates, render math, and export to LaTeX.

**Why this phase second:** The round-trip (graph↔document) is the core differentiator. Without it, Jarword is just a graph viewer. With it, the inversion becomes real.

## Phase 4: Grid Surface + Living Cells

**Goal:** The "living cells" concept. A graph-backed table view where cells can be LLM prompts, graph queries, or computed values.

| Task ID | Task | Priority |
|---------|------|----------|
| #543 | Grid Surface — virtualized table view | P6 |
| #544 | Formula engine (arithmetic, string, LLM, graph queries) | P6 |
| #545 | Grid↔graph sync | P6 |
| #546 | Excel/CSV import | P6 |

**Deliverable:** User can view any graph query as a table, use `=LLM()` and `=DEPENDS_ON()` formulas, edit cells to update the graph, and import Excel files.

**Why this phase third:** The grid is the user's "dad's Excel" scenario. It's also the surface that makes the graph practically useful for analysis and comparison. But it depends on the graph being intelligent (Phase 2) and the round-trip being proven (Phase 3).

## Phase 5: Agents + Citations + Spell Check

**Goal:** The cognitive architecture becomes autonomous. Four agents review, research, analyze, and teach. Citations are retrieved with human approval. Spell check is graph-aware.

| Task ID | Task | Priority |
|---------|------|----------|
| #547 | Critic Agent | P5 |
| #548 | Research Agent | P5 |
| #549 | Architecture Agent | P5 |
| #550 | Teacher Agent | P5 |
| #551 | Citation retrieval pipeline (human-in-the-loop) | P5 |
| #552 | Graph-aware spell/grammar check | P5 |
| #553 | Bibliography export (BibTeX, CSL-JSON) | P4 |

**Deliverable:** User can run agents that propose patches (with approval), retrieve citations from real academic databases (with approval), and get graph-aware spell check.

**Why this phase fourth:** Agents are powerful but dangerous. They depend on LLM extraction (Phase 2) and the round-trip (Phase 3) being solid. Citations depend on the graph having claims that need evidence. Spell check depends on the graph having terminology.

## Phase 6: Plugins + Polish + Performance

**Goal:** Extensibility and production quality. Plugins, PDF/DOCX parsing, Zotero integration, canvas, progressive disclosure, performance benchmarks, undo/redo.

| Task ID | Task | Priority |
|---------|------|----------|
| #554 | Plugin system | P4 |
| #555 | PDF/DOCX parsers | P4 |
| #556 | Zotero API integration | P4 |
| #557 | Canvas Surface | P3 |
| #558 | Progressive disclosure UI | P3 |
| #559 | Performance benchmarks (10K, 50K, 100K nodes) | P3 |
| #560 | Undo/redo UI | P3 |

**Deliverable:** Third-party plugins, PDF/DOCX ingestion, Zotero reference import, spatial canvas, beginner-friendly UI, verified performance at scale, undo/redo.

## Phase 7: Collaboration + Integration (DEFERRED)

**Goal:** Real-time collaboration, Jupyter kernels, Obsidian compat, mobile. These are explicitly deferred — they're important but not required for the product to be valuable.

| Task ID | Task | Priority |
|---------|------|----------|
| #561 | Real-time collaboration (Yjs/Automerge) | P2 |
| #562 | Jupyter kernel integration | P2 |
| #563 | Obsidian Markdown compatibility | P2 |
| #564 | Mobile app | P1 |

## The build order

```
Phase 2 (LLM + Chat)     ──→  Phase 3 (Document + Templates)
                                      │
                                      ▼
Phase 4 (Grid + Cells)   ──→  Phase 5 (Agents + Citations)
                                      │
                                      ▼
Phase 6 (Plugins + Polish)  ──→  Phase 7 (Collaboration — deferred)
```

Each phase takes 2-4 weeks. The product is useful after Phase 2, valuable after Phase 3, and complete after Phase 6.

## What we're building RIGHT NOW

**Phase 2, Task #533: LLM-based graph extractor.**

This is the single highest-priority task. The deterministic extractor is the baseline. The LLM extractor is the upgrade that makes Jarword genuinely intelligent. Without it, the product is a regex pattern matcher with a graph UI. With it, the product understands documents.

The extractor will:
1. Implement the same ExtractorProtocol as the deterministic extractor
2. Use the Provider abstraction (Ollama, MLX, OpenAI-compatible)
3. Send chunks to the LLM with a structured prompt
4. Parse LLM output into nodes and edges with provenance
5. Fall back to deterministic extraction if LLM is unavailable
6. Support quality tiers (local 7B = basic, local 30B = good, cloud = best)
