## Summary
Wave 3 batch 1: bundle splitting, Google Drive config, right panel tabs, sidebar navigation.

## Why
4MB bundle was too slow. Google Drive needs real config. Right panel was ad-hoc. Sidebar was minimal.

## What Changed
- Bundle splitting: Vite manualChunks + React.lazy for Grid/Canvas/Onboarding/KeyboardShortcuts/GoogleDriveImport. First load 4MB → 1.16MB (364KB gzipped). Fortune-sheet (2.6MB) lazy on grid view only.
- Google Drive config: docs/google-drive-setup.md, .env.example, /auth/google/config endpoint, frontend reads config and shows setup guide when not configured. python-dotenv added.
- Right panel tabs: RightPanel component with Outline|Chat|Details tabs, localStorage persistence, auto-switch on node select, Cmd+Shift+O cycling, ARIA roles. 14 tests.
- Sidebar: full sidebar with project selector dropdown, document list (sorted, searchable, active highlight), import buttons, collapsed mode. 20 tests.

## Scope
Frontend: vite.config.ts, App.tsx, App.css, store/index.ts, lib/onboarding.ts, components/ (Sidebar, RightPanel, GoogleDriveConnect, OnboardingWizard)
Backend: server/app.py, server/gdrive_api.py, server/pyproject.toml
Docs: docs/google-drive-setup.md, .env.example, .gitignore

## Regression Test
1114 Python tests pass (0 failures), 328 frontend tests pass (0 failures, 22 test files)

## Before
4MB single bundle. No Google Drive setup guide. Ad-hoc right panel. Minimal ProjectBar sidebar.

## After
1.16MB first load (lazy chunks). Full Google Drive setup guide + env config. Tabbed right panel. Full sidebar with project/document management.
