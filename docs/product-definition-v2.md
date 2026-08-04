# Jarword — Product Definition v2

> The graph is the source of truth.
> Every document, spreadsheet, and presentation is a projection.
> You don't write documents — you organize understanding, and the writing follows.

## The inversion

Every existing tool starts with the document. You write, then maybe extract structure. Jarword inverts this: **the cognitive graph is the source of truth, and every surface (document, spreadsheet, presentation, outline) is a projection of that graph.**

Edit the graph → all projections update. Edit a projection → the graph updates via GraphPatch. This round-trip is the thing no other tool can do, because they all built the document first and bolted structure on after.

## The five surfaces

### 1. Graph Surface (the source of truth)

The CogGraph — typed nodes (16 kinds), typed edges (18 kinds), provenance on every node and edge, epistemic states, confidence scores, temporal versioning. This already exists and is the strongest part of the architecture.

**What's already built:**
- NodeKind (concept, claim, entity, system, component, metric, method, tool, risk, decision, question, evidence, assumption, tradeoff, topic, other)
- EdgeKind (depends_on, implements, causes, requires, contradicts, supports, relates_to, part_of, derives_from, produces, enables, hinders, alternative_to, precedes, evaluates, answers, assumes)
- EpistemicState (observed, inferred, hypothesized, superseded, retracted)
- GraphPatch mutation system (requires author, intent, reason, verification, provenance)
- SQLite + FTS5 + NetworkX
- Temporal indexing, reasoning engine, belief revision, explanation system

**What needs to be added:**
- LLM-based extraction (the deterministic extractor is the baseline; LLM extraction is the upgrade)
- Semantic embeddings (sqlite-vec) for similarity search
- Graph edits from projection surfaces (when you edit a document, it generates a GraphPatch)
- Undo/redo (the parent_id chain exists; the UI doesn't expose it yet)

### 2. Document Surface (projection: graph → prose)

A rich-text editor that renders and edits a projection of the graph. Not a from-scratch editor — a **graph-driven editor** where:

- Each paragraph is backed by one or more graph nodes
- Editing text updates the corresponding node's content via GraphPatch
- Adding a heading creates a concept/topic node
- Adding a list item creates entity/method nodes
- The document structure mirrors the graph structure (sections = subgraphs)
- Provenance highlights show which graph nodes back each paragraph

**Templates** (the user's "switchable template formats"):
- **Academic paper**: Abstract, Introduction, Methods, Results, Discussion, References
- **Technical spec**: Overview, Architecture, Components, Dependencies, Risks, Decisions
- **Learning notes**: Concepts, Definitions, Examples, Questions, Evidence
- **Blog post**: Hook, Context, Argument, Evidence, Conclusion
- **Blank**: Free-form, graph grows as you write

Template switching reorganizes the SAME graph nodes into a different document structure. The graph doesn't change — the projection does. This is not "auto-detection" (the adversarial review correctly killed that). It's **manual selection with LLM-assisted reorganization**. You pick a template, the LLM proposes how to reorganize the existing graph nodes into that structure, you approve.

**What needs to be built:**
- ProseMirror or TipTap editor (we said we wouldn't build one — we were wrong; the round-trip requires it)
- Template system (5 built-in templates, extensible)
- Graph↔prose bidirectional sync
- LaTeX math rendering (KaTeX — proven, fast, standard)
- Export to Markdown, LaTeX, PDF, DOCX

### 3. Grid Surface (projection: graph → table)

The "living cells" concept — but honestly scoped. This is NOT an Excel competitor. This is a **graph-backed table** where:

- Each row is a graph node (or a query result)
- Each column is a node attribute, edge relationship, or computed value
- Cells can be: text, number, formula, LLM prompt, or graph query
- `=LLM("Summarize this node")` — the cell calls the LLM with the node's content as context
- `=DEPENDS_ON()` — the cell shows all nodes this node depends on
- `=EVIDENCE()` — the cell shows all evidence nodes connected to this node
- `=CONFIDENCE()` — the cell shows the confidence score
- Editing a cell updates the underlying graph node via GraphPatch

**Use cases:**
- "Show me all tools and their dependencies in a table" → query result as grid
- "Compare three architectures side by side" → three subgraphs as columns
- "Track decisions and their tradeoffs" → decision nodes with tradeoff edges
- Your dad's Excel scenario: a simple table where each row is an entity, columns are attributes, and cells can call the LLM for analysis

**What needs to be built:**
- Grid data model (rows = node references, columns = attribute/formula definitions)
- Formula engine (basic: arithmetic, string; advanced: LLM prompts, graph queries)
- Grid UI component (React, virtualized for large datasets)
- Grid↔graph sync (cell edits → GraphPatch)

### 4. Canvas Surface (projection: graph → spatial)

A spatial canvas (like Obsidian Canvas, Heptabase, tldraw) where:

- Graph nodes are draggable cards
- Edges are visible connections
- Users can arrange nodes spatially to show relationships
- Multiple canvases can exist per project (different views of the same graph)
- The canvas is a VIEW of the graph, not a separate data structure

**What needs to be built:**
- Canvas UI (React Flow already used for graph pane; extend for free-form arrangement)
- Canvas state persistence (which nodes are where on which canvas)
- Canvas sharing/export (as image, as interactive HTML)

### 5. Chat Surface (the LLM controller)

The user's "LLM controller that lets you choose how and where data appears." This is a chat interface where:

- You talk to the LLM about your graph
- "Reorganize this into an academic paper template" → LLM proposes GraphPatch
- "Find all contradictions" → LLM runs contradiction detection, shows results
- "Add citations for this claim" → LLM searches (via tool use) and proposes GraphPatch
- "Explain why this node exists" → LLM uses explanation engine
- "Generate a spreadsheet of all tools and their dependencies" → LLM creates a grid view
- The chat can manipulate ANY surface: graph, document, grid, canvas

**What needs to be built:**
- Chat UI (message list, input, streaming responses)
- Tool-use protocol (LLM can call: query_graph, apply_patch, create_view, search_web, retrieve_citation)
- Context injection (current graph state, selected nodes, active surface)
- Streaming responses with patch proposals (user approves before applying)

## The cross-cutting features

### Auto citation retrieval

**Adversarial finding:** 10-20% error rate is unacceptable. **Fix:** Human-in-the-loop.

Citations are graph nodes (kind=evidence) with provenance. The citation retrieval pipeline:

1. LLM identifies claims that need citations (claim nodes with no evidence edges)
2. For each claim, LLM generates search queries
3. Search CrossRef, arXiv, Semantic Scholar APIs (deterministic, not LLM)
4. LLM ranks results by relevance to the claim
5. **User approves** each citation before it's added to the graph
6. Approved citations become evidence nodes with provenance to the source

**Honest quality tier:** "AI-suggested citations, human-verified. We never auto-insert citations without your approval."

**What needs to be built:**
- Citation search service (CrossRef, arXiv, Semantic Scholar API clients)
- Citation suggestion UI (claim → suggested sources → approve/reject)
- Citation node creation (evidence nodes with source provenance)
- Bibliography export (BibTeX, CSL-JSON, formatted references)

### Context-aware spell/grammar check

**Adversarial finding:** Local LLMs make more errors. **Fix:** Use the graph as context.

The spell checker uses the cognitive graph as its dictionary:

1. Every node label in the graph is a known term (won't be flagged)
2. Every entity node is a known proper noun
3. Technical terms from the document's domain are recognized
4. Standard grammar checking (via language-tool or similar) for general errors
5. LLM-based style suggestions ("this claim could be more precise")

**Honest quality tier:** "Graph-aware spell check. Knows your terminology. Standard grammar. Optional LLM style suggestions."

**What needs to be built:**
- Graph-aware dictionary (extract all node labels, entity names)
- Spell check integration (languagetool-python or pyspellchecker)
- UI for spell check suggestions (inline highlights, accept/reject)
- Optional LLM style checker (uses provider, off by default)

### Template system

**Adversarial finding:** Auto-detection is wrong 20% of the time. **Fix:** Manual selection with LLM-assisted reorganization.

Templates define:
- Document structure (sections, ordering)
- Node kind → section mapping (concepts go in Introduction, evidence goes in References)
- Style (academic, technical, casual)
- Export format (Markdown, LaTeX, PDF)

When you switch templates:
1. LLM analyzes current graph structure
2. LLM proposes how to reorganize nodes into the new template's sections
3. User reviews and approves
4. GraphPatch reorganizes the document projection
5. The graph itself doesn't change — only the projection

**What needs to be built:**
- Template data model (structure, mapping, style, format)
- 5 built-in templates (academic, technical, learning, blog, blank)
- Template switching UI (select template → preview reorganization → approve)
- LLM-assisted reorganization (graph → template structure proposal)

### Export system

Every surface can export:
- **Graph**: JSON, GraphML, Mermaid diagram, image
- **Document**: Markdown, LaTeX, PDF, DOCX, HTML
- **Grid**: CSV, Excel, JSON
- **Canvas**: PNG, SVG, interactive HTML
- **Chat**: Markdown transcript

**What needs to be built:**
- Export service (format converters)
- Export UI (per-surface export buttons)
- LaTeX export (graph → LaTeX document with proper math rendering)
- PDF export (via LaTeX or via browser print)

## The agent system

**Adversarial finding:** No agents exist. **Fix:** Build 4 agents, all emitting GraphPatch.

Agents are LLM-powered graph patchers. Each agent has a specific role:

1. **Critic Agent**: Reviews the graph for contradictions, missing evidence, low-confidence claims. Proposes patches to fix issues.
2. **Research Agent**: Searches for related work, citations, supporting evidence. Proposes patches to add evidence nodes.
3. **Architecture Agent**: Analyzes dependency structure, identifies bottlenecks, suggests improvements. Proposes patches to add analysis nodes.
4. **Teacher Agent**: Generates explanations, summaries, learning materials from the graph. Proposes patches to add explanation nodes.

All agents:
- Use the Provider protocol (Ollama, MLX, OpenAI-compatible)
- Emit GraphPatch (validated, audited, reversible)
- Run on-demand or in the cognitive cycle
- Show their reasoning before proposing patches
- Require user approval for patches (human-in-the-loop)

**What needs to be built:**
- Agent base class (extends Provider, emits GraphPatch)
- 4 agent implementations
- Agent UI (run agent, see reasoning, approve/reject patches)
- Agent integration with cognitive cycle

## The plugin system

**Adversarial finding:** No plugins exist. **Fix:** Protocol-based, like VS Code extensions.

Plugins can:
- Register new node kinds and edge kinds
- Register new widgets
- Register new agents
- Register new templates
- Register new export formats
- Hook into the ingestion pipeline (custom parsers/extractors)

**What needs to be built:**
- Plugin protocol (Python entry points)
- Plugin registry (discover, load, configure)
- Plugin API (register kinds, widgets, agents, templates)
- Plugin marketplace (local directory, not a cloud store)

## The progressive disclosure principle

**Adversarial finding:** Cognitive science terminology is too complex. **Fix:** Hide it.

| User level | What they see | What's hidden |
|-----------|---------------|---------------|
| **Beginner** | Paste document → see graph → click node → jump to text | Epistemic states, patches, reasoning, temporal |
| **Intermediate** | Templates, grid views, chat controller, citations | Patch internals, temporal indexing |
| **Advanced** | Everything: agents, cognitive cycle, temporal diff, explanation engine | Nothing |

The first-time experience is: paste a document, see the concept map, click a node, read the source. That's it. The complexity is there for power users, but it never blocks the beginner.

## The honest quality tiers

| Capability | Local (Ollama 7B-14B) | Local (MLX 30B+) | Cloud (GPT-4/Claude) |
|-----------|----------------------|-------------------|---------------------|
| Graph extraction | 90% of frontier | 95% of frontier | 100% (baseline) |
| Citation retrieval | N/A (needs web search) | N/A (needs web search) | 80-90% (human verify) |
| Spell/grammar check | Basic patterns | Good | Best |
| Style suggestions | Off by default | Optional | Best |
| Agent reasoning | Basic | Good | Best |
| Template reorganization | Basic | Good | Best |

**The promise:** "Works offline with local models. Better with cloud models. You choose."

## What we are NOT competing with

- **Excel** — we're not a spreadsheet. We're a graph-backed table view. Excel wins at pure calculation. We win at semantic relationships.
- **Google Docs** — we're not a collaborative word processor. We're a cognitive environment that can project to documents.
- **LaTeX** — we're not a typesetting engine. We export to LaTeX for publication.
- **Zotero** — we're not a reference manager. We integrate with Zotero via API.
- **Obsidian** — we're not a note-taking app. We're an understanding environment that can project to notes.

## The wedge

**"Paste a technical paper. See the concept map. Click a node. Jump to the exact sentence that introduced it. Ask 'what does X depend on?' and get a subgraph. Switch to a grid view and see all tools and their dependencies in a table. Ask the LLM to find citations for unsupported claims. Export to LaTeX."**

That sequence is impossible in any existing tool. That's the product.
