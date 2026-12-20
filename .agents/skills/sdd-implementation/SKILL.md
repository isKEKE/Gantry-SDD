---
name: sdd-implementation
description: Implement one explicitly named and approved SDD Iteration through its planned Tasks and acceptance checks. Do not perform Verify, Delivery, commit, or push.
disable-model-invocation: true
---

# SDD Implementation

Execute implementation, tests, and implementation acceptance against an approved concrete Plan. By default, this skill runs in the current main agent. Stop once implementation acceptance completes. When invoked by an explicitly authorized `sdd-run`, return the stage outcome to the runner without running Verify or closing the runner's Goal.

## Preconditions

1. Resolve the direct `.sdd/` subdirectory using the user's exact Iteration name or unique 3-digit ID. Ask if ambiguous—NEVER guess by recency.
2. Fully read `.agents/skills/sdd-memory/SKILL.md` and execute its **Implementation** contract during this stage.
3. Read `AGENTS.md`, `.memory/context.md`, `.memory/project-map.md`, target `plan-index.md`, all relevant concrete Plans, current Git status, and affected source/test files.
4. Require that the active wave's relevant Plans are `Approved` and all blocking Open Decisions are resolved. If `plan-index.md` declares a feature branch, run:
   ```text
   python .agents/skills/sdd-baseline/scripts/baseline.py branch <Iteration> --check
   ```
   to confirm you are on that non-protected branch. If approval is missing, the branch mismatches, the Plan is self-contradictory, or implementation requires expanding scope, STOP and return to Human Review.

## Execution Boundaries

- Implement approved active-wave Tasks in dependency order. Do NOT expand Plan scope, and do NOT alter outputs from locked historical `Baselined (bN)` waves unless explicitly authorized by the currently approved Plan.
- **Code lexical boundary**: Keep all source identifiers, code comments, docstrings, test names, and operational logs in English unless user-facing Chinese UI copy, test fixtures, or localized domain strings are explicitly required.
- For each Task, modify ONLY the source, test, config, and minimal Task checkbox allowed by the Plan. Upon completion, check `[x]` in `plans/0N-*.md` and add a concise 1-line `Deviation / Note` **ONLY** when implementation diverged from the Plan or hit a notable caveat. Do NOT transcribe `Actual` file inventories or command logs into `plans/0N-*.md` (Git and `evidence-ledger.jsonl` capture them deterministically).
- Run all unit/targeted acceptance checks defined by the Plan.
- Implementation tests and main-agent acceptance belong to Implementation—NEVER write `verify.md` or claim formal Verification has passed.
- NEVER create `implement.md`, and NEVER run Baseline commit, Delivery, `git commit`, or `git push`.

## Completion Contract

When all approved Tasks are complete, `[x]` checkboxes (plus any deviation notes) are synced, and minimum deterministic acceptance checks pass:

1. Standalone `$sdd-implementation`: complete the loaded `sdd-memory` **Implementation** memory contract silently; inside `$sdd-run`, defer `.memory/context.md` updates to loop exit.
2. Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report in Simplified Chinese (unless requested otherwise): 1-sentence outcome, any real deviations/issues/caveats explained in plain human language (or "None"), and the next action—then STOP. Do NOT dump file-by-file inventories, `ev:` pointers, SHA digests, or `.memory/` sync receipts. When invoked standalone, formal verification MUST wait for an explicit `$sdd-verify`; inside `sdd-run`, return control to the runner without a chat wrap-up.
