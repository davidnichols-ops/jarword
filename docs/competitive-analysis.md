# Jarvis Word — Competitive Analysis

## Method

Surveyed tools that overlap with at least one of: local-first knowledge
management, automatic graph extraction, AI-assisted reading, or cognitive
visualization. Scored against the six capabilities that define Jarvis
Word's wedge.

## Capability matrix

| Tool | Local-first | Auto-extract from prose | Editable cognitive IR | Composable widgets | Agents as patchers | Cognitive measurement |
|---|---|---|---|---|---|---|
| **Obsidian** + Graph View/Dataview | yes | no (manual links) | partial (links) | no | no | no |
| **Logseq** | yes | no (manual) | partial | no | no | no |
| **Roam Research** | no | no (manual) | partial | no | no | no |
| **Notion AI** | no | partial | no | no | no | no |
| **Anytype** | yes | no | partial (objects) | no | no | no |
| **Khoj** | yes | partial (search/chat) | no | no | no | no |
| **SciSpace / Elicit / Consensus** | no | yes (papers only) | no | no | no | no |
| **Microsoft Loop + Copilot** | no | partial | no | no | no | no |
| **Mem.ai** | no | partial | no | no | no | no |
| **Heptabase** | no | no (manual cards) | partial | no | no | no |
| **Fabric / Granola** | no | partial (notes) | no | no | no | no |
| **Jarvis Word (target)** | **yes** | **yes (any text)** | **yes** | **yes** | **yes** | **yes** |

## Closest neighbors and why they don't occupy the wedge

### Obsidian + plugins
The strongest local-first knowledge tool. Graph View renders links between
notes; Dataview queries them. **Limitation:** the graph is *manual* — you
create links by typing `[[wikilinks]]`. Obsidian optimizes *organization*
of what you already understand. It does not extract understanding from
prose you don't yet understand. No cognitive widgets, no agents, no
measurement. Jarvis Word's extraction is the missing step.

### Khoj
Closest in *stack* (Python, local models, search+chat over notes). Closest
in *philosophy* (local-first AI assistant). **Limitation:** it's a Q&A
assistant — chat over a corpus. There is no graph IR, no visualization, no
editable understanding, no widgets. Khoj answers questions; Jarvis Word
restructures what the questions are about.

### SciSpace / Elicit / Consensus
Closest in *capability* (automatic claim/relation extraction from papers).
**Limitation:** domain-locked to research papers, cloud-only, closed, no
editable IR exposed, no widgets, no agents, no local mode. They prove the
extraction thesis works; they don't generalize it to an environment.

### Heptabase
Closest in *visual reasoning* UX (cards on a canvas). **Limitation:**
manual card creation, cloud, no extraction, no IR, no agents. The visual
instinct is right; the automation layer is absent.

### Notion AI / Copilot / Mem.ai
AI-as-feature inside a creation tool. Extraction is a chat sidebar, not a
first-class editable structure. Cloud, closed, no graph IR. They optimize
*writing faster*, not *understanding deeper*.

## What this means for positioning

Jarvis Word is **not** competing with Obsidian on note organization, with
Notion on document creation, or with Khoj on chat search. It occupies the
empty cell where **automatic extraction + editable IR + local-first +
composable widgets + agents + measurement** meet.

The honest risk: each incumbent could add extraction as a feature. The
defense is the **IR as platform** — incumbents bolt extraction onto a
document model; Jarvis Word builds the document model *on top of* the
graph. That inversion is hard to retrofit.

## Adjacent tech we build on, not against

| Tech | Role in Jarvis Word |
|---|---|
| NetworkX | In-memory graph algorithms |
| SQLite + FTS5 + sqlite-vec | Local persistence + search |
| Pydantic v2 | IR schema + validation + JSON schema |
| Ollama / mlx-lm | Local model providers |
| React Flow (@xyflow) | Interactive graph UI |
| FastAPI | Local server |
| LangChain / LlamaIndex | **Not used.** Too much abstraction for the extraction we need; a 200-line extractor is clearer and model-agnostic. Revisit only if retrieval complexity demands it. |

We do not reinvent graph storage, vector search, or local inference. We
compose them behind one IR.
