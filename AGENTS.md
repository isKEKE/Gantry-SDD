# Agent Instructions

This repository uses **Gantry-SDD**, an explicitly invoked Spec-Driven Development (SDD)
workflow implemented by explicit stage and checkpoint skills:

- `$sdd-plan` — create, revise, incrementally extend, or approve an Iteration Plan (with feature-branch binding, Human Review Brief, and HTML Plan view).
- `$sdd-implementation` — implement one approved Iteration wave.
- `$sdd-verify` — verify one implemented Iteration wave.
- `$sdd-baseline` — create, list, or safely roll back verified Git Baseline checkpoints (`b1..bN`) on the Iteration's feature branch without closing the Iteration.
- `$sdd-delivery` — write Delivery, commit remaining in-scope closing changes, and push the verified Iteration branch.
- `$sdd-direct` — execute one explicitly authorized, small, low-risk change directly in the main agent with targeted checks, a lightweight record under `.sdd/direct/`, and memory handoff.

`$sdd-run` is an explicit orchestration entrypoint, not a fifth stage. For one
approved Iteration it authorizes Implementation → Verify → in-scope repair →
Verify until current evidence passes or a genuine stopping condition is met.
It does not approve Plans, create Baseline commits, invoke Delivery, or authorize commit/push.

## Stage execution defaults

Only an explicit user invocation of `$sdd-root` (or Pi's `/skill:sdd-root`)
activates [SDD Root](.agents/skills/sdd-root/SKILL.md). Within that task's
scope, its authority takes precedence over repository SDD workflow rules,
including stage gates, artifacts, and delegation defaults.

- Plan, Implementation, Verify, Baseline, Delivery, `$sdd-direct`, and `$sdd-run`
  run in the current main-agent context by default. Invoking a stage or direct
  skill alone never starts write-capable `Worker` or audit `Verifier`
  sub-agents (`$sdd-direct`, Baseline, and Delivery never delegate).
- Lightweight read-only exploration (`Explorer`) during requirement discussion
  or large `$sdd-plan` discovery has no write side effects and may be used
  transparently by the main agent per host capability (strictly read-only;
  never clarifies requirements directly with Human or writes code/Plan/Memory).
- `$sdd-agents` is the explicit opt-in for write-capable `Worker` delegation,
  fresh-context `Verifier` auditing, and multi-agent `$sdd-run` loops
  (`$sdd-agents $sdd-implementation`, `$sdd-agents $sdd-verify`, or
  `$sdd-agents $sdd-run`). It owns delegation mechanics (Spawn Gate,
  Single-Writer / workspace isolation, Integration Gate, capability-tier
  routing, fallback, and repair convergence) in `.agents/skills/sdd-agents/`;
  the paired stage or runner still owns its requirements, gates, and lifecycle.
  Baseline and Delivery always remain with the main agent.
- Goal mode and plain `$sdd-run` do not authorize write/audit sub-agents;
  pairing `$sdd-agents $sdd-run <NNN>` authorizes Worker/Verifier delegation
  across that loop. Routine technical choices within approved constraints
  belong to the main agent; only decisions beyond its authority go to Human.

## Session bootstrap

Before the first repository-specific response in every new session, read
`.memory/context.md` and `.memory/project-map.md` if they exist (missing files
in a new repository are non-fatal). If both files are already present in the
active context, do not reread them on every turn.

`.agents/skills/sdd-memory/SKILL.md` is the single authority for how these two
files are initialized from `.agents/skills/sdd-memory/assets/*.template` when
absent, populated, pruned, and updated. Every SDD stage and `$sdd-direct` must
load it before touching memory. Other direct repository maintenance (such as
`$sdd-root` or explicit template upkeep) loads it when changing the implemented
technology stack, directory structure, operational/blocker state, or SDD rules.

## Default conversation

Ordinary conversation (requirement discovery, bug diagnosis, symptom questions,
feasibility checks, and design comparisons) is **strictly read-only** for
repository code/config and remote deployments. Help the user inspect relevant
files, diagnose root causes, compare implementation and validation paths,
consult documentation, and surface open decisions, but NEVER edit repository
files, trigger remote deployments, or create SDD artifacts merely from a
discussion or bug report.

Skipping full SDD stages for a small, bounded, low-risk change is allowed ONLY
through explicit `$sdd-direct` (or explicit `$sdd-root`):

- **Interactive `$sdd-direct` gate**: If the user has NOT explicitly invoked
  `$sdd-direct` (or `$sdd-root`), and read-only diagnosis/discussion yields a
  concrete, small, low-risk fix that meets `.agents/skills/sdd-direct/SKILL.md`
  eligibility—and the user has not asked to hold off editing—stop after
  reporting the findings and ask via the host interactive question tool (e.g.,
  `ask_question` / `ask_user_question`; or concise numbered choices in chat
  when no dedicated tool exists) whether to execute `$sdd-direct`, run
  `$sdd-plan` (Lite/Full), or stay analysis-only.
- Every `$sdd-direct` proposal MUST disclose: proposed files, concise change
  summary, current Git branch (explicitly noting protected branches or
  already-closed SDD branches), and whether any remote deployment or Git commit
  is involved.
- Selecting the `$sdd-direct` option in that prompt counts as explicit scoped
  authorization for `$sdd-direct` on that single task only: load
  `.agents/skills/sdd-direct/SKILL.md`, execute locally within bounds, write a
  lightweight record under `.sdd/direct/YYYY-MM-DD-<short-slug>.md`, and update
  `.memory/context.md`. Never propose `$sdd-direct` for broad, risky, or
  unconverged work (recommend `$sdd-plan` instead), and never proactively
  recommend `$sdd-root`.

SDD stages also run directly in the main agent by default. Use `$sdd-agents`
for explicit Worker/Verifier delegation, usage explanations, or dispatch-brief
inspection; only its delegation mode starts Worker/Verifier sub-agents.

Never infer an SDD stage or advance to the next stage from approval or Goal
mode alone. Standalone stages require their own explicit invocation. The only
continuous-execution exception is an explicit `$sdd-run` invocation, or an
equally explicit request to implement, verify, and repair one named Iteration
until verification passes; load `.agents/skills/sdd-run/SKILL.md` for that
request. Under this authorization, stage completion returns to the runner
instead of requiring another user message. Stage gates and evidence standards
still apply. Do not create standalone `spec.md` or `implement.md` files.

When any SDD invocation runs under an active native Goal, read
`.agents/skills/sdd-run/references/goal-execution.md`. `/goal $sdd-run 001`
targets the whole loop; `/goal $sdd-implementation 001` targets only that stage.
Use the actual installed skill names; `$implement` is not a bundled alias.

## Harness adapters

Explicit invocation is configured across hosts: Codex uses each skill's
`agents/openai.yaml` with `allow_implicit_invocation: false`; Pi and
Antigravity (AGY) honor `disable-model-invocation: true` in `SKILL.md`. In Pi
use `/skill:sdd-plan`, `/skill:sdd-implementation`, etc., or explicitly name
the intended skill in a Goal and read its file. Quoting a skill name or
receiving hook feedback grants no stage authority. An authorized stage/run may
load its required support skills.

Three host adapters invoke the shared `.agents/scripts/check_repository.py` and `.agents/scripts/sdd_trace.py`:
- **Antigravity (AGY)**: `.agents/hooks.json` runs `check_repository.py --agy-stop` at `Stop` (blocking `.sdd/` naming errors continue at most once per turn via strict protojson; warning-only output never forces an extra turn) and `sdd_trace.py --agy-session-start` / `--agy-stop` (V1 repo-local atomic trace harvester + compact `SessionStart` live state card).
- **Codex**: `.codex/hooks.json` runs `check_repository.py --codex-stop` at `Stop` and `sdd_trace.py --codex-session-start` / `--codex-stop`; review/trust changed hooks through `/hooks`.
- **Pi**: `.pi/extensions/sdd-checks.ts` runs `check_repository.py` (notifications only) and `sdd_trace.py --pi-stop` (silent fail-open trace harvest) at `agent_settled`; reload Pi after changes.

None of these adapters starts an SDD stage or agent, performs Delivery, or
grants new authority. Delivery's target-specific gate is called explicitly by
`sdd-delivery`, never on every conversation turn.

## Atomic Trace Layer (V1) & Query CLI

Objective execution facts (file edits, command runs/exit codes, sub-agent parent-child links, compaction checkpoints, token totals, and external/manual workspace deltas detected via working-tree watermark) are captured automatically by repo-local `SessionStart` and `Stop` hooks into gitignored per-session shards under `.sdd/.trace/`.

- **Compile tracked audit manifest**: `.agents/scripts/sdd_stage.py` automatically invokes `python .agents/scripts/sdd_trace.py compile <Iteration>` during `verify-prep`, `verify-finalize`, and `deliver-prep` (or run it directly when needed) to deterministically compile `.sdd/<Iteration>/evidence-ledger.jsonl` with stable `ev:<NNN>#...` IDs (credentials redacted, real workspace paths preserved, excluded from `code_snapshot.py` code digests). `render_plan_view.py` automatically surfaces the compiled trace summary in `plan-view.html`.
- **Mandatory bounded read path**: To inspect execution history, provenance, or audit trails, ALWAYS use the bounded CLI (`summary`, `blame`, `timeline`, `query`, `show`) via `python .agents/scripts/sdd_trace.py`—NEVER read raw `.sdd/.trace/` JSONL shards directly into context.

## Stage Output & Automation Contract

This contract is **repository-scoped to SDD projects only** (never applied to global rules or non-SDD workspaces) and strictly separates **Deterministic Engineering**, **Agent Semantic Records**, and the **Human Control Plane**:

1. **Deterministic engineering via `sdd_stage.py` (0 LLM tokens for machine facts)**:
   - Use `python .agents/scripts/sdd_stage.py` (`plan-init`, `plan-render`, `verify-prep`, `verify-finalize`, `deliver-prep`) instead of chaining piecemeal scripts or hand-transcribing hashes, file lists, command tables, or `delivery.md`.
   - `verify.md` machine headers, snapshots, and changed-file/command facts are written by `sdd_stage.py`; the agent writes ONLY the semantic **G1 Checklist** (one concise line per G1 requirement/check to prevent skipped checks), **Issues Found**, **Unverified / Human Checks**, and **Verdict**.
   - `delivery.md` is auto-generated by `sdd_stage.py deliver-prep`—agents MUST NEVER hand-author `delivery.md`.
   - Implementation backfills in `plans/0N-*.md` check `[x]` and add a 1-line note ONLY on deviations or caveats (never duplicate `Actual` file inventories or command logs).
   - Inside `$sdd-run`, update `.memory/context.md` once at loop exit (passed, blocked, or stopped) rather than rewriting it between every inner stage.
2. **Mode separation — Exploration/Clarification vs. Stage Completion**:
   - **Exploration, requirement clarification, architecture discussion, and root-cause debugging**: NEVER compress into a terse template. Explain thoroughly—what it is, why it happens, trade-offs, risks, and options—so the human builds a complete mental model.
   - **SDD Stage Completion replies** (`$sdd-plan`, `$sdd-implementation`, `$sdd-verify`, `$sdd-baseline`, `$sdd-delivery`, `$sdd-run`, `$sdd-direct`): Keep chat output strictly on the **Human Control Plane**:
     1. **Outcome**: 1 sentence stating pass/fail/state.
     2. **Issues / Unverified / Decisions Needed**: Explain every real defect, gap, manual/live check, or pending decision **clearly in plain human language** (never abbreviate away real problem context, and never dump opaque internal codes without plain-language meaning). If none exist, state "None".
     3. **Next Action**: 1–2 concrete next steps (in `$sdd-plan`, include the `plan-view.html` link as the review entry point).
   - **Prohibited noise in routine Stage Completion chat replies**: `ev:<NNN>#...` / `raw:...` pointers, HEAD/code/Plan SHA digests or commit hashes (except when troubleshooting an error or explicitly requested), exhaustive file-by-file change lists, bare internal IDs (`Rxx`/`Txx`/`P0x`/`VxxM`/`OD-xx`/`CD-xx`) without plain-language explanation, `.memory/` sync receipts, unrelated working-tree disclaimers, and prose recitations duplicating `plan-view.html`.

Verify evidence must contain the current code and Plan snapshot produced by
`sdd-verify/scripts/code_snapshot.py` (via `sdd_stage.py verify-prep` /
`verify-finalize`). Baseline creation, Delivery, and resumed runs recheck it;
missing/stale snapshots require fresh verification before accepting Passed.

## Shared boundaries

- Iterations live directly at `.sdd/<NNN-short-title>/`, for example
  `.sdd/001-user-login/`. Stage skills own identity resolution, artifact
  templates, and lifecycle details.
- Lightweight trace records for `$sdd-direct` changes live in the reserved
  directory `.sdd/direct/YYYY-MM-DD-<short-slug>.md` (never allocate a formal
  `NNN-short-title` Iteration directory for `$sdd-direct`; `.sdd/direct/` is
  excluded from `code_snapshot.py` code digests).
- Raw repo-local hook shards live under gitignored `.sdd/.trace/` (reserved by
  `check_iteration_names.py` and excluded from Git/snapshots); compiled per-Iteration
  audit manifests live at `.sdd/<NNN-short-title>/evidence-ledger.jsonl`.
- Each Iteration binds to a dedicated non-protected feature branch (default
  `feat/sdd-<NNN-short-title>`). Baseline commits and rollbacks are strictly
  blocked on protected branches (`main`, `master`, `develop`, `release*`,
  `production`); pushed commits are rolled back non-destructively via revert.
- `plan-index.md` is the Human Review Brief; concrete `plans/0N-*.md` files are
  the Agent Execution Specs. `.sdd/*/plan-view.html` is a gitignored derived
  visualization produced by `sdd-plan/scripts/render_plan_view.py` from the
  frozen template `sdd-plan/assets/plan-view-template.html` (Agents only fill
  Plan content or structured JSON—never hand-author HTML/CSS).
- Do not create business files at repository root unless they are recognized
  root-level configuration files.
- Prefer existing modules and minimal changes. New dependencies require
  explicit human approval.
- Follow the Language contract below for all SDD artifacts, code, and user replies.
- Preserve unrelated working-tree changes and never include them in an SDD
  commit.

## Language contract

CRITICAL LANGUAGE CONTRACT — strictly separate Agent-facing rules/records from
Human-facing Plan review and conversation:

- **Agent-facing rules, skills, and operational records (English)**: Repository
  instructions (`AGENTS.md`, `.agents/skills/**`), dispatch briefs
  (`worker-brief.md`, `verifier-brief.md`), verification and delivery records
  (`verify.md`, `delivery.md`, `baselines.md`), `.memory/*`, and Git commits /
  trailers MUST be written in English.
- **Code lexical boundary (English)**: Source identifiers, code comments,
  docstrings, test names, and operational logs MUST remain in English unless
  user-facing Chinese UI copy, fixtures, or localized domain strings are
  explicitly required.
- **Human-reviewed Plan & Direct prose (Simplified Chinese by default)**:
  Business prose inside `.sdd/<NNN>/plan-index.md`, `.sdd/<NNN>/plans/0N-*.md`
  (problem, solution, scope, Mermaid architecture labels, change-tree summaries,
  decisions, risks, task objectives, and acceptance descriptions — the single
  source of truth rendered directly into `plan-view.html`), and
  `.sdd/direct/*.md` (problem/change narrative, file summaries, and risk notes)
  MUST be written in concise Simplified Chinese, unless the user explicitly
  requests another language. Keep Markdown section headings, field labels,
  status enums (`Planned`, `Approved`, `Baselined (bN)`, `NEW`/`MOD`/`DEL`,
  `G1`/`G2`/`G3`), file paths, symbol names, CLI commands, and standard
  technical terms in English.
- **User-facing conversation (Simplified Chinese by default)**: All replies,
  summaries, decision prompts, and verification/delivery recaps presented to
  the user in chat MUST be in Simplified Chinese, unless the user explicitly
  requests another language.

## Optional Self-Improvement Integration

If the host environment provides a `self-improvement` skill and a `.learnings/`
directory, agents may optionally use them under these advisory-only boundaries:

### 1. Experience Retrieval

When a new SDD requirement is received:

- Search `.learnings/` for experiences relevant
  to the current requirement.
- Include pending, resolved, and other recorded
  experiences when relevant.
- Do not require approval to read or reference
  an experience.
- Prefer targeted retrieval over loading the
  entire learning history.

### 2. Experience Usage

Treat historical learnings as advisory evidence,
not mandatory instructions.

For each relevant learning:

- Understand its original context and evidence.
- Check whether its assumptions still apply.
- Compare it against the current codebase,
  requirements, and architecture.
- Use it to inform decisions when appropriate.
- Do not blindly reproduce historical solutions.
- Do not let historical learnings override
  current user requirements or approved plans.

### 3. Experience Capture

After a meaningful SDD task or stage:

- Use the self-improvement skill to identify
  valuable discoveries, corrections, and failures.
- Append reusable findings to `.learnings/`.
- Avoid duplicating existing entries.
- Do not record trivial or irrelevant events.
- Do not automatically promote learnings into
  AGENTS.md or modify other skills.

### 4. Boundaries

- Reading learnings does not authorize execution.
- Do not start additional SDD stages automatically.
- Do not modify approved plans without authorization.
- No learning is automatically a binding rule.
