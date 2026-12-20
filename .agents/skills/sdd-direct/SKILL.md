---
name: sdd-direct
description: Execute one explicitly authorized, small, low-risk change directly in the main agent without full SDD stages, run targeted checks, write a lightweight trace record under .sdd/direct/, and update repository memory. Route broad, risky, or unconverged work to $sdd-plan.
disable-model-invocation: true
---

# SDD Direct

`$sdd-direct` is the **only** fast-path channel (other than explicit `$sdd-root`) for applying a small, clear, low-risk repository change without running the full `$sdd-plan` -> `$sdd-implementation` -> `$sdd-verify` -> `$sdd-delivery` lifecycle. It executes strictly in the current main agent, runs targeted checks, writes a lightweight single-file trace record under `.sdd/direct/`, and updates `.memory/` handoff state.

## Authorization Gate

Activate `$sdd-direct` ONLY when ONE of the following is true:

1. **Explicit invocation**: The user directly invokes `$sdd-direct` (or `/skill:sdd-direct` in Pi) for a specific task.
2. **Confirmed interactive proposal**: After read-only diagnosis or discussion, the main agent presents the root cause, proposed files, current Git branch status, and any remote/commit impact via the host interactive question tool (e.g., `ask_question` / `ask_user_question`, or concise numbered choices in chat when no dedicated tool exists), and the user explicitly selects the `$sdd-direct` option. That selection counts as explicit scoped authorization for that single bounded task.

Hard red lines:

- NEVER self-trigger `$sdd-direct` from a bug report, symptom question, screenshot, or general requirement discussion. Ordinary conversation stays strictly read-only until authorized.
- NEVER treat `$sdd-direct` as an implicit fallback for `$sdd-implementation` on an active SDD Iteration, and NEVER chain into `$sdd-plan`, `$sdd-verify`, `$sdd-baseline`, `$sdd-delivery`, or `$sdd-root`.
- NEVER dispatch write-capable `Worker` or audit `Verifier` sub-agents under `$sdd-direct`.

## Eligibility & Escalation Boundaries

Proceed with `$sdd-direct` ONLY when ALL of the following hold:

- The target outcome and fix are concrete, cohesive, and low risk, with a locally observable acceptance check;
- The change touches **at most 3 business/test/config files** (excluding the `.sdd/direct/` record and `.memory/*`);
- NO new dependencies, NO cross-module refactor, NO persistent schema or data migration, NO public API/contract breaking change, NO authentication/security/permission model change, and NO unresolved product or design decision.

If inspection shows the task violates any boundary—or if scope expands after work begins—STOP at a safe checkpoint, explain why it exceeds `$sdd-direct`, and recommend `$sdd-plan` (Lite or Full). Do NOT start `$sdd-plan` automatically.

## Branch & External Side-Effect Guards

Before editing any file, inspect `git status`, current branch, `HEAD`, and `.memory/context.md`:

- **Protected or closed-Iteration branch guard**: If currently on a protected branch (`main`, `master`, `develop`, `release*`, `production`) OR on an already-closed SDD feature branch (`Active Iteration: None` on `feat/sdd-*`), surface the branch state clearly before editing (in the interactive confirmation prompt, or by pausing if discovered after invocation) so dirty changes do not silently pollute a protected or already-delivered branch.
- **No implicit commit, push, or remote deployment**: `$sdd-direct` authorizes local file edits, targeted local verification, `.sdd/direct/` recording, and `.memory/` updates. It does **NOT** implicitly authorize `git commit`, `git push`, or remote/production deployment (e.g., SSH/SCP file sync or container rebuild/restart) unless the user explicitly approved those actions as part of the `$sdd-direct` authorization.
- Preserve all unrelated working-tree changes and never stage, stash, or discard them.

## Execution Workflow

1. Fully read `.agents/skills/sdd-memory/SKILL.md` and prepare to execute its **Direct Task (`$sdd-direct`)** contract.
2. Read `AGENTS.md`, `.memory/context.md`, `.memory/project-map.md`, and this skill's `assets/direct-record.md`.
3. Inspect the target files, related tests, and current `git status` / `git diff`.
4. Apply the smallest cohesive change within the authorized scope, respecting the repository Language contract (English identifiers, comments, docstrings, test names, and operational logs).
5. Run narrow, relevant checks (linter, targeted unit tests, or smoke validation) and capture real command outputs. Never claim formal `$sdd-verify`.
6. **Mandatory Lightweight Trace Record**: Always write a new single-file record at:
   ```text
   .sdd/direct/YYYY-MM-DD-<short-slug>.md
   ```
   - Use today's local date and a concise lowercase ASCII kebab-case slug starting with a letter (e.g., `.sdd/direct/2026-12-11-sse-restart-last-event-id.md`).
   - If that filename already exists, append `-2`, `-3`, etc. NEVER overwrite an unrelated record and NEVER allocate a formal `NNN-short-title` Iteration directory.
   - Follow `assets/direct-record.md` strictly: keep Markdown headings, field labels, status enums (`NEW`/`MOD`/`DEL`), file paths, symbols, and commands in **English**; write Problem & Change, file summaries, and risk notes in concise **Simplified Chinese** (unless the user explicitly requested another language).
   - Explicitly record `Direct check only — not formal $sdd-verify`, accurate `Commit status`, and real `External / deployment impact` (including any live-vs-HEAD drift).
7. Execute the loaded `sdd-memory` **Direct Task (`$sdd-direct`)** contract:
   - Append one `YYYY-MM-DD — direct: <outcome>; .sdd/direct/<file>.md` entry to `.memory/context.md` (pruned to <= 8 entries);
   - Update or clear any `Open Decisions and Blockers` in `.memory/context.md` resolved or materially affected by this task;
   - Update `.memory/project-map.md` ONLY if the implemented technology stack or directory structure actually changed.

## Completion Contract

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report to the user in **Simplified Chinese** (unless requested otherwise):

- 1-sentence outcome (what was fixed/changed, noting direct check only—not formal `$sdd-verify`);
- Any real residual risk, caveat, uncommitted/protected-branch status, or deployment drift explained clearly in plain language (or "None");
- Next action—then STOP. Do NOT echo `.memory/` sync updates, dump `ev:`/SHA hashes, or transcribe full command logs.
