# Jarvis Word — Vision

> Existing tools optimize information **creation**.
> Google Docs optimizes writing. Excel optimizes numbers. Canva optimizes
> visuals. Notion optimizes organization.
> **Jarvis Word optimizes understanding.**

## The thesis in one sentence

A document is a projection of a higher-dimensional cognitive structure — a
graph of concepts, claims, evidence, and dependencies. Reading is one
traversal of that structure. Jarvis Word makes the structure first-class:
editable, queryable, and agent-extensible, all locally.

## What changes for the user

Today you read linearly. You scroll a 40-page paper, hold the dependency
graph in your head, and lose it when you close the tab. Jarvis Word externalizes
that graph. You don't read a document — you **explore** it:

- See the concept map before you read a word.
- Click a node, jump to the exact span that introduced it.
- Ask "what does X depend on?" and get a subgraph, not a paragraph.
- Watch an agent extend the graph with related work you didn't paste.
- Drag a node, restructure understanding, regenerate the prose.

The unit of work stops being "a document" and becomes "a cognitive
environment" — a living, queryable model of what the text *means*.

## Why now

Three things that never coexisted cheap-and-local before 2025-2026:

1. **Local LLMs** (Ollama, MLX) extract structured graphs from prose on
   consumer hardware, no API key, no cloud.
2. **Interactive graph UIs** (React Flow / @xyflow) make pan/zoom/edit
   trivial in a browser.
3. **Local vector + full-text search** (sqlite-vec, SQLite FTS5) fit in a
   single file with zero ops.

Before this, automatic graph extraction meant a cloud API and a graph
database. Now it means a laptop.

## What Jarvis Word is NOT

- Not a note-taking app. It ingests existing documents; it doesn't replace
  your editor.
- Not a rich-text editor. The document pane renders source formats
  read-only with annotations overlaid. Building a ProseMirror competitor is
  a 6-month tar pit and Notion/Obsidian already won it.
- Not a knowledge graph database. It uses one internally, but the user
  never writes Cypher.
- Not a cloud product. Local-first is a hard constraint, not a fallback.
  No mandatory network dependency. No account. No sync (yet).
- Not an autonomous agent swarm. Agents produce structured graph patches
  under verification, not freeform actions.

## The wedge against incumbents

| Capability | Obsidian | Notion AI | Khoj | SciSpace | **Jarvis Word** |
|---|---|---|---|---|---|
| Local-first | yes | no | yes | no | **yes** |
| Auto-extraction from prose | no | partial | partial | papers only | **yes (any text)** |
| Editable cognitive IR | partial | no | no | no | **yes** |
| Composable cognitive widgets | no | no | no | no | **yes** |
| Agents as graph patchers | no | no | no | no | **yes** |
| Cognitive measurement | no | no | no | no | **yes (puzzle)** |

Nobody combines all six. That combination is the product.

## The long game (10-year horizon)

The IR is the platform. If we get it right:

- **Plugins** install cognitive environments (research, coding, education,
  life-os) the way VS Code installs language support — each one a producer
  and consumer of the same graph protocol.
- **Agents** become a commodity layer: any agent that emits a valid
  `GraphPatch` can extend any document's understanding.
- **The puzzle system** becomes a longitudinal cognitive profile: it
  measures how *your* understanding changes over time, not just how well
  you scored once.
- **The round-trip** (graph → prose) becomes the thing nobody else can do:
  edit understanding directly, let the writing follow.

The limitation that prevents this becoming a 10-year platform is **IR
fragility**: if the cognitive graph can't be versioned, diffed, patched,
attributed, and trusted, none of the ecosystem layers hold. So the IR is
where we spend our architectural budget first.

## Success criteria for the MVP

A user pastes a technical paper as `.txt`. Within one local command they
get:

1. A rendered document on the left.
2. An interactive concept/dependency graph on the right.
3. Clicking a graph node highlights the source span that produced it.
4. A query ("what depends on YOLO11?") returns a subgraph.
5. All of it runs offline with a local Ollama model. No cloud. No account.

If that works, the thesis works. Everything else is scale and surface area.
