## Summary
Google Drive integration (OAuth, API client, FastAPI endpoints, import UI) + UI polish (command palette, split pane, empty states, theme toggle).

## Why
Enable seamless Google Drive intake and match Notion/Obsidian-level UI polish.

## What Changed
- gdrive.py: TokenStore (SQLite), GoogleDriveAuth (OAuth), GoogleDriveClient (list/download/export) — 62 tests
- gdrive_api.py: 7 FastAPI endpoints (auth, list, download, import) — 28 tests
- GoogleDriveConnect/Picker/ImportProgress/GoogleDriveImport: full import UI with OAuth popup, file picker, progress bar — 20 tests
- CommandPalette: Cmd+K fuzzy search, grouped results, keyboard nav — 24 tests
- SplitLayout: three-pane resizable layout, collapsible, persistent — 11 tests
- EmptyState + 7 specific empty states: NoProject, NoDocument, EmptyGraph, EmptyGrid, EmptyCanvas, NoSearchResults, EmptyChat — 16 tests
- ThemeToggle: dark/light/system modes, CSS custom properties, FOUC prevention — 11 tests

## Scope
Backend: packages/wordis-core/src/wordis_core/gdrive.py, server/src/wordis_server/gdrive_api.py
Frontend: apps/web/src/components/ (GoogleDrive*, CommandPalette, SplitLayout, EmptyState, empty-states/*, ThemeToggle), apps/web/src/hooks/useTheme.tsx, apps/web/src/api/client.ts, apps/web/src/App.tsx, apps/web/src/App.css, apps/web/index.html

## Regression Test
1102 Python tests pass (0 failures), 213 frontend tests pass (0 failures, 15 test files)

## Before
No Google Drive integration. Fixed layout. No command palette. No empty states. No theme toggle.

## After
Full Google Drive import pipeline (OAuth → browse → select → ingest). Resizable three-pane layout. Cmd+K command palette. Empty states on all surfaces. Dark/light/system theme.
