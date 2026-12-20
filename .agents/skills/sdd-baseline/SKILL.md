---
name: sdd-baseline
description: Create, inspect, or safely roll back verified Git Baseline checkpoints on one SDD Iteration's feature branch without closing the Iteration.
disable-model-invocation: true
---

# SDD Baseline

Manage milestone **Git Baseline checkpoints** (`b1`, `b2`, ..., `bN`) and safe rollbacks within a single Iteration's dedicated feature branch. Each Baseline represents a verified, rollback-safe commit for a completed Plan wave. Creating a Baseline keeps the Iteration open so the user can return to `$sdd-plan` to append the next wave or explicitly invoke `$sdd-delivery` once the full requirement is complete.

Activate this skill ONLY upon explicit user invocation of `$sdd-baseline` (or Pi `/skill:sdd-baseline`). It does NOT replace `$sdd-plan` approval, `$sdd-verify`, or final `$sdd-delivery`.

## Supported Operations

1. **Bind / check branch (`branch`)**: Verify or create the dedicated non-protected feature branch for the named Iteration (default `feat/sdd-<NNN-short-title>`).
2. **Create Baseline (`create`)**: For a wave whose formal Verify is `Passed`, validate snapshot freshness and staged files, create a structured-trailer checkpoint commit (`sdd(<NNN>)[b<M>]: <type> <summary>`), and update `.sdd/<NNN>/baselines.md` (in English).
3. **Inspect history (`list`)**: Display the Iteration's branch binding and full chain of verified Baselines and rollback commits.
4. **Roll back to a Baseline (`rollback`)**: When the current wave fails or drifts, safely roll back to a target Baseline (`b1`, `b2`, ...) or the starting `base`, after which the user explicitly invokes `$sdd-plan` to revise or re-plan within the same Iteration.

## Preconditions & Safety Gates

1. Resolve the direct `.sdd/` subdirectory using the user's exact Iteration name or unique 3-digit ID. Ask if ambiguous—NEVER guess by recency.
2. Fully read `.agents/skills/sdd-memory/SKILL.md`. After state-changing operations (`create` / `rollback`), update `.memory/context.md` per the **Baseline** contract (do NOT edit `.memory/project-map.md`; Implementation and Delivery reconcile the map).
3. **Protected-branch hard gate**: NEVER create a Baseline commit or roll back on `main`, `master`, `develop`, `release*`, `production`, or detached HEAD. The current branch MUST match `- Branch:` declared in `plan-index.md`.
4. **Preserve unrelated working-tree changes**: Separate wave changes from unrelated edits; stage ONLY wave-owned files before `create`. `rollback` refuses dirty working trees by default; pass `--discard-working` ONLY after explicit user authorization confirming no unrelated work is at risk (the script backs up discarded diffs under `.git/sdd-backups/`).
5. **NEVER force push**: Commits already pushed to an upstream remote MUST roll back non-destructively via `git revert` (`--mode auto` detects this automatically). Only unpushed local commits may reset, and only after archiving the old HEAD under `refs/sdd-archive/<iteration>/<timestamp>`.

## Procedures

### A. Create Baseline (default intent, e.g., `$sdd-baseline 001` or `$sdd-baseline create 001`)

1. Read target `plan-index.md`, involved concrete Plans, `verify.md`, and `git status`.
2. Run preflight gate check:
   ```text
   python .agents/skills/sdd-baseline/scripts/baseline.py check <Iteration>
   ```
   Requires: `verify.md` Metadata and Conclusion both show `Overall result: Passed` and `Verification execution: Complete`, `code_snapshot.py --check` passes, and HEAD is on the bound feature branch. If any check fails, STOP—do NOT run Verify or repair defects.
3. `git add` ONLY the source, test, config, target `.sdd/<Iteration>/` artifacts (excluding gitignored `plan-view.html`), and relevant `.memory/` updates belonging to this wave. NEVER stage unrelated working-tree files.
4. Create the Baseline commit (in English summary):
   ```text
   python .agents/skills/sdd-baseline/scripts/baseline.py create <Iteration> --type <feat|fix|docs|refactor|chore> --plans <P01[,P02]> --summary "<short English summary>"
   ```
   The script enforces `--check-staged`, writes `.sdd/<Iteration>/baselines.md`, and commits the wave cleanly as `b<M>`.
5. Do NOT auto-push unless the user explicitly requested pushing the feature branch in the same command (if pushing, use ordinary `git push` / `git push -u origin <branch>`; NEVER force push).
6. Update `.memory/context.md` (in English): keep the Iteration `In Progress` with the new `b<M>` and commit hash, log a `baseline` activity, and set Next Action to awaiting user choice between `$sdd-plan <NNN>` (append next wave) or `$sdd-delivery <NNN>` (final delivery).

### B. List Baselines (`$sdd-baseline list 001`)

Run:
```text
python .agents/skills/sdd-baseline/scripts/baseline.py list <Iteration>
```
Summarize the current branch, Baseline sequence, covered Plan IDs, and commit hashes to the user.

### C. Roll Back to Baseline (`$sdd-baseline rollback 001 --to b1`)

1. Run `baseline.py list <Iteration>` and `git status --short`; confirm the target Baseline (`bK` or `base`) and any uncommitted changes with the user.
2. Execute ONLY after explicit user confirmation of the target:
   ```text
   python .agents/skills/sdd-baseline/scripts/baseline.py rollback <Iteration> --to <bK|base> --mode auto
   ```
   Append `--discard-working` (and `--clean-untracked` if needed) ONLY when the user explicitly authorized discarding uncommitted work.
3. Update `.memory/context.md` (in English): record rollback target, archive ref or revert commit, log a `baseline-rollback` activity, and set Next Action to `$sdd-plan <NNN>` for replanning.

## Completion Contract

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report in Simplified Chinese (unless requested otherwise): 1-sentence Baseline/rollback outcome (branch + `b<M>` or rollback target), any remaining issues/caveats in plain language (or "None"), and the next action—then STOP. Do NOT dump `.memory/` sync receipts or exhaustive file inventories, and do NOT auto-advance into `$sdd-plan`, `$sdd-implementation`, or `$sdd-delivery`.
