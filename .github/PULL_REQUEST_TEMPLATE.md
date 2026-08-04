## Summary

<!-- What changed? One or two sentences. -->

## Why

<!-- Why did it change? What problem does this solve? -->

## What Changed

<!-- Bullet list of changes. -->

## Test Plan

- [ ] `uv run pytest -q` passes
- [ ] `cd apps/web && npx vitest run` passes
- [ ] `uv run ruff check packages server` clean
- [ ] `cd apps/web && npx tsc --noEmit` clean
- [ ] Manually verified the feature works in the browser
