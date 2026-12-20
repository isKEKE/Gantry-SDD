---
name: sdd-delivery
description: Deliver one explicitly named SDD Iteration whose formal verification passed by writing the delivery report, committing only in-scope changes, and pushing the current branch. Do not plan, implement, or repair.
disable-model-invocation: true
---

# SDD Delivery

Write the final English delivery record (`delivery.md`) for an Iteration whose formal verification passed, then safely commit and push ONLY in-scope changes. Explicit user invocation of this skill authorizes those two Git operations, but NEVER authorizes force push or bundling unrelated working-tree changes.

## Delivery Gates & Zero-Token Receipt

1. Resolve the direct `.sdd/` subdirectory using the user's exact Iteration name or unique 3-digit ID. Ask if ambiguous—NEVER guess by recency.
2. Fully read `.agents/skills/sdd-memory/SKILL.md` and execute its **Delivery** contract silently before staging/committing.
3. Read `AGENTS.md`, `.memory/context.md`, `.memory/project-map.md`, target `plan-index.md`, `verify.md`, and `git status`.
4. Proceed ONLY when `verify.md` explicitly records `Overall result: Passed` and `Verification execution: Complete`. STOP on `Failed`, `Blocked`, missing reports, or contradictory evidence—Delivery NEVER runs Verify or repairs defects.
5. Separate Iteration changes from pre-existing or unrelated working-tree changes. If they cannot be separated safely, STOP before staging/committing and ask the user. NEVER stash, discard, or commit unrelated files.
6. **NEVER hand-author `delivery.md`**. Run one unified gate + receipt command:
   ```text
   python .agents/scripts/sdd_stage.py deliver-prep <Iteration> --type <feat|fix|docs> --summary "<short English summary>"
   ```
   (Use `python3` on POSIX where needed.) This enforces the non-protected feature-branch guard, compiles `evidence-ledger.jsonl`, verifies `verify.md` (`Passed` + `Complete`) and `code_snapshot.py --check`, auto-generates `.sdd/<Iteration>/delivery.md` deterministically (0 LLM tokens), and runs `check_iteration_delivery.py`.

## Commit & Push

Stage ONLY source, test, config, target `.sdd/<Iteration>/` artifacts (including auto-generated `delivery.md` and `evidence-ledger.jsonl` when present, excluding gitignored `.sdd/*/plan-view.html` and `.sdd/.trace/`), and relevant `.memory/` updates belonging to this Iteration. If prior `$sdd-baseline` commits (`b1..bN`) already committed all code changes on the feature branch, this closing commit captures only final `delivery.md`, latest `verify.md`, `evidence-ledger.jsonl`, and `.memory/` handoff updates, and pushes the full feature branch with its Baseline chain.

Select commit type from:
- `docs`: documentation or SDD artifacts only;
- `feat`: new capability;
- `fix`: defect repair.

If the type cannot be uniquely determined from the approved Goal/Scope, ask the user first. Commit in English with two `-m` messages:
```text
git commit -m "sdd(<NNN>): <type> <short English description>" -m "<English delivery description>"
```
where `<NNN>` is the Iteration's 3-digit ID.

After staging and BEFORE committing, re-run with `--check-staged` so the staged scope is verified, reflected in `delivery.md`, and re-staged cleanly in one command:
```text
python .agents/scripts/sdd_stage.py deliver-prep <Iteration> --type <feat|fix|docs> --summary "<short English summary>" --check-staged
```
STOP if partial staging causes the Git index to diverge from the verified working tree—verified evidence for one file version CANNOT authorize committing another. Track both `.memory/` files normally—NEVER use `git add -f` or ignore workarounds.

After committing, run ordinary `git push` (or `git push -u origin <current-branch>` if no upstream exists). NEVER force push, rewrite history, switch branches, or auto-open a PR. If credentials, remote settings, branch protection, or network errors block push, preserve the local commit, report exact error and retry command, and NEVER claim delivery succeeded.

## Completion Contract

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report to the user **in Simplified Chinese** (unless requested otherwise):
- 1-sentence delivery outcome (pushed branch);
- Any remaining real risks, live smoke checks, or post-merge actions explained clearly in plain human language (or "None");
- Next action (e.g., merge PR / run live smoke)—then STOP. Do NOT dump `delivery.md`/`verify.md` paths, commit/snapshot SHA hashes, file-by-file lists, `.memory/` sync receipts, or unrelated worktree disclaimers.
