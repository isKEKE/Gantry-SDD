# Worker Dispatch Brief

Thin English dispatch template for the main agent to assign bounded active-wave Tasks to a `Worker`. **Pass ONLY pointers, write boundaries, and out-of-Plan deltas—NEVER paste full Plan text or large diffs.**

## 1. Pointer (Source of Truth)

- Repository root:
- Iteration & Active Wave: `<NNN-short-title>` / `Wave <K>`
- Verified feature branch: `<branch>`
- Target Plan & assigned Task IDs: `plans/0N-<name>.md` — `T1[, T2]`
- Self-read required: `AGENTS.md`, read-only `.memory/context.md`, `.memory/project-map.md`, `plan-index.md`, target Plan, `git status`

## 2. Write Boundary & Isolation

- Allowed write paths (exclusive):
- Forbidden paths: all `.sdd/` files (`plan-index.md`, `plans/*`), `.memory/*`, locked `Baselined (bN)` outputs, sibling-owned files, unrelated working-tree changes
- Workspace mode: `isolated (worktree/branch)` OR `shared (local file-scoped checks only; do NOT run competing global build/full test suite)`
- Code lexical boundary: keep source identifiers, comments, docstrings, test names, and operational logs in English unless Chinese UI copy/fixtures are explicitly required by the Plan
- Suggested model tier: `standard/execution` OR `strong-reasoning (fresh repair)` — fall back to `inherit` if unsupported

## 3. Delta (Out-of-Plan Context Only)

- Runtime / dependency notes not in Plan (or `None`):
- Repair target (repair rounds only — exact failing Check ID, observed error, single behavior to fix, pass condition; otherwise `N/A`):

## 4. Return Contract

Report back to the main agent in concise English upon completion (NEVER edit Plans/Memory, NEVER spawn sub-agents):
1. Actual list of added / modified / deleted files;
2. Local check commands executed and key outputs;
3. Concise Implementation notes and Validation evidence for main-agent Plan backfill (mapped to Task ID / Check ID);
4. Deviations, residual risks, or blockers.
