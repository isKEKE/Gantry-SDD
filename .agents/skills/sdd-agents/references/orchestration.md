# SDD Agent Orchestration

Read this reference whenever `$sdd-agents` is explicitly invoked to delegate `Worker`, `Verifier`, or `$sdd-agents $sdd-run` loops. All dispatch briefs and internal sub-agent handoffs MUST be written in English.

## 1. Pre-Dispatch Guards (SDD v2 Aligned)

1. Confirm target Iteration resolves uniquely, active-wave Plans are `Approved`, and zero blocking Open Decisions remain.
2. If `plan-index.md` declares a feature branch, run before dispatching ANY write task:
   ```text
   python .agents/skills/sdd-baseline/scripts/baseline.py branch <Iteration> --check
   ```
   NEVER dispatch a `Worker` on protected branches (`main`, `master`, `develop`, `release*`, `production`) or on the wrong branch.
3. Strictly separate the **Active Wave** from locked **`Baselined (bN)`** waves. Unless explicitly authorized by the active approved Plan, locked Baseline outputs are read-only for Workers.
4. Apply the **Spawn Gate**: Do NOT artificially split Lite Plans, tightly sequential tasks, or tasks sharing core files—run them directly in the main agent. Dispatch Workers ONLY when clearly disjoint write boundaries or high-noise independent work justify isolation.

## 2. Single-Source-of-Truth Dispatch (Pointer + Boundary + Delta)

Repository files (`AGENTS.md`, `.memory/*`, `plan-index.md`, `plans/0N-*.md`, and `git`) are the **Single Source of Truth (SSOT)**.

- Pass ONLY a thin brief using [worker-brief.md](../assets/worker-brief.md) or [verifier-brief.md](../assets/verifier-brief.md): source-of-truth pointers, explicit write boundaries, workspace isolation mode, and delta facts not yet in the Plan (runtime state, Human evidence, or a targeted failure baseline).
- **NEVER copy full Plan text, NEVER paste long `git diff` blocks, and NEVER pre-run `code_snapshot.py` in the main agent to paste hashes into a Verifier brief**; each sub-agent reads repository facts directly in its fresh context.
- Sub-agents MUST NEVER recursively spawn additional sub-agents.

## 3. Single-Writer & Dual-Mode Workspace Isolation

### Single-Writer Rule (Unlocks Within-Plan Parallelism)

- `Worker` MUST NEVER modify `plan-index.md`, `plans/0N-*.md`, or `.memory/*`.
- Therefore, **multiple Tasks inside the same Plan MAY run in parallel whenever their code/test write sets are strictly disjoint and dependency-free**. Tasks touching overlapping files or sharing dependencies stay in one Worker or run sequentially across waves.

### Workspace Isolation Modes (Auto-Selected by Host Capability)

- **Mode A — Isolated workspace (preferred)**: When the host natively supports per-subagent worktree / `branch` / `share` workspaces, assign each parallel Worker its own isolated workspace so it can edit and run targeted checks safely; the main agent audits and merges changes into the feature branch.
- **Mode B — Shared workspace (fallback)**: When the host shares one working tree, enforce strictly disjoint write sets AND restrict concurrent Workers to **local file-scoped static/targeted checks only—NEVER run competing global builds, full test suites, or shared build-artifact/DB mutations concurrently**; defer global build and cross-module tests to the main agent's Integration Gate.

## 4. Concurrency, Async Waiting & Failure Convergence Guardrails

- **Concurrency**: Size dynamically from genuinely independent slices; default cap of **≤ 3 concurrent Workers** so integration overhead never outweighs parallelism.
- **Async waiting**: Use native host wait/notification mechanisms after dispatch—do NOT poll `git diff` or run repetitive checks while sub-agents are executing.
- **Real limits first**: Honor actual user- or host-configured step, time, and quota limits; do NOT invent arbitrary dollar thresholds.
- **Failure classification & convergence cap (max 2 sub-agent repair rounds per defect)**:
  - **Implementation defect**: Dispatch a focused repair specifying exact failing Check ID, observed error, single behavior to fix, pass criteria, and original write boundary (NEVER send vague "try again / continue" retries or resend a broad task). Round 1 may reuse the original Worker (if its approach was sound) or spawn a fresh one; if the same check fails a 2nd time, escalate to a **fresh context + strong-reasoning tier**. **If still unresolved after 2 sub-agent repair rounds, STOP dispatching Workers and take over directly in the main agent**, or escalate with attempt evidence and ruled-out paths to Human.
  - **Routine technical choice within approved constraints**: Main agent decides and logs rationale—do NOT interrupt Human for Worker questions.
  - **Self-contradictory Plan or scope/requirement/dependency expansion**: STOP immediately and return to Human Review.
  - **External environment, credentials, rate limits, or quota exhaustion**: STOP immediately and report truthful operational state and partial outputs—NEVER spin blindly.

## 5. Main-Agent Integration Gate

After every Worker wave returns and BEFORE advancing or calling formal Verify, the main agent MUST personally execute:

1. **Boundary & conflict audit**: Confirm every Worker's changed files lie strictly inside its allowed write paths, preserve locked `Baselined (bN)` outputs, and exclude unrelated working-tree changes.
2. **Merge & interface alignment**: In isolated-workspace mode, integrate edits into the bound feature branch and resolve cross-module imports, types, or contract seams.
3. **Integration acceptance**: Run the minimum sufficient deterministic build/test suite covering cross-module interactions (and all deferred global checks under shared-workspace mode).
4. **Single-writer backfill**: Once acceptance passes, the main agent updates `plans/0N-*.md` checkboxes (`[x]`), Actual files, Implementation notes, and Validation evidence, then executes the `sdd-memory` Implementation contract.

## 6. Closed-Loop Coordination with `$sdd-run`

When the user explicitly invokes `$sdd-agents $sdd-run <NNN>`, authorization covers sub-agent use across the entire loop:

1. **Implementation**: Apply Spawn Gate to decide between direct main-agent implementation or Worker delegation + Integration Gate.
2. **Verify**: Dispatch a fresh-context `Verifier` (distinct from every Worker in this wave) to independently audit, capture/recheck `code_snapshot.py` in its own workspace, and author English `verify.md`; the main agent reviews and executes the Verify memory contract.
3. **`Failed` repair loop**: If Verify returns `Failed` within approved scope, mark current `verify.md` verdict as `Not run` (preserving historical round records), revert invalidated Tasks to `[ ]`, run focused repair (subject to the Section 4 2-round per-defect cap), pass Integration Gate, and dispatch another fresh `Verifier`.
4. **Stage return does NOT close a Goal**: A sub-agent finishing a stage returns to the orchestrator only; close the run/Goal ONLY when a fresh `Verifier` records a snapshot-valid `Passed` + `Complete` verdict (or a genuine stop condition triggers).
