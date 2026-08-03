## Summary
Complete UI polish wave: keyboard shortcuts, node detail panel, slash menu, onboarding wizard, document outline.

## Why
Match Notion/Obsidian/Linear-level UI polish. All 12 features now complete (100%).

## What Changed
- KeyboardShortcuts: ? overlay, 5 categories, platform-aware, searchable — 20 tests
- NodeDetailPanel: click node → detail card with provenance, connections, actions — 16 tests
- SlashMenu: / block insertion in TipTap (9 block types, fuzzy filter, keyboard nav) — 20 tests
- OnboardingWizard: 3-step first-run overlay (welcome → create → graph demo) — 11 tests
- DocumentOutline: heading hierarchy sidebar, scroll tracking, collapsible, live updates — 11 tests

## Scope
Frontend only: apps/web/src/components/ (KeyboardShortcuts, NodeDetailPanel, document/SlashMenu*, OnboardingWizard, DocumentOutline), App.tsx, App.css, store/index.ts, DocumentEditor.tsx, GraphPane.tsx, UserLevel.tsx, test-setup.ts

## Regression Test
1102 Python tests pass (0 failures), 291 frontend tests pass (0 failures, 20 test files)

## Before
No keyboard shortcuts overlay. No node detail panel. No slash menu. No onboarding. No document outline.

## After
Full UI polish: ? shortcuts, node details with provenance, / block insertion, 3-step onboarding, heading outline with scroll tracking.
