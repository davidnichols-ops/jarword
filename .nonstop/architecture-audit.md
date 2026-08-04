# Wordis Architecture Audit — 2026-08-04

## Current State: 42/42 features passing (100%)

## Architecture Overview

### Backend (Python)
- **4 packages**: wordis-core, wordis-ingest, wordis-gauntlet, wordis-widgets
- **1 FastAPI server**: 72 endpoints across app.py, gdrive_api.py, jobs.py
- **32 core modules** in wordis-core covering: agents, belief, benchmarks, chat,
  citations, collaboration, deterministic_providers, doc_sync, embeddings,
  explanation, exporters, file_parsers, formula, gdrive, graph_operations,
  grid_sync, jupyter, lesson_application, lessons, obsidian, orchestrator,
  plugins, project, providers, query, reasoning, spellcheck, templates,
  temporal, zotero
- **1374 Python tests pass**

### Frontend (React + TypeScript)
- **56 components** in apps/web/src/components/ (99 files including tests)
- **24 npm dependencies**: TipTap (rich text), Fortune-sheet (spreadsheet),
  ReactFlow (graph canvas), KaTeX (math), Yjs (CRDT — UNUSED), Zustand (state),
  cmdk (command palette), lucide-react (icons)
- **805 frontend tests pass (53 files)**
- **Build succeeds** with code-splitting (lazy-loaded surfaces)

### Three Surfaces
1. **Document Editor** — TipTap-based with: StarterKit, Link, Placeholder,
   CodeBlockLowlight, TaskList/TaskItem, custom Math (inline + block),
   SlashMenu, SpellcheckMark (wavy underline decorations)
2. **Graph Canvas** — ReactFlow with virtualization, node detail panel,
   graph operations (merge/split/extract), version diff viewer
3. **Grid Surface** — Fortune-sheet spreadsheet with formula bar
   (SUM, AVG, MAX, MIN, CONCAT, UPPER, LOWER, LEN, COUNT, IF, GRAPH)

### API Endpoints (72 total)
- Projects CRUD, documents (text/upload/async upload)
- Graphs (get, stats, merge, split, extract, export, nodes, neighborhood)
- Sync (doc→graph, graph→doc, sync-status)
- Query engine, search, patches, history
- Cognitive cycle, agents (Critic/Research/Architecture/Teacher)
- Chat, timeline, explain, diff
- Templates (list, custom, apply, applied)
- Plugins (list, registry, install, delete, patch)
- Citations (search, insert, list, save, delete, export)
- Formula, spellcheck, ingest-file
- LLM providers, extract-llm
- Zotero (collections, items, import)
- Semantic search, build-embeddings
- Benchmarks
- Google Drive (OAuth, import)
- Jobs (async upload status, SSE streaming)
- Events, health

## CAPABILITY MATRIX

### What Wordis CAN do
| Capability | Status | Backend | Frontend |
|---|---|---|---|
| Rich text editing | ✅ | doc_sync | TipTap editor |
| Knowledge graph | ✅ | CogGraph | ReactFlow canvas |
| Spreadsheet grid | ✅ | formula.py | Fortune-sheet |
| Graph↔doc sync | ✅ | doc_sync | SyncIndicator UI |
| Grid↔graph sync | ✅ | grid_sync | GridSurface |
| Chat with LLM | ✅ | chat.py | ChatPanel |
| 4 cognitive agents | ✅ | agents.py | AgentPanel |
| Citation search/export | ✅ | citations.py | CitationManager |
| Spellcheck (graph-aware) | ✅ | spellcheck.py | SpellCheckPanel |
| Semantic search | ✅ | embeddings.py | SemanticSearch |
| Formula evaluation | ✅ | formula.py | FormulaBar |
| LLM extraction | ✅ | extractor.py | LLMExtractorDialog |
| PDF/DOCX import | ✅ | file_parsers.py | ImportDialog |
| Zotero import | ✅ | zotero.py | ZoteroImport |
| Benchmarks | ✅ | benchmarks.py | BenchmarkReport |
| Multi-format export | ✅ | exporters.py | ExportDialog |
| Templates | ✅ | templates.py | TemplateSelector |
| Plugin system | ✅ | plugins.py | PluginManager |
| Version diff | ✅ | graph diff | VersionDiffViewer |
| Graph operations | ✅ | graph_operations | GraphOperations |
| Offline support | ✅ | — | service worker + IndexedDB |
| Google Drive import | ✅ | gdrive.py | GoogleDriveImport |
| Command palette | ✅ | — | CommandPalette |
| Onboarding wizard | ✅ | — | OnboardingWizard |
| Mobile responsive | ✅ | — | MobileTabBar |
| Error boundaries | ✅ | — | ErrorBoundary |
| Toast notifications | ✅ | — | Toast |
| Theme system | ✅ | — | ThemeToggle |

### What Wordis CANNOT do (GAPS)
| Missing Capability | MS/Google Equivalent | Impact |
|---|---|---|
| **Track Changes / Suggesting** | Word Review mode | CRITICAL — no change tracking |
| **Inline Comments** | Word/Docs comments | CRITICAL — no annotation layer |
| **Real-time collaboration** | Google Docs multi-cursor | HIGH — collab.py exists but NO endpoints, NO frontend wiring |
| **Version History + Restore** | Docs version history | HIGH — graph history exists but no doc version restore |
| **AutoCorrect** | Word AutoCorrect | MEDIUM — spellcheck exists but no auto-fix |
| **Table of Contents** | Word TOC generation | MEDIUM — graph has structure but no TOC output |
| **Footnotes/Endnotes** | Word footnotes | MEDIUM — no footnote support in editor |
| **Voice typing** | Docs voice typing | LOW — no speech-to-text |
| **Translate** | Docs translate | LOW — no translation |
| **Charts from data** | Excel charts | MEDIUM — grid has data but no chart rendering |
| **Pivot tables** | Excel pivot tables | LOW — no pivot support |
| **Conditional formatting** | Excel conditional fmt | LOW — no conditional formatting in grid |
| **Jupyter integration** | (unique to Wordis) | MEDIUM — jupyter.py exists but NO endpoints |
| **Obsidian sync** | (unique to Wordis) | LOW — obsidian.py exists but NO endpoints |
| **Yjs frontend wiring** | Google Docs CRDT | HIGH — yjs+y-prosemirror in deps but UNUSED |

## CRITICAL FINDINGS (Red-Team Corrected)

### 1. Collaboration is tested but unwired
- `collaboration.py` (372 lines) has `CollaborationSession` + `CollaborationManager`
- 126 tests pass for collaboration+jupyter+obsidian combined
- Yjs + y-prosemirror + y-websocket are in package.json
- BUT: zero endpoints in app.py, zero frontend imports, no WebSocket server
- **Verdict**: fully tested core library, completely unwired to server/frontend

### 2. Jupyter module is tested but unwired
- `jupyter.py` exists in core with kernel integration
- Has passing tests
- Zero endpoints in app.py, zero frontend references
- **Verdict**: tested core library, unwired

### 3. Obsidian module is tested but unwired
- `obsidian.py` exists in core (Markdown compatibility)
- Has passing tests
- Zero endpoints in app.py, zero frontend references
- **Verdict**: tested core library, unwired

### 4. grid_sync, lessons, lesson_application also unwired
- All have passing tests in core
- Zero references in app.py
- **Verdict**: tested core libraries, unwired to server

### 5. No document version history
- Graph history exists (patches, timeline, diff)
- But no document content versioning — can't restore a document to a previous state
- **Verdict**: major gap vs Google Docs

### 6. No annotation/comment layer
- No way to comment on a specific text range
- No way to annotate graph nodes with discussion
- **Verdict**: major gap vs both Word and Docs

### 7. Editor missing basic features
- No table support (Word/Docs have tables)
- No image support (Word/Docs have images)
- Find/replace exists but only search (no replace)
- **Verdict**: significant gap vs Word/Docs

## MS/GOOGLE SUITE FEATURE REPLICATION TARGETS (Red-Team Revised)

Based on the corrected gap analysis, these 5 features would have the highest impact
and are most replicable given the existing architecture:

1. **Track Changes** — Suggesting mode with accept/reject (MS Word signature feature)
   - Uses: TipTap editor + GraphPatch system (patches already track author/intent/reason)
   - Novel angle: graph-aware change tracking (changes that affect graph structure)

2. **Inline Comments** — Threaded comments on text selections (both Word + Docs)
   - Uses: TipTap Mark API for comment ranges + SQLite for comment threads
   - Novel angle: comments linked to graph nodes (comment on a concept, not just text)

3. **Version History + Restore** — Document snapshots with restore (Google Docs)
   - Uses: existing GraphPatch history + new document snapshot table
   - Novel angle: restore both document AND graph state together (bidirectional)

4. **Find & Replace** — Full find/replace with regex (Word/Docs standard)
   - Uses: TipTap editor API + existing search infrastructure
   - Novel angle: graph-aware replace (replace a concept across all documents)

5. **Table of Contents** — Auto-generated TOC from graph structure (Word TOC)
   - Uses: CogGraph structure (nodes = sections, edges = hierarchy)
   - Novel angle: TOC generated from semantic graph, not heading styles
