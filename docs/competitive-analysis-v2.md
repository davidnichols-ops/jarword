# Jarword — Competitive Analysis v2

> Where we beat the top 10, where we need work, and the white space we occupy.

## The synthesis matrix

| Tool | Dominates | Where We Beat Them | Where We Need Work | Kill Risk | Strategy |
|------|-----------|-------------------|-------------------|-----------|----------|
| **Google Workspace** | Real-time collaboration, ubiquity | Local-first, privacy, graph IR, living cells | Collaboration, mobile, enterprise | High | Compete on privacy + understanding |
| **Microsoft 365 + Copilot** | Enterprise, agentic AI | Local-first, open formats, graph IR | Agent sophistication, formula ecosystem | Medium-High | Compete on local-first + openness |
| **Notion** | All-in-one workspace, databases | Performance, privacy, graph, living cells | Database maturity, view variety, templates | Medium | Compete on performance + understanding |
| **Obsidian** | Local-first notes, plugins | Integrated AI, living cells, graph performance | Plugin ecosystem, maturity, canvas | Low-Medium | Integrate (Markdown compat, plugin protocol) |
| **LaTeX** | Publication typesetting, math | WYSIWYG, living cells, graph, instant feedback | Math typesetting, journal templates, BibTeX | Low | Integrate (LaTeX export/import) |
| **Jupyter** | Code execution, data science | Document-first, graph, version control | Kernel support, visualization ecosystem | Low | Integrate (Jupyter kernel in cells) |
| **Airtable** | Relational DB, no-code apps | Local-first, graph, cost | Relational maturity, automations | Medium | Compete on local-first + understanding |
| **Roam/Logseq** | Bi-directional linking, block refs | Living cells, document editing, AI | Outliner maturity, block refs | Low-Medium | Learn (block-level granularity) |
| **Zotero/Mendeley** | Citation management, 10K+ styles | Integrated writing, living citations, graph | Citation styles, PDF annotation, DB integration | Low | Integrate (Zotero API) |
| **Wolfram Mathematica** | Symbolic math, 5K+ functions | Open, affordable, graph, collaboration | Math computing, function library | Low | Segment (general vs specialized) |

## Where we beat every single tool

### 1. Graph as source of truth (unique to Jarword)

No other tool has a cognitive graph as the primary data structure with documents as projections. Every other tool starts with the document and bolts structure on after. This inversion is our core differentiator and it's architecturally impossible to retrofit into existing tools.

- Google Docs: Document is primary, no graph
- Notion: Database is primary, no graph
- Obsidian: Notes are primary, graph is derived from links
- Jupyter: Cells are primary, no graph
- LaTeX: Source file is primary, no graph

### 2. Provenance on every node and edge (unique to Jarword)

Every piece of information in Jarword traces back to its source. You can click any graph node and see the exact sentence it came from. No other tool does this at the structural level.

- Google Docs: Track changes, but no structural provenance
- Notion: No provenance
- Obsidian: Links, but no provenance on the link itself
- Zotero: Citation provenance, but only for references, not for claims

### 3. Epistemic states (unique to Jarword)

Every node knows whether it's observed, inferred, hypothesized, superseded, or retracted. The graph tracks the evolution of understanding over time. No other tool has this.

- All 10 tools: Binary (exists or doesn't exist). No epistemic tracking.

### 4. Round-trip editing (unique to Jarword)

Edit the graph → documents update. Edit a document → graph updates. Switch templates → same graph, different projection. This round-trip is impossible in tools where the document IS the data.

### 5. Local-first with optional cloud LLM (shared with few)

Obsidian and Logseq are local-first. But they don't have integrated LLM support. Jarword combines local-first storage with local-first LLMs (Ollama, MLX) and optional cloud models.

## Where we need additional assets

### 1. Rich-text editing (we said we wouldn't build one — we were wrong)

The round-trip requires a rich-text editor. We need ProseMirror or TipTap. This is a significant engineering effort but necessary for the Document Surface.

**Asset needed:** ProseMirror/TipTap integration with graph sync

### 2. Math rendering

LaTeX and Obsidian both have mature math rendering. We need KaTeX (proven, fast, standard).

**Asset needed:** KaTeX integration in document and grid surfaces

### 3. Citation database integration

Zotero has 10,000+ citation styles and connections to every academic database. We need API clients for CrossRef, arXiv, Semantic Scholar, and optionally Zotero's Translation Server.

**Asset needed:** Citation API clients, CSL style support

### 4. Code execution (optional, Phase 5+)

Jupyter's kernel architecture is mature. If we want cells that execute code, we need Jupyter kernel integration.

**Asset needed:** Jupyter kernel protocol client (optional, not in MVP)

### 5. Collaboration (deferred)

Real-time collaboration requires operational transforms or CRDTs. This is a hard problem that we explicitly defer.

**Asset needed:** Yjs or Automerge integration (Phase 7+)

### 6. Mobile (deferred)

Mobile apps require a different UI framework. We defer this.

**Asset needed:** React Native or native apps (Phase 7+)

## The white space map

```
                    Creation-focused
                          |
          Google Docs     |     LaTeX
          Notion          |     Wolfram
          Airtable        |     Jupyter
                          |
  Cloud ------------------+------------------ Local
                          |
          Mem.ai          |     Obsidian
          Roam            |     Logseq
                          |     Jarword
                          |
                    Understanding-focused
```

Jarword occupies the bottom-right quadrant: **local-first + understanding-focused**. No other tool lives there.

Obsidian is local-first but creation-focused (you create notes, the graph is derived). Roam is understanding-focused but cloud-only. Notion is creation-focused and cloud-only.

The white space is real. The question is whether enough users want to live there.

## The 3 capabilities no current tool has

### 1. Semantic cell execution

Cells that understand their semantic context, can explain themselves, and participate in AI reasoning. Current tools either execute code (Jupyter, Wolfram) or have AI (Notion, Google), but don't combine them.

**Jarword:** Grid cells can be `=LLM("Summarize this node")` or `=DEPENDS_ON()` — they're both computational and semantic.

### 2. Living knowledge graph with temporal awareness

A knowledge graph that tracks how relationships evolve over time. Cells show their history, relationships have provenance, the graph answers "how did we get here?"

**Jarword:** Temporal indexing, epistemic states, parent_id chain, graph diff — all already built.

### 3. Round-trip graph↔document editing

Edit the graph, the document updates. Edit the document, the graph updates. Switch templates, the same graph reorganizes.

**Jarword:** The GraphPatch system + Document Surface projection makes this possible. No other tool has the IR to support it.

## Integration vs competition strategy

### Integrate with (don't compete against):
- **Obsidian**: Markdown compatibility, plugin protocol inspiration
- **LaTeX**: Export pipeline, BibTeX import
- **Jupyter**: Optional kernel integration for code cells
- **Zotero**: API integration for citation management
- **Ollama/MLX**: Local LLM providers (already integrated)

### Compete with (differentiate against):
- **Google Workspace**: Privacy, local-first, understanding
- **Microsoft 365**: Openness, local-first, affordability
- **Notion**: Performance, privacy, graph IR
- **Airtable**: Local-first, graph, understanding

### Learn from (adopt patterns):
- **Roam/Logseq**: Block-level granularity, bi-directional linking
- **Wolfram**: Computational document structure
- **Obsidian**: Plugin ecosystem design

## The honest competitive assessment

**Can Jarword win?** Yes, in the niche of technical researchers and engineers who need to understand dense documents. No, in the mass market of "people who just need to write a document."

**Can incumbents kill Jarword?** Only if they rebuild their architecture around a graph IR. That's a 2-3 year rewrite for any of them. The GraphPatch + provenance + epistemic states + temporal indexing combination is 36 iterations of work that can't be bolted on.

**The real risk:** Not incumbents — it's scope creep and shipping speed. The phased roadmap addresses this.
