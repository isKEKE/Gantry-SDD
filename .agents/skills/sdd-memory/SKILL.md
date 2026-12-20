---
name: sdd-memory
description: Maintain the repository-scoped SDD context and project map when loaded by an SDD stage, $sdd-direct, or explicit request. Defines schemas, ownership, pruning, and stage-specific update rules.
disable-model-invocation: true
---

# SDD Memory

Maintain root `.memory/context.md` and `.memory/project-map.md` **in English**. Both files restore essential handoff context across sessions, but they are NOT the source of truth for code, Git history, or Iteration artifacts; whenever memory conflicts with repository evidence, the repository and target Iteration win.

Every SDD stage and `$sdd-direct` MUST fully read this skill before reading or writing either memory file. ONLY the main agent may write memory; delegated Workers, Verifiers, and read-only Explorer sub-agents have strictly read-only access and MUST NEVER modify `.memory/*`.

## Git Policy & Starter Templates

Both `.memory/` files are tracked, shared repository handoff files—NEVER add them to `.gitignore`. Stages and `$sdd-direct` update them normally, and Delivery commits relevant changes with the Iteration. NEVER use `git add -f` to mask ignore conflicts or untrack them to hide working-tree diffs. Pi personal sessions/caches and derived HTML views (`.sdd/*/plan-view.html`) remain gitignored; only `.pi/extensions/sdd-checks.ts` is distributed in Git.

Clean starter templates live in `.agents/skills/sdd-memory/assets/`:
- `.agents/skills/sdd-memory/assets/context.md.template`
- `.agents/skills/sdd-memory/assets/project-map.md.template`

**Auto-bootstrap & upgrade isolation**:
- When installing or upgrading SDD starter files in a downstream repository, copy ONLY the starter framework files (`AGENTS.md`, `.agents/`, `.codex/`, `.pi/`, `.github/copilot-instructions.md`)—NEVER copy the starter repository's own `.memory/context.md` or `.memory/project-map.md`.
- On Session bootstrap, missing `.memory/` files are non-fatal (skip reading and continue).
- Whenever this skill is loaded to write memory and `.memory/context.md` or `.memory/project-map.md` does not exist yet, automatically create `.memory/` and initialize ONLY the missing file(s) from the corresponding `assets/*.template`, then populate them from the current repository's real facts.
- NEVER overwrite an existing `.memory/context.md` or `.memory/project-map.md` with a `.template` file.

## Context Schema

`.memory/context.md` MUST preserve these exact headings (all content in English):

1. `Current Focus`: The single primary active goal, or `None`.
2. `Active Iteration`: Iteration ID, current stage, status, and one-sentence objective, or `None`.
3. `Open Decisions and Blockers`: ONLY unresolved items affecting the next step—record Decision/issue ID (if any), owner, and unblock condition. Delete immediately once resolved; write `None` when empty.
4. `Recent Activity`: Reverse-chronological, capped at **8 entries**. Format each line as `YYYY-MM-DD — <stage/direct>: <outcome>; <evidence>`. Record only handoff-useful outcomes—NEVER copy full logs, diffs, Plans, or Verify reports.
5. `Next Action`: Single next executable action and its precondition, or `None`.

On every update, deduplicate events, remove resolved/superseded entries, and prune `Recent Activity` to ≤ 8 entries. NEVER write secrets, credentials, personal data, long logs, speculation, or pronouns that require chat history to interpret.

## Project Map Schema

`.memory/project-map.md` describes ONLY the currently implemented repository state (in English):

1. `Technology Stack`: Markdown table `Area | Technology | Purpose`, listing only technologies verified from manifests, configs, source, or build scripts.
2. `Directory Tree`: Concise fenced `text` tree covering key source, tests, configs, docs, and automation entrypoints; omit vendor dirs, caches, build outputs, and transient temp files.
3. `Path Descriptions`: Markdown table `Path | Description` giving a one-sentence responsibility for notable directories or files in the tree.

NEVER add planned-but-nonexistent files, guessed technologies, file-by-file implementation minutiae, transient working-tree states, or Iteration progress. Apply minimal factual updates, preserve accurate rows, and delete removed paths/technologies.

## Stage Contracts

### Plan

- Read both memory files.
- Cross-check `project-map.md` during repository discovery; initialize it from current repository facts if empty. Record ONLY existing facts—NEVER planned future structure.
- Update `context.md` with Active Iteration, Plan status, Open Decisions, blockers, Next Action, and one `plan` activity entry.

### Implementation

- Delegated Workers read both memory files read-only and NEVER edit Plans or memory; the main agent exclusively writes Plan backfills and memory after passing the Integration Gate.
- Update `project-map.md` ONLY after implementation acceptance succeeds, reflecting actual added/removed/moved structures and real stack changes; failed or unfinished work MUST NOT enter the map.
- On every terminal outcome, update `context.md` with completed Tasks, actual change summary, test outcomes, blockers, Next Action, and one `implementation` activity entry.

### Verify

- Treat `project-map.md` as read-only (both main agent and delegated Verifier). If the map diverges from the repository, log it in `verify.md` under issues/missing evidence—do NOT edit the map during Verify.
- Once the Verify conclusion is finalized, the main agent updates `context.md` with `Passed`/`Failed`/`Blocked`, key findings, blockers, Next Action, and one `verify` activity entry.

### Baseline

- Treat `project-map.md` as read-only during `create` and `rollback`.
- After creating a Baseline, the main agent updates `context.md`: keep Active Iteration `In Progress`, record the latest `b<M>` and commit hash, log one `baseline` activity entry, and set Next Action to awaiting user choice of `$sdd-plan` (append next wave) or `$sdd-delivery` (final delivery).
- After rolling back to a prior Baseline, record the rollback target and archive/revert ref, log one `baseline-rollback` activity entry, and set Next Action to `$sdd-plan` revision.

### Delivery

- Reconcile `project-map.md` against the verified repository before committing.
- Close the delivered Iteration in `context.md`, retain still-active risks/follow-ups, set Next Action, and log one `delivery` activity entry.
- Include relevant `.memory/` edits in the Iteration commit. If push fails after commit, `context.md` may record the exact retry blocker, explicitly noting it is uncommitted.

### Direct Task (`$sdd-direct` and Direct Maintenance)

- **Every `$sdd-direct` execution** MUST load this skill and:
  1. Log one `YYYY-MM-DD — direct: <concise outcome>; .sdd/direct/<YYYY-MM-DD-short-slug>.md` entry in `context.md` under `Recent Activity` (keeping total entries <= 8);
  2. Inspect `Open Decisions and Blockers` in `context.md` and update or delete any item resolved or materially affected by the change (including runtime/ops config changes or uncommitted deployment drift);
  3. Update `project-map.md` ONLY when the implemented technology stack or directory structure actually changed (leave `project-map.md` untouched for routine code fixes).
- **Other direct maintenance** (such as `$sdd-root` or explicit starter/repository upkeep outside `.sdd/direct/`): load this skill when changing the implemented technology stack, directory structure, operational/blocker state, or SDD rules—update `project-map.md` from real facts (if affected), refresh affected blockers, and log one `direct` activity entry in `context.md`.

### Continuous Run

`sdd-run` composes existing Implementation and Verify contracts—it does NOT invent a fifth stage schema. To avoid redundant mid-loop rewrites, skip intermediate `.memory/context.md` edits between inner Implementation and Verify turns; update `.memory/context.md` (and `.memory/project-map.md` only if repository structure/stack changed) **once at loop exit** while keeping `Recent Activity` ≤ 8 entries (never duplicate the same outcome as an extra run log). Keep current stage and loop state in `Active Iteration`; at loop exit clearly state Verify `Passed`, awaiting Human/external input, or operational limit, plus resume point. Verified ≠ Delivered. NEVER mark an unexecuted Iteration active merely because the runner was configured.

## Completion Check

After writing, verify: both files retain required headings; all memory content is in English; `context.md` has ≤ 8 activity entries and zero resolved blockers; `project-map.md` contains current facts only; no delegated agent write conflict occurred. Maintain memory silently in the background—do NOT recite `.memory/` sync receipts in user-facing Stage Completion replies unless a memory blocker affects the user.
