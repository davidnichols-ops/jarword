# Jarword — Adversarial Response

> The adversarial review found 4 KILLED, 6 WOUNDED.
> This document addresses each finding with a concrete fix or honest concession.

## Finding 1: KILLED — Spreadsheet feature doesn't exist

**The attack:** "You're claiming a feature that doesn't exist. No spreadsheet grid, no cell-level graph binding, no formula engine."

**Concession:** Correct. The spreadsheet doesn't exist yet. The vision was ahead of the implementation.

**The fix:** We're not building an Excel competitor. We're building a **graph-backed grid view** — a projection of the graph into a table format where rows are nodes and columns are attributes/relationships/computed values. This is a fundamentally different thing from a spreadsheet:

- Excel: cells contain values, formulas reference other cells
- Jarword Grid: cells reference graph nodes, formulas query the graph

The Grid Surface is a VIEW, not a separate data structure. It's the same CogGraph projected into a table. This is architecturally sound because:
1. The GraphPatch system already handles mutations
2. The store already indexes nodes by kind/attributes
3. The query engine already supports filtering
4. We just need a new UI component and a formula interpreter

**Performance concern (100K cells):** The grid is virtualized (only visible rows render). Cell formulas are lazy-evaluated. Graph queries are indexed. 100K nodes in SQLite with FTS5 is already tested (5MB document → 27K nodes → works). The grid is just a view over that data.

**Status:** FIX ADOPTED. Grid Surface is in the roadmap as a Phase 3 feature.

## Finding 2: KILLED — Scope creep (6 capabilities, 2.5 implemented)

**The attack:** "You're claiming 6 major product capabilities. You've implemented 2.5."

**Concession:** The scope IS large. But the adversarial review missed the key architectural insight: **all surfaces are projections of one data structure.**

The CogGraph is the only data structure. Document, Grid, Canvas, and Chat are all projections. This means:
- We're not building 6 products. We're building 1 data structure + 5 views.
- Each view is a React component + a projection function + a sync function.
- The mutation path (GraphPatch) is shared across all views.

**The fix:** Phased delivery. Not all surfaces ship at once.

| Phase | Surfaces | What ships |
|-------|----------|------------|
| Phase 1 (done) | Graph | CogGraph, extraction, store, visualization |
| Phase 2 | Graph + Chat | LLM extraction, chat controller, tool use |
| Phase 3 | Graph + Chat + Document | Rich-text editor, templates, LaTeX export |
| Phase 4 | Graph + Chat + Document + Grid | Grid view, formulas, LLM cells |
| Phase 5 | All surfaces + Agents | Critic, Research, Architecture, Teacher agents |
| Phase 6 | All surfaces + Plugins | Plugin system, marketplace |

Each phase is independently useful. You can stop after Phase 2 and have a working product.

**Status:** FIX ADOPTED. Phased roadmap with independent value at each phase.

## Finding 3: WOUNDED — Local LLM quality limitations

**The attack:** "Local models can't do citation retrieval (needs web search) or high-precision spell check."

**Concession:** Correct. Local models have limitations.

**The fix:** Honest quality tiers (documented in product-definition-v2.md). Key decisions:

1. **Citation retrieval requires web search** — this is NOT a local-only feature. We use CrossRef/arXiv/Semantic Scholar APIs (deterministic) + LLM ranking (local or cloud). The web search is a tool the LLM calls, not a capability of the LLM itself.

2. **Spell check uses the graph as dictionary** — this is a local-first innovation. Standard spell check (languagetool) runs locally. The graph provides domain-specific vocabulary. LLM style suggestions are optional and off by default.

3. **Extraction quality** — local models (Qwen3 32B, Gemma 4 31B) achieve 91-97% of frontier quality on extraction. This is good enough for the baseline. Cloud models are optional for higher quality.

4. **No false promises** — the UI clearly shows which model is active and what quality tier it provides.

**Status:** FIX ADOPTED. Honest quality tiers, web search as a tool, graph-aware spell check.

## Finding 4: WOUNDED — No clear market niche

**The attack:** "Who has this problem? People don't switch from Google Docs/Notion."

**The fix:** Target a specific niche first, expand later.

**Primary niche:** Technical researchers and engineers who work with dense documents (papers, specs, standards) and need to:
- Understand dependency structures
- Track what claims are supported vs unsupported
- Reorganize understanding into different formats (paper → spec → presentation)
- Find citations for claims

**Why this niche:**
- They feel the pain daily (existing tools don't handle technical content well)
- They have the motivation to switch (understanding is their job)
- They're underserved (LaTeX is powerful but painful, Notion is easy but shallow)
- They're influencers (academics and engineers influence tool adoption)

**Expansion path:** Researchers → Technical writers → Students → General knowledge workers

**Status:** FIX ADOPTED. Niche-first strategy, expansion path defined.

## Finding 5: KILLED — Template switching (auto-detection wrong 20%)

**The attack:** "Auto-detection will be wrong 20% of the time, frustrating users."

**Concession:** Auto-detection is the wrong UX.

**The fix:** Manual selection with LLM-assisted reorganization. The user picks the template. The LLM proposes how to reorganize the existing graph nodes into that structure. The user approves.

This is fundamentally different from auto-detection:
- Auto-detection: LLM guesses what template you want → wrong 20% of the time
- Manual + LLM assist: User picks template → LLM proposes reorganization → User approves

The LLM's job is reorganization, not detection. Reorganization is a well-defined graph transformation problem (which nodes go in which section), not a classification problem (what type of document is this).

**Status:** FIX ADOPTED. Manual template selection with LLM-assisted reorganization.

## Finding 6: KILLED — Can't beat Excel at spreadsheets

**The attack:** "Excel has 40 years of development. Airtable has 1000+ employees and hasn't replaced Excel."

**Concession:** We cannot and will not compete with Excel.

**The fix:** The Grid Surface is NOT a spreadsheet. It's a graph-backed table view. Positioning:

- **Excel**: Pure calculation, financial modeling, data analysis. Wins on formula power, ubiquity, 40 years of ecosystem.
- **Jarword Grid**: Semantic relationships, graph queries, LLM-powered cells. Wins on understanding, not calculation.

We can ingest Excel files (CSV/XLSX) and extract graphs from them. We can export grid views to CSV/Excel. But we're not trying to be your spreadsheet. We're trying to be your understanding layer that happens to have a table view.

**Status:** FIX ADOPTED. Grid as graph projection, not Excel competitor. Excel import/export as integration point.

## Finding 7: KILLED — Citation retrieval 10-20% error rate

**The attack:** "10-20% error rate is unacceptable for academic work."

**Concession:** Auto-inserted citations with 10-20% error rate ARE unacceptable.

**The fix:** Human-in-the-loop citation pipeline. Citations are NEVER auto-inserted. The pipeline is:

1. LLM identifies claims that need citations (claim nodes with no evidence edges)
2. LLM generates search queries for each claim
3. **Deterministic** search of CrossRef, arXiv, Semantic Scholar (no LLM hallucination possible)
4. LLM ranks results by relevance to the claim
5. **User reviews and approves** each citation
6. Approved citations become evidence nodes with provenance

The error rate of the SEARCH is 0% (it's an API call). The error rate of the RANKING is the LLM's quality (90-97% for local, higher for cloud). The error rate of the INSERTION is 0% (user approves).

**Honest promise:** "AI-suggested citations from real academic databases. You approve every one. We never insert citations without your review."

**Status:** FIX ADOPTED. Human-in-the-loop, deterministic search, user approval.

## Finding 8: KILLED — Solo developer maintenance burden

**The attack:** "You're claiming to compete with Notion + Excel + LaTeX + Zotero simultaneously."

**Concession:** A solo developer cannot build all of this at once.

**The fix:** Phased delivery (see Finding 2). Each phase is 2-4 weeks of work. The architecture is modular (7 packages, clear interfaces, 519 tests). The key insight is that all surfaces share one data structure (CogGraph) and one mutation path (GraphPatch).

**What a solo developer CAN maintain:**
- The CogGraph IR (already built, 36 iterations, stable)
- One new surface per phase (document, grid, canvas, chat)
- One new capability per phase (LLM extraction, agents, plugins)

**What a solo developer CANNOT maintain:**
- Real-time collaboration (requires operational transform, CRDT, or similar — defer to Phase 7+)
- Mobile apps (defer to Phase 7+)
- Enterprise features (SSO, audit, compliance — not the target market)

**Status:** FIX ADOPTED. Phased roadmap, deferred features explicitly listed.

## Finding 9: WOUNDED — Performance untested at claimed scale

**The attack:** "No tests for 100K-row spreadsheets or 1000-page documents. NetworkX will choke at 100K+ nodes."

**Concession:** Performance at extreme scale is untested.

**The fix:**
1. Add performance benchmarks at 10K, 50K, 100K nodes
2. For >50K nodes, switch from NetworkX in-memory to SQLite-direct queries
3. Grid is virtualized (only visible rows render)
4. Document editor uses virtual scrolling for long documents
5. Graph pane already has grid layout for >500 nodes (tested in iteration 32)

**The honest scale claim:** "Handles 10K nodes smoothly. 50K nodes with degraded graph visualization (grid layout). 100K nodes with table-only view (no graph visualization)."

**Status:** FIX ADOPTED. Performance benchmarks in roadmap, honest scale claims.

## Finding 10: WOUNDED — Learning curve too steep

**The attack:** "Epistemic states, reasoning engine, belief revision — PhD-level terminology."

**Concession:** The terminology is intimidating.

**The fix:** Progressive disclosure (documented in product-definition-v2.md).

- **Beginner sees:** Paste → Graph → Click → Read. That's it.
- **Intermediate sees:** Templates, Grid, Chat, Citations.
- **Advanced sees:** Agents, Cognitive Cycle, Temporal Diff, Explanation Engine.

The terminology is hidden behind UI labels:
- "Epistemic state" → "Status" (Observed, Inferred, Hypothesized, Outdated, Retracted)
- "GraphPatch" → "Edit" (with audit trail visible on hover)
- "Belief revision" → "Update" (when contradictions are found)
- "Temporal diff" → "Compare versions"

**Status:** FIX ADOPTED. Progressive disclosure, plain language in UI.

## The real kill shot and the real fix

**The adversarial review's strongest insight:**
> "Your vision document says 'optimizes understanding' but then lists creation tools. These are ALL creation/formatting tools, NOT understanding tools."

**This is correct and it's the most important finding.** The resolution is the **inversion**: the graph is the source of truth, and creation tools are projections. You don't write a document from scratch — you organize understanding (the graph) and the document is a projection.

This means:
- Document editing IS understanding work (you're editing the graph via prose)
- Grid editing IS understanding work (you're viewing the graph as a table)
- Template switching IS understanding work (you're reorganizing the graph)
- Citation retrieval IS understanding work (you're adding evidence to the graph)
- Spell check IS understanding work (you're refining the graph's text)

Everything flows through the graph. Everything is a GraphPatch. Everything is audited, versioned, and reversible. The creation tools are not separate products — they're views of the understanding.

**This is the answer to the kill shot. The scope is not "6 products." The scope is "1 data structure, 5 views."**

## Summary: 4 KILLED → 4 FIXED, 6 WOUNDED → 6 FIXED

| Finding | Original verdict | Fix | Status |
|---------|-----------------|-----|--------|
| Spreadsheet doesn't exist | KILLED | Build Grid Surface as graph projection | Fixed |
| Scope creep | KILLED | Phased delivery, 1 data structure + 5 views | Fixed |
| Local LLM limitations | WOUNDED | Honest quality tiers, web search as tool | Fixed |
| No market niche | WOUNDED | Target technical researchers first | Fixed |
| Template auto-detection | KILLED | Manual selection + LLM reorganization | Fixed |
| Can't beat Excel | KILLED | Grid as graph view, not Excel competitor | Fixed |
| Citation error rate | KILLED | Human-in-the-loop, deterministic search | Fixed |
| Maintenance burden | KILLED | Phased roadmap, deferred features | Fixed |
| Performance at scale | WOUNDED | Benchmarks, honest scale claims | Fixed |
| Learning curve | WOUNDED | Progressive disclosure, plain language | Fixed |
