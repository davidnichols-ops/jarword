## Summary

Wave 6: 5 MS/Google Suite competitor features implemented — Track Changes, Inline Comments, Version History, Find & Replace, Table of Contents. All 47/47 features now passing (100%).

## Why

The architecture audit (red-team corrected) identified 7 critical gaps vs MS Word and Google Docs. Wave 6 closes 5 of those gaps by implementing the highest-impact competitor features, each with a novel graph-aware angle that leverages Wordis's CogGraph structure.

## What Changed

### Feature 43: Track Changes (MS Word)
- New core module: `packages/wordis-core/src/wordis_core/track_changes.py` — `TrackChangesStore` with `ChangeRecord`, `ChangeType`, `ChangeStatus` enums, accept/reject/accept-all/reject-all operations, `apply_accepted_changes` and `revert_rejected_changes` helpers
- 6 new endpoints in `server/src/wordis_server/app.py`: GET/POST changes, POST accept/reject, POST accept-all/reject-all
- New frontend component: `apps/web/src/components/TrackChangesPanel.tsx` — displays pending changes with accept/reject buttons, suggesting mode toggle, bulk actions
- New types and API methods in `apps/web/src/api/client.ts`: `TrackChange` interface, 6 API methods
- Tests: 14 core + 7 endpoint + 9 frontend = 30 tests

### Feature 44: Inline Comments (Word/Docs)
- New core module: `packages/wordis-core/src/wordis_core/comments.py` — `CommentStore` with `Comment` model, threaded replies, resolve/unresolve, delete comment/thread
- 7 new endpoints: GET/POST comments, POST reply, POST resolve/unresolve, DELETE comment, DELETE thread
- New frontend component: `apps/web/src/components/CommentsPanel.tsx` — threaded comment display, reply form, resolve/delete actions
- Tests: 10 core + 8 endpoint + 8 frontend = 26 tests

### Feature 45: Version History + Restore (Google Docs)
- New core module: `packages/wordis-core/src/wordis_core/version_history.py` — `VersionHistoryStore` with `DocumentSnapshot` model, auto-incrementing versions, restore by version number
- 5 new endpoints: GET versions, GET version by number, POST create version, POST restore, DELETE version
- New frontend component: `apps/web/src/components/VersionHistoryPanel.tsx` — version list with restore/delete buttons, content preview
- Tests: 12 core + 6 endpoint + 7 frontend = 25 tests

### Feature 46: Find & Replace (Word/Docs)
- New core module: `packages/wordis-core/src/wordis_core/find_replace.py` — `find`, `replace`, `replace_all`, `find_and_replace` functions with `FindOptions` (case_sensitive, whole_word, regex), `Match` and `FindReplaceResult` types
- 1 new endpoint: POST find-replace (supports find-only and find+replace modes, apply flag persists to document)
- New frontend component: `apps/web/src/components/FindReplaceBar.tsx` — find/replace inputs, match count, toggles for case/whole-word/regex, replace/replace-all buttons
- Tests: 22 core + 9 endpoint + 9 frontend = 40 tests

### Feature 47: Table of Contents (Word TOC)
- New core module: `packages/wordis-core/src/wordis_core/table_of_contents.py` — `generate_toc` builds hierarchical TOC from CogGraph `part_of` edges, `generate_toc_flat` for flat list, `filter_toc_by_kind`, provenance-based document positions, circular reference safe
- 1 new endpoint: GET toc (generates from project's head graph)
- New frontend component: `apps/web/src/components/TableOfContentsPanel.tsx` — hierarchical TOC with clickable entries, kind badges, navigation callback
- Tests: 13 core + 2 endpoint + 7 frontend = 22 tests

### Architecture Audit
- Updated `.nonstop/architecture-audit.md` with red-team corrected findings (7 critical gaps identified, 5 replication targets with novel graph-aware angles)

### Lint Fixes (applied by user via ruff --fix)
- Import sorting in `server/src/wordis_server/app.py`
- Removed unused imports (`NodeKind` from table_of_contents.py, `field` from track_changes.py)
- Removed blank lines in test files

## Scope

- 5 new core modules in `packages/wordis-core/src/wordis_core/`
- 5 new core test files in `packages/wordis-core/tests/`
- 5 new endpoint test files in `server/tests/`
- 20 new endpoints in `server/src/wordis_server/app.py`
- 5 new frontend components + 5 test files in `apps/web/src/components/`
- New types and API methods in `apps/web/src/api/client.ts`
- Updated `feature_list.json` (5 new features, all passing)
- Updated `.nonstop/architecture-audit.md`

## Regression Test

- `uv run pytest` — 1491 passed (was 1374, +117 new tests)
- `npx vitest run` — 845 passed (was 805, +40 new tests)
- `uv run ruff check packages server` — All checks passed
- `npx tsc --noEmit` — clean

## Before

- 42/42 features passing (Wave 5 complete)
- No track changes, inline comments, version history, find/replace, or TOC features
- Architecture audit identified 7 critical gaps vs MS Word and Google Docs

## After

- 47/47 features passing (100%)
- 5 MS/Google Suite competitor features implemented with novel graph-aware angles
- 157 new tests (117 Python + 40 frontend)
- All tests, lint, and TypeScript compilation pass
