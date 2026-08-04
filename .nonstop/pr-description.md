## Summary
Wave 3 batch 2: settings modal, global search, PDF export, graph filters, error boundaries + toast system.

## Why
Complete the UI polish and robustness layer. Settings, search, export, filters, and error handling are core product features.

## What Changed
- SettingsModal: 4-section tabbed modal (Appearance, Editor, Google Drive, About) with localStorage persistence, reset all settings, show onboarding again — 15 tests
- GlobalSearch: Cmd+Shift+F search across documents and graph nodes, fuzzy match, highlighted results, recent searches — 21 tests
- exportPdf: browser print API with print-specific CSS (KaTeX, page breaks, margins) — 12 tests
- GraphFilters: collapsible filter bar with fuzzy search, kind/edge checkboxes, confidence slider, per-project persistence — 20 tests
- ErrorBoundary: catches render errors, friendly fallback with reload/report — 10 tests
- Toast: global notification system (success/error/warning/info), auto-dismiss, stacking — 12 tests

## Scope
Frontend: apps/web/src/components/ (SettingsModal, GlobalSearch, GraphFilters, ErrorBoundary, Toast), apps/web/src/lib/ (exportPdf, toast), App.tsx, App.css

## Regression Test
1114 Python tests pass (0 failures), 420 frontend tests pass (0 failures, 28 test files)

## Before
No settings modal. No global search. No PDF export. No graph filters. No error boundaries. No toast notifications.

## After
Full settings dialog. Cmd+Shift+F global search. PDF export via print API. Graph filter bar. Error boundaries on all surfaces. Toast notification system.
