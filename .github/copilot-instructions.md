# GitHub Copilot Instructions

This repository uses a conversation-first SDD workflow. Ordinary requirement
discussion, bug diagnosis, repository exploration, and design comparison are
strictly read-only and never edit code, deploy remote services, or create or
advance an Iteration.

Before the first repository-specific response in a new session, read
`.memory/context.md` and `.memory/project-map.md` if they exist. Before an SDD
stage or `$sdd-direct` reads or writes either file, it must fully load
`.agents/skills/sdd-memory/SKILL.md` (which initializes missing `.memory/*`
files from `.agents/skills/sdd-memory/assets/*.template` without overwriting
existing memory) and follow the matching memory contract.

The explicit SDD stage, checkpoint, and direct-change definitions live under `.agents/skills/`:

- `sdd-plan` (Human Review Brief + Agent Execution Spec + feature branch + `render_plan_view.py`)
- `sdd-implementation`
- `sdd-verify`
- `sdd-baseline` (verified `b1..bN` checkpoint commits and safe rollback on feature branches)
- `sdd-delivery`
- `sdd-direct` (explicit or interactively confirmed small, low-risk change + `.sdd/direct/YYYY-MM-DD-<short-slug>.md` trace record)

When the user explicitly invokes `$sdd-root`, follow
`.agents/skills/sdd-root/SKILL.md`. Its task-scoped authority takes precedence
over the SDD workflow rules below.

When the user explicitly requests one of these stages, follow only that skill's
`SKILL.md` and stop at its boundary. Approval or Goal mode alone never
authorizes chaining. An explicit `sdd-run` invocation, or an explicit request
to implement, verify, and repair one named approved Iteration until it passes,
loads `.agents/skills/sdd-run/SKILL.md` and authorizes only that loop. Stage
results return to the runner; Verify does not repair, and the runner does not
approve Plans or invoke Delivery/commit/push. Routine in-scope technical
choices belong to the main agent. Goal mode and plain `sdd-run` do not
authorize write/audit sub-agents; explicit delegation pairs `sdd-agents` with
`sdd-implementation`, `sdd-verify`, or `sdd-run` (lightweight read-only
exploration during discovery may be used transparently per host capability;
Baseline and Delivery always stay with the main agent). When running under an active native Goal, also read
`.agents/skills/sdd-run/references/goal-execution.md`.
Never create `spec.md` or `implement.md`, or select an Iteration by recency.
Iterations live directly under `.sdd/` as `<NNN-short-title>` directories;
stage-specific artifact templates live in the owning skill's `assets/` folder.
Small Plans may use the owning skill's Lite templates; identity, branch binding, approval and
R/T/V evidence gates are unchanged. Verify records HEAD/code/Plan fingerprints;
Baseline creation and Delivery recheck them (plus non-protected feature branch
and staged content) before committing. Derived `.sdd/*/plan-view.html` and raw
`.sdd/.trace/` shards are gitignored and never replace Markdown as the source of
truth. Compile tracked `.sdd/<Iteration>/evidence-ledger.jsonl` and automate deterministic
stage plumbing via `python .agents/scripts/sdd_stage.py` (`plan-init`, `plan-render`,
`verify-prep`, `verify-finalize`, `deliver-prep` — auto-generating `delivery.md`
with 0 LLM tokens and machine blocks in `verify.md`). Inspect history via
`python .agents/scripts/sdd_trace.py summary|blame|timeline|query|show` (never
read raw `.sdd/.trace/` shards directly). Keep exploration/clarification thorough,
and keep SDD Stage Completion chat replies strictly on the Human Control Plane
(1-sentence outcome, real issues/unverified checks/decisions in plain language,
next action — zero `ev:`/SHA/file-wall/`.memory/` bookkeeping noise).

For small, bounded, low-risk changes outside full SDD stages, use `$sdd-direct`
only after explicit user invocation or explicit confirmation to an interactive
proposal disclosing proposed files, current branch status, and any commit or
deployment impact. Never edit files or deploy directly during read-only
diagnosis. Every `$sdd-direct` run must write `.sdd/direct/YYYY-MM-DD-<short-slug>.md`
and update `.memory/context.md`. Prefer the existing project structure and
minimal changes; do not create business files at the repository root or add
dependencies without explicit approval; preserve unrelated working-tree changes.

Follow the Language contract in `AGENTS.md`: keep rules, skills, dispatch briefs,
`verify.md`, `delivery.md`, `baselines.md`, `.memory/*`, and code comments/identifiers
in English; write Human-reviewed Plan business prose (`plan-index.md` and
`plans/0N-*.md`, rendered directly to `plan-view.html`), `.sdd/direct/*.md`
change narratives, and user-facing chat responses in Simplified Chinese by
default unless requested otherwise.
