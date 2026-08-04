## Summary
Wave 5 feature implementation — 10 new features integrating existing backend modules into the FastAPI server and React frontend.

## Why
Wave 5 features (chat UI, agent panel, citation manager, spellcheck, semantic search, formula bar, LLM extractor, PDF/DOCX import, Zotero integration, performance benchmarks) had frontend components and backend tests but were missing the API endpoints in app.py and the corresponding API client methods in the frontend.

## What Changed
- **app.py**: Added endpoints for formula evaluation, spellcheck, file ingestion, LLM extraction, Zotero collections/items/import, LLM providers, and benchmarks
- **zotero.py**: Added `get_collections()`, `get_item()` methods to ZoteroClient; `get_items()` now accepts `collection_id` alias
- **client.ts**: Added 15+ new API methods (searchCitations, insertCitation, listCitations, saveCitation, deleteCitation, exportCitations, spellcheck, ingestFile, getLLMProviders, extractWithLLM, getZoteroCollections, getZoteroItems, importZotero, runBenchmarks) and all required TypeScript types
- **ChatPanel.tsx**: Fixed sort comparator bug (`b.length - a` → `b.length - a.length`)
- **spellcheckMark.ts**: Fixed `import type` → `import` for Decoration/DecorationSet (used as values)
- **RightPanel.test.tsx**: Updated tab count to reflect new "agents" tab
- **gridData.ts**: Added FORMULA_FUNCTIONS and parseCellId
- **feature_list.json**: All 42/42 features now passing (100%)

## Scope
- server/src/wordis_server/app.py (new endpoints)
- packages/wordis-core/src/wordis_core/zotero.py (new methods)
- apps/web/src/api/client.ts (new API methods + types)
- apps/web/src/components/*.tsx (type fixes)
- apps/web/src/extensions/spellcheckMark.ts (import fix)
- feature_list.json (Wave 5 features marked passing)

## Regression Test
- 1374 Python tests pass (including 86 new Wave 5 endpoint tests)
- 805 frontend tests pass (53 test files)
- Frontend build succeeds

## Before
- 32/42 features passing (76.2%)
- Wave 5 endpoints missing from app.py
- Wave 5 API methods missing from client.ts
- Build failed with TypeScript errors

## After
- 42/42 features passing (100%)
- All Wave 5 endpoints implemented and tested
- All Wave 5 API methods and types added
- Build succeeds, all tests pass
