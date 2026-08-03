# Jarvis Word — System Architecture

## The one decision that matters most

**The product is the intermediate representation, not the UI.**

Jarvis Word's platform is a serializable, provenance-bearing, editable,
versioned, model-attributed cognitive graph — the **CogGraph**. Every other
subsystem (visualization, widgets, agents, plugins, the puzzle system) is a
*consumer* or *producer* of CogGraphs. If the IR is right, the ecosystem is
additive. If it's wrong, no amount of UI polish recovers it.

This document defines the IR contract and how everything else hangs off it.

## CogGraph — the cognitive intermediate representation

A CogGraph is the structured understanding extracted from one or more
source documents. It is the single source of truth for "what this text
means" inside Jarvis Word.

### Required properties (non-negotiable)

| Property | Why it matters |
|---|---|
| **Serializable** (JSON + SQLite) | Any consumer — UI, agent, plugin, CLI — reads the same shape. No in-memory-only objects. |
| **Provenance-bearing** | Every node/edge records the exact source span that produced it. Without this, extraction is unverifiable and edits are meaningless. |
| **Editable** | Users fix wrong extractions; edits are tracked separately from extractions so re-extraction doesn't clobber human corrections. |
| **Versioned** | CogGraphs are immutable snapshots; edits produce new versions. Agents emit `GraphPatch`es against a base version. Enables diff, undo, audit. |
| **Model-attributed** | Each extraction records which model + prompt produced it. Different models yield different graphs; users must be able to compare and audit. |
| **Confidence-scored** | Nodes/edges carry a confidence in [0,1]. The UI renders low-confidence items distinctly. Never present auto-extraction as ground truth. |
| **Queryable without full load** | Large documents produce large graphs. SQLite-backed storage means query-by-predicate without hydrating everything. |

### Core schema (Pydantic v2)

```python
class Provenance(BaseModel):
    document_id: str
    chunk_id: str
    char_start: int
    char_end: int
    snippet: str  # the exact text span, stored for fast UI highlight

class Node(BaseModel):
    id: str
    label: str
    kind: NodeKind  # concept | claim | entity | system | metric | ...
    provenance: list[Provenance]  # a node may be supported by multiple spans
    confidence: float
    attributes: dict[str, Any] = {}  # widget-specific payload

class Edge(BaseModel):
    id: str
    src: str  # node id
    dst: str  # node id
    kind: EdgeKind  # depends_on | implements | causes | requires | contradicts | supports | ...
    provenance: list[Provenance]
    confidence: float
    attributes: dict[str, Any] = {}

class ExtractionMeta(BaseModel):
    model: str          # "ollama:llama3.1:8b", "mlx:qwen2.5-7b", "openai:gpt-4o"
    prompt_id: str      # versioned prompt fingerprint
    extracted_at: str   # ISO8601
    provider: str       # "ollama" | "mlx" | "openai-compat"

class CogGraph(BaseModel):
    id: str
    project_id: str
    document_ids: list[str]
    nodes: list[Node]
    edges: list[Edge]
    meta: ExtractionMeta
    parent_id: str | None  # previous version this derives from
    created_at: str
```

### GraphPatch — how agents and edits change a graph

Agents and human edits never mutate a CogGraph in place. They produce a
`GraphPatch` against a base version:

```python
class GraphPatch(BaseModel):
    base_id: str            # CogGraph this patches
    author: str             # agent id or "user"
    reason: str             # WHY — required, non-empty
    intent: str             # WHAT the author intended
    add_nodes: list[Node]
    add_edges: list[Edge]
    remove_node_ids: list[str]
    remove_edge_ids: list[str]
    update_nodes: list[Node]  # full replacement by id
    verification: str       # how the author verified this is sound
```

Applying a patch yields a new CogGraph with `parent_id = base_id`. This
gives us: undo (revert to parent), diff (patch log), audit (who/why/when),
and agent safety (a patch with empty `reason` or `verification` is rejected
by the runtime — this is the concrete form of "no autonomous chaos").

### Persistence

- **SQLite** is the canonical store. One file per project
  (`<project>.jarvis/db.sqlite`).
- **NetworkX** is the in-memory analytical view, rebuilt from SQLite on
  load. We do not persist to NetworkX formats.
- **sqlite-vec** for node/edge label embeddings (semantic search).
- **SQLite FTS5** for full-text search over snippets and labels.

This avoids a separate vector DB process and a separate graph DB. One file,
zero ops, fully local.

## Subsystem map

```
                ┌─────────────────────────────────────────────┐
                │                  CogGraph IR                 │
                │   (Pydantic models + SQLite + NetworkX)      │
                └───────────────▲───────────────▲──────────────┘
                                │               │
            produce ┌───────────┴────┐  ┌───────┴──────────┐ produce
                    │  Extraction     │  │  Agents           │
                    │  (LLM → graph)  │  │  (GraphPatch)     │
                    └─────────▲───────┘  └────────▲──────────┘
                              │                   │
                    ┌─────────┴───────┐  ┌────────┴──────────┐
                    │  Ingestion       │  │  Plugin protocol   │
                    │  (txt/md/pdf/dx) │  │  (entry points)    │
                    └─────────▲───────┘  └────────▲──────────┘
                              │                   │
                              │            ┌──────┴──────────┐
                    ┌─────────┴───────┐    │  Cognitive        │
                    │  Project / Store │    │  Widgets          │
                    │  + Event Bus     │    │  (graph, puzzle,  │
                    └─────────▲───────┘    │   decision, ...)  │
                              │            └──────▲────────────┘
                              │                   │ consume
                    ┌─────────┴───────────────────┴──────────┐
                    │  Server (FastAPI) + CLI (Typer)          │
                    └─────────▲───────────────────────────────┘
                              │
                    ┌─────────┴──────────────────────────────┐
                    │  Web UI (React + React Flow)            │
                    │  document pane ◀──▶ graph pane          │
                    └─────────────────────────────────────────┘
```

### Data flow for "paste text → explore"

1. **Ingest**: parser reads `.txt`/`.md`, splits into chunks, each chunk
   records `(char_start, char_end)`. Produces a `Document` with chunks.
2. **Extract**: for each chunk (or batched), the extractor calls a pluggable
   `Provider.generate_structured()` with a versioned prompt. The provider
   returns JSON validated against the CogGraph schema. Provenance is
   attached from the chunk spans.
3. **Merge**: per-chunk graphs are merged into one CogGraph (node
   deduplication by label+kind with confidence fusion).
4. **Persist**: CogGraph + Document stored in SQLite.
5. **Serve**: FastAPI exposes the graph as JSON; React Flow renders it.
6. **Explore**: user clicks a node → server returns provenance spans → UI
   highlights them in the document pane.
7. **Query**: user asks "what depends on X?" → query layer walks the
   NetworkX view → returns a subgraph JSON.
8. **Extend (later)**: an agent produces a `GraphPatch` → runtime validates
   `reason`/`verification` non-empty + provenance present → applies patch →
   new CogGraph version → UI diffs.

## Event bus

In-process, typed, async. No Redis, no Kafka. Local-first.

```python
class Event(BaseModel):
    kind: str          # "document.ingested", "graph.extracted", "patch.applied", ...
    payload: dict
    at: str            # ISO8601
    correlation_id: str

class EventBus:
    async def publish(self, event: Event) -> None: ...
    def subscribe(self, kind: str, handler: Callable) -> None: ...
```

The bus is the seam plugins and agents use to react to the system without
being wired in directly. It is **not** a durability layer — events are
ephemeral; the SQLite store is durable state.

## Plugin protocol

Plugins are Python entry points, not a marketplace. A plugin declares which
event kinds it subscribes to and which widget(s) it contributes.

```toml
# in a plugin's pyproject.toml
[project.entry-points."jarvis.plugins"]
research = "jarvis_research.plugin:ResearchPlugin"
```

```python
class Plugin(Protocol):
    name: str
    def events(self) -> list[str]: ...            # subscribed event kinds
    async def handle(self, event: Event, ctx: Context) -> None: ...
    def widgets(self) -> list[WidgetSpec]: ...    # optional UI contributions
```

No store. No signing (yet). Just a protocol and an entry-point registry.
A marketplace is a later ecosystem question, not an architecture question.

## Agent system (Phase 5, designed now)

Agents are constrained `GraphPatch` producers. The runtime enforces:

- **intent**: declared in the patch
- **reason**: declared in the patch, non-empty
- **output**: the patch itself (structured, inspectable)
- **verification**: declared in the patch, non-empty; the runtime
  additionally checks every added node/edge has provenance

An agent that emits a patch with empty `reason` or `verification`, or that
adds nodes with no provenance, is **rejected** by the runtime. This is the
concrete, unavoidable form of "no autonomous chaos" — it is enforced in the
patch-apply code path, not in a guideline document. (See lesson:
`rules_must_be_unavoidable`.)

The first agent is the **Extractor**, which already exists implicitly in
Phase 2. The fleet (Research, Architecture, Visualization, Critic, Teacher)
emerges later as specialized patch producers; they share one protocol.

## Local AI integration

```python
class Provider(Protocol):
    name: str
    def generate(self, prompt: str, **kw) -> str: ...
    def generate_structured(self, prompt: str, schema: type[BaseModel], **kw) -> BaseModel: ...
    def embed(self, texts: list[str]) -> list[list[float]]: ...
```

Implementations:
- `OllamaProvider` — HTTP to localhost:11434, supports `format=json`.
- `MLXProvider` — mlx-lm, Apple Silicon only.
- `OpenAICompatProvider` — any OpenAI-compatible endpoint (local or remote).

The extractor depends on `Provider`, never on a concrete implementation.
Models are swappable per project config. Extraction meta records which
provider+model produced what, so users can audit variance.

## Process boundaries

| Component | Process | Why |
|---|---|---|
| Core, ingest, extract, agents, plugins | In-process (Python) | Same trust domain; no IPC overhead; local-first. |
| Server | One process (uvicorn) | Serves API + static frontend. |
| Web UI | Browser (served by server) | Standard. |
| Ollama/MLX | Separate process (already running) | The only external dependency; swappable. |

No microservices. No containers required. One Python process + one browser
tab + optionally one Ollama daemon.

## What this architecture deliberately avoids

- **No CRDT / sync layer.** Single-user local. Sync is a future problem
  with a future design.
- **No separate graph database.** SQLite + NetworkX. Neo4j is operations
  we don't have.
- **No separate vector database.** sqlite-vec. Chroma/Qdrant are processes
  we don't need.
- **No rich-text editor.** The document pane renders source formats
  read-only with annotation overlays.
- **No auth.** Single-user local. No accounts, no tokens, no RBAC.
- **No microservices.** One process. Local-first means local-simple.
