# Workflow & Stage Reference

Gantry-SDD organizes software changes into two explicit lanes—a staged **Iteration workflow** for substantial work and a lightweight **`$sdd-direct`** fast path for small bounded fixes—plus optional orchestration and override controls.

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/workflow-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/workflow-light.svg" />
  <img alt="Gantry-SDD End-to-End Workflow & Two-Speed Lifecycle" src="assets/workflow-dark.svg" width="100%" />
</picture>
</div>

---

## 1. Stage Summary

Ordinary conversation is **strictly read-only**. Code edits, SDD artifacts, commits, and pushes happen only after an explicit skill invocation:

| Skill | Responsibility | Stops Before |
|---|---|---|
| `$sdd-plan` | Bind feature branch, write Human Review Brief (`plan-index.md`) + Agent Specs (`plans/0N-*.md`), render `plan-view.html`, collect decisions, record wave approval | Implementation |
| `$sdd-implementation` | Implement approved active-wave Tasks and run implementation checks on the feature branch | Verify |
| `$sdd-verify` | Run fresh verification against requirements, Plans, working-tree SHA256 snapshots, and atomic trace evidence | Repair, Baseline, or Delivery |
| `$sdd-baseline` | Create (`b1..bN`), list, or safely roll back verified Git Baseline checkpoints on the feature branch | Next Plan wave or Delivery |
| `$sdd-delivery` | Auto-generate zero-token `delivery.md`, verify staged content matches verified code, commit remaining in-scope changes, and push the feature branch | Any new stage |
| `$sdd-direct` | Apply one bounded, low-risk change (`<= 3` files) in the main agent, run targeted checks, write `.sdd/direct/YYYY-MM-DD-<slug>.md`, and update `.memory/context.md` | Commit, push, deploy, or any SDD stage |

In Pi, invoke skills as `/skill:sdd-plan`, `/skill:sdd-implementation 001`, `/skill:sdd-verify 001`, `/skill:sdd-baseline 001`, `/skill:sdd-delivery 001`, `/skill:sdd-direct ...`, or `/skill:sdd-run 001`.

---

## 2. Iteration Layout & Plan Sizing

Each Iteration gets a repository-wide monotonic ID under `.sdd/`:

```text
.sdd/
  .trace/                  # Local gitignored atomic trace shards & working-tree watermark
  direct/
    YYYY-MM-DD-<slug>.md   # Lightweight records for $sdd-direct changes
  001-short-title/
    plan-index.md          # Human Review Brief + Branch & Baseline Ledger
    plan-view.html         # Derived offline HTML review workbench (gitignored)
    plans/
      01-<short-name>.md   # Agent Execution Spec (check [x] + deviation-only notes)
    evidence-ledger.jsonl  # Compiled atomic execution manifest (sdd_trace.py compile)
    verify.md              # Machine header/facts (sdd_stage.py) + semantic G1 checklist & verdict
    baselines.md           # Verified checkpoint ledger (when using $sdd-baseline)
    delivery.md            # Auto-generated zero-token delivery receipt (sdd_stage.py deliver-prep)
```

- **Lite vs. Full templates**: Small bounded Iterations (`1` Plan, `1-3` Tasks, `<= 3` affected code/test/config files, no new dependencies, migrations, cross-module refactors, security/public contract changes, or blocking Open Decisions) use the Lite templates under `.agents/skills/sdd-plan/assets/`. Larger changes use Full templates with architecture diagrams and option trees.
- **`spec.md` and `implement.md` are never used.** Requirements, decisions, impact, and Tasks stay inside concrete Plans.

---

## 3. Deterministic Stage CLI (`sdd_stage.py`)

Machine-verifiable facts, state queries, and mechanical actions are managed by `.agents/scripts/sdd_stage.py` with zero LLM tokens (and routed dynamically per repository by the global AGY side-pane plugin `~/.gemini/config/plugins/gantry-sdd/`, installed via `sdd-sync --install-global` or `--install-agy-plugin`, with 1-click multi-repo switching and cross-repo send protection):

```bash
python .agents/scripts/sdd_stage.py status --json
python .agents/scripts/sdd_stage.py plan-init <short-title> --json
python .agents/scripts/sdd_stage.py plan-render <NNN> --theme auto --open
python .agents/scripts/sdd_stage.py plan-open <NNN> --json
python .agents/scripts/sdd_stage.py plan-approve <NNN> --waves P01,P02 --json
python .agents/scripts/sdd_stage.py verify-prep <NNN>
python .agents/scripts/sdd_stage.py verify-finalize <NNN> --result Passed --execution Complete
python .agents/scripts/sdd_stage.py deliver-prep <NNN> --type feat --summary "concise summary" --check-staged
python .agents/scripts/sdd_stage.py deliver-exec <NNN> --files <f1> <f2> --type feat --summary "concise summary" --push --json
```

Key guarantees:
- `status --json` deterministically computes the 5 workflow states (`idle`, `plan_review`, `running`, `verified`, `drift_or_failed`), 4-stage progress, wave/task completion, blocking Open Decisions, snapshot freshness, default-selected vs. excluded working-tree files, baselines, and history.
- `plan-approve` refuses approval while any blocking Open Decision exists, leaves locked `Baselined (bN)` waves untouched, updates selected unlocked waves + `plan-index.md` to `Approved`, and re-renders `plan-view.html`.
- `verify-prep` compiles the atomic trace ledger, captures HEAD + working-tree code SHA256 + Plan SHA256 via `code_snapshot.py`, and writes the machine header/facts block in `verify.md` while preserving existing semantic sections on re-runs.
- `verify-finalize` refuses `Passed` if execution is `Incomplete` or if any tracked/untracked code or Plan file drifted since `verify-prep`.
- `deliver-prep` re-verifies branch safety, snapshot freshness, and staged content (`--check-staged`), then auto-generates `delivery.md` (agents never hand-author `delivery.md`).
- `deliver-exec` executes zero-token selective delivery: rejects protected branches, stale snapshots, and unexpected pre-staged files; stages only the explicitly selected files + auto-generated `delivery.md` + updated `.memory/context.md`; passes `check_iteration_delivery.py --check-staged`; commits; and optionally runs a non-force `git push -u origin <branch>` (`--push` vs. `--commit-only`).

---

## 4. Multi-Baseline Checkpoints & Safe Rollback

Large Iterations evolve across waves (`P01`, `P02`, ...) on a dedicated feature branch (`feat/sdd-<NNN-short-title>`):

```bash
python .agents/skills/sdd-baseline/scripts/baseline.py branch 001 --create
python .agents/skills/sdd-baseline/scripts/baseline.py check 001 --check-staged
python .agents/skills/sdd-baseline/scripts/baseline.py create 001 --type feat --plans P01 --summary "wave 1"
python .agents/skills/sdd-baseline/scripts/baseline.py list 001
python .agents/skills/sdd-baseline/scripts/baseline.py rollback 001 --to b1 --mode auto
```

Safety guards:
- Creation and rollback are strictly blocked on protected branches (`main`, `master`, `develop`, `release*`, `production`).
- Before discarding working changes, diffs are backed up under `.git/sdd-backups/`.
- Unpushed local commits are archived under `refs/sdd-archive/...` before reset; already-pushed commits roll back non-destructively via `git revert` (never force-push).

---

## 5. Direct Fast Path (`$sdd-direct`)

Use `$sdd-direct` for small, well-scoped, low-risk fixes (`<= 3` business/test/config files; no new dependencies, migrations, cross-module refactors, public contract breaks, or unresolved design decisions):

- Invoke directly (`$sdd-direct fix ...`) or approve an interactive proposal surfaced after read-only diagnosis (which discloses proposed files, current branch status, and commit/deployment impact).
- Runs in the main agent, runs targeted checks, writes `.sdd/direct/YYYY-MM-DD-<short-slug>.md`, updates `.memory/context.md`, and stops before committing or pushing.

---

## 6. Continuous Loop (`$sdd-run`) & Native Goals

After approving an Iteration, invoke `$sdd-run 001` once to authorize **Implementation -> Verify -> in-scope repair -> Verify** until fresh verification passes or a genuine stopping condition is reached:

| Intent | Example | Completion Boundary |
|---|---|---|
| Implement one stage | `$sdd-implementation 001` | Implementation acceptance and backfill |
| Implement under a Codex Goal | `/goal $sdd-implementation 001` | The same single stage |
| Run repair/verify loop under Codex Goal | `/goal $sdd-run 001` | Current Iteration Verify Passed |
| Run the same loop under Pi Goal | `/goal Run SDD Iteration 001 using the sdd-run skill` | The same Iteration result |

`sdd-run` never approves Plans, creates Baselines, commits, or pushes. Inside `$sdd-run`, `.memory/context.md` is updated once at loop exit rather than between every inner stage. See `.agents/skills/sdd-run/SKILL.md` and `.agents/skills/sdd-run/references/goal-execution.md`.

---

## 7. Optional Sub-Agent Delegation (`$sdd-agents`)

All stages and plain `$sdd-run` execute in the current main agent by default. Lightweight read-only exploration (`Explorer`) may be used transparently during discovery.

To opt into write-capable `Worker` sub-agents or fresh-context `Verifier` auditing, explicitly pair `$sdd-agents`:

```text
$sdd-agents $sdd-implementation 001
$sdd-agents $sdd-verify 001
$sdd-agents $sdd-run 001
```

`$sdd-agents` enforces Spawn Gate, Single-Writer ownership (Workers never edit Plans or `.memory/`), isolated/shared workspace discipline, Integration Gate, capability-tier routing, and 2-round repair convergence. Baseline and Delivery always stay in the main agent.

---

## 8. Escape Hatch (`$sdd-root`)

Explicit user invocation of `$sdd-root <task>` (or Pi `/skill:sdd-root <task>`) grants task-scoped authority over SDD workflow gates for that single task. Agents never self-trigger or proactively recommend `$sdd-root`.

---

## 9. Repository Memory (`.memory/`)

Every new session bootstraps from two tracked files if present:

- `.memory/context.md`: bounded rolling handoff state (`<= 8` recent activity entries, active blockers only).
- `.memory/project-map.md`: current implemented technology stack and directory map.

Clean starter templates live in `.agents/skills/sdd-memory/assets/*.template` so new repositories auto-bootstrap without inheriting starter history, and upgrades never overwrite downstream memory. See `.agents/skills/sdd-memory/SKILL.md`.
