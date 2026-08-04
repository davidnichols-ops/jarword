# Jarword — Technical Decisions

Each decision states the choice, the alternatives considered, and the
reasoning. Decisions are reversible only with an architecture review.

## TD-01 — Python 3.11+ as the core language

**Choice:** Python ≥3.11 for all backend packages.
**Alternatives:** Rust, Go, TypeScript end-to-end.
**Reasoning:** User prefers typed Python with dataclasses. The LLM/local-
model ecosystem (Ollama client, mlx-lm, Pydantic, NetworkX) is native to
Python. Extraction prompts and graph manipulation are glue code, not
hot-path numerics — Python's speed is fine. Rust/Go buy performance we
don't need yet and lose the ecosystem. TypeScript end-to-end is attractive
but mlx-lm and the scientific stack don't live there.
**Revisit if:** extraction latency on large documents becomes the
bottleneck and a compiled extractor is justified.

## TD-02 — Pydantic v2 for the IR, dataclasses for internal value objects

**Choice:** CogGraph models are Pydantic v2 `BaseModel`s. Internal
non-serialized value objects are `@dataclass`.
**Alternatives:** pure dataclasses + manual JSON; msgspec; attrs.
**Reasoning:** The IR is validated, serialized, and JSON-schema-exposed on
every boundary (API, agent patch, plugin). Pydantic v2 does all three with
one source of truth. dataclasses stay for things that never cross a
boundary (config holders, internal results) to avoid Pydantic overhead
where it's pure ceremony. msgspec is faster but smaller ecosystem and less
tooling.
**Revisit if:** Pydantic v2 validation cost dominates extraction. (It
won't — the LLM call dominates by 100x.)

## TD-03 — SQLite + sqlite-vec + FTS5 as the only store

**Choice:** One SQLite file per project. sqlite-vec for embeddings. FTS5
for text. NetworkX in-memory view rebuilt from SQLite.
**Alternatives:** Neo4j (graph DB), Chroma/Qdrant (vector DB), DuckDB,
plain JSON files.
**Reasoning:** Local-first means zero-ops. SQLite is ubiquitous, single-
file, transactional, and has FTS5 + sqlite-vec extensions. A separate
graph DB is operations we don't have; NetworkX gives algorithms for free
and rebuilds cheaply from SQLite for the graph sizes we'll see (10²–10⁴
nodes per document). DuckDB is analytical, not a fit for transactional
graph edits. Plain JSON doesn't query.
**Revisit if:** a single document exceeds ~10⁵ nodes and incremental
graph load becomes necessary. (Design the store API so this is a swap,
not a rewrite.)

## TD-04 — NetworkX as the in-memory graph view

**Choice:** NetworkX `DiGraph` rebuilt from SQLite on load; never
persisted in NetworkX formats.
**Alternatives:** custom graph impl, graph-tool, igraph.
**Reasoning:** NetworkX is pure Python, dependency-light, has every
algorithm we'll need for Phase 4 widgets (shortest path, centrality,
clustering, DAG checks). graph-tool/igraph are faster but C dependencies
and overkill for our node counts. A custom impl is reinvention.
**Revisit if:** graph algorithms become a profiling hotspot.

## TD-05 — Pluggable Provider protocol, three reference implementations

**Choice:** `Provider` protocol with `generate`, `generate_structured`,
`embed`. Implementations: `OllamaProvider`, `MLXProvider`,
`OpenAICompatProvider`.
**Alternatives:** LangChain abstraction, LlamaIndex, hardcoded Ollama.
**Reasoning:** LangChain/LlamaIndex add abstraction layers that hide
provider-specific structured-output quirks exactly where we need control.
A 60-line protocol + three thin impls is clearer and swappable. Hardcoded
Ollama violates the "pluggable" requirement.
**Revisit if:** retrieval-augmented extraction needs chunk routing,
reranking, and tool use — then LlamaIndex's retrievers earn their place.
Until then, YAGNI.

## TD-06 — Monorepo with independently-importable packages

**Choice:** One git repo, `packages/` holds `jarword-core`, `jarword-ingest`,
`jarword-extract`, `jarword-agents`, `jarword-widgets`, `jarword-plugins`.
`server/`, `cli/`, `apps/web/` at root. uv workspaces manage it.
**Alternatives:** single flat package; multi-repo.
**Reasoning:** "Every subsystem independently useful" requires each to be
installable on its own (`pip install jarword-core` should give you the IR
with no server, no UI, no Ollama). A flat package couples them. Multi-repo
adds cross-repo coordination overhead before there's a contributor base.
uv workspaces give monorepo ergonomics with per-package publishability.
**Revisit if:** a package's release cadence diverges enough to justify
splitting it out.

## TD-07 — FastAPI + uvicorn for the local server

**Choice:** FastAPI, single uvicorn process, serves API + built frontend.
**Alternatives:** Flask, Starlette bare, Litestar, a Node server.
**Reasoning:** Async (matches the event bus), typed (Pydantic integration
with our IR), auto OpenAPI (useful for plugin authors), matches the
Python ecosystem. Flask is sync and older. Starlette bare is more code.
Litestar is fine but smaller community. A Node server splits the stack
for no gain.
**Revisit if:** we need streaming extraction results over SSE/websocket
at scale — FastAPI supports it, so no change likely.

## TD-08 — React + TypeScript + Vite + React Flow for the UI

**Choice:** React 18, TypeScript strict, Vite, @xyflow/react (React Flow),
Zustand state, Tailwind CSS.
**Alternatives:** Svelte/SvelteKit, Solid, Vue, D3 custom, Cytoscape.
**Reasoning:** Per user spec. React + TS has the largest agent-training
surface (matters for agent compatibility and contributor onboarding).
React Flow is purpose-built for interactive node graphs with pan/zoom/
edges/custom nodes — exactly the graph pane. Zustand is minimal and
plays well with React Flow's store. Tailwind is fast and low-ceremony.
Svelte/Solid are nicer but smaller ecosystem. D3 custom is a 10x cost.
Cytoscape is graph-specific but less flexible for the document pane.
**Revisit if:** performance on very large graphs forces a canvas/WebGL
renderer — React Flow has a WebGL path, so likely no swap.

## TD-09 — Typer for the CLI

**Choice:** Typer.
**Alternatives:** Click, argparse, rich-click.
**Reasoning:** Typer is typed-Python-friendly (matches user preference),
auto-generates help, built on Click so mature. argparse is more boilerplate.
Click is fine but Typer is more idiomatic for a typed codebase.

## TD-10 — In-process async event bus, not a broker

**Choice:** `asyncio`-based pub/sub with typed Pydantic events, in-process.
**Alternatives:** Redis, Kafka, NATS, a persistent event log.
**Reasoning:** Local-first single-process. A broker is operations we don't
have. Events are ephemeral signals; SQLite is the durable state. Plugins
and agents subscribe via the bus to react without direct wiring.
**Revisit if:** we add multi-process agents or sync — then a real log
becomes necessary.

## TD-11 — GraphPatch as the only mutation path

**Choice:** CogGraphs are immutable; all changes (human edits, agent
actions) are `GraphPatch`es applied to a base version, producing a new
version.
**Alternatives:** in-place mutation with an undo log; CRDT.
**Reasoning:** Patches give diff, undo, audit, and agent verification in
one mechanism. The runtime rejects patches with empty `reason`/
`verification` or nodes lacking provenance — this is the *unavoidable*
enforcement of "no autonomous chaos" (lesson: `rules_must_be_unavoidable`).
CRDT is for sync, which we're not doing yet.
**Revisit if:** sync/collaboration arrives — then patches become CRDT
ops and the model extends naturally.

## TD-12 — Start with .txt and .md only; PDF/DOCX are lossy add-ons

**Choice:** MVP parsers: `.txt`, `.md`. PDF via pypdf, DOCX via
python-docx added next, both marked `lossy=True` in document metadata.
**Alternatives:** build all four parsers in Phase 2; use pdfplumber/Unstructured.
**Reasoning:** PDF/DOCX parsing is a tar pit (layout, tables, figures,
scans). Spending Phase 2 budget on parsers starves the IR. .txt/.md cover
the thesis (paste text → explore). pypdf/python-docx are lightweight;
their output is structurally lossy and we say so. Unstructured is heavy
and cloud-leaning.
**Revisit if:** a real user's primary input is PDFs and lossy extraction
hurts — then invest in pdfplumber + table extraction as a dedicated
package (`jarword-ingest-pdf`).

## TD-13 — No LangChain/LlamaIndex in the core

**Choice:** Direct provider calls + a thin extractor.
**Alternatives:** LangChain graphs, LlamaIndex knowledge graphs.
**Reasoning:** Their abstractions hide provider-specific structured-output
behavior exactly where we need control, and their graph extractors don't
emit our provenance-bearing IR. A 200-line extractor with a versioned
prompt is clearer, testable, and model-agnostic. We may borrow LlamaIndex
retrievers *only* if RAG complexity demands it later.
**Revisit if:** multi-document retrieval, reranking, and tool-using
extraction become core — then earn the dependency.

## TD-14 — License: MIT

**Choice:** MIT.
**Alternatives:** Apache-2.0, AGPL, proprietary.
**Reasoning:** Ecosystem goal wants permissive adoption. MIT is the
simplest, most familiar, plugin-friendly. Apache-2.0 is safer for patent
grant concerns but more legal surface; revisit if a contributor base
raises it. AGPL discourages enterprise adoption contrary to the ecosystem
goal.

## TD-15 — Config via pydantic-settings + TOML, env override

**Choice:** `pydantic-settings` reading `~/.config/jarword/config.toml` and
`<project>/.jarword.toml`, with env var override (`JARVIS_*`).
**Alternatives:** YAML, JSON, dynaconf.
**Reasoning:** Typed config matches the codebase. TOML is the Python
ecosystem default (pyproject). Env override is essential for CI and for
swapping providers without editing files. YAML is fine but another
dependency; JSON has no comments.

## Assumptions stated (so they can be challenged)

1. **Single-user, local.** No multi-tenant, no sync in MVP.
2. **Ollama is the default local provider** because it's already installed
   on this machine and is cross-platform (Ubuntu + macOS). MLX is a
   macOS-only fast path.
3. **Python 3.11+** is available via uv on both targets.
4. **The extraction prompt is versioned** (`prompt_id`) so prompt changes
   are auditable alongside model changes.
5. **Node deduplication by (label, kind) with confidence fusion** is the
   MVP merge strategy. Smarter entity resolution is a later problem.
