---
name: sdd-run
description: Run Implementation, Verify, and in-scope repair for one explicitly named approved SDD Iteration until verification passes or a genuine stop condition is met. Use only when the user explicitly requests this loop; excludes Plan approval and Delivery.
disable-model-invocation: true
---

# SDD Run

Allow a single explicit user authorization to run implementation, formal verification, and in-scope defect repair continuously for one approved Iteration. This skill handles **orchestration only**; stage preconditions, artifacts, evidence bars, and memory contracts remain owned by `sdd-implementation`, `sdd-verify`, and `sdd-memory`. Runs in the current main agent by default.

## Invocation & Authorization

```text
$sdd-run 001
$sdd-agents $sdd-run 001
/goal $sdd-run 001
```

- Enter this loop ONLY on explicit invocation of `$sdd-run` or an equally explicit request to implement, verify, and repair one named Iteration until verification passes. Invoking a single stage, approving a Plan, enabling Goal mode, or merely mentioning skill names NEVER grants loop authorization.
- Authorization covers repeated Implementation/Verify cycles strictly within the active approved wave without re-asking at stage handoffs or before each in-scope defect fix. It NEVER authorizes creating/revising/approving Plans, running `$sdd-baseline` (`create`/`rollback`), `$sdd-delivery`, `git commit`/`git push`, or expanding to other Iterations. If `plan-index.md` declares a feature branch, check that HEAD is on that non-protected branch before starting.
- If the user specifies Plan IDs, restrict implementation and repair strictly to those Plans after checking that their dependencies already have sufficient implementation evidence; do NOT silently add unselected Plans. Formal Verify still covers the entire Iteration. If unselected work is incomplete or a fix must touch unselected Plans, report the gap and request scope authorization—NEVER report partial Plan completion as Iteration `Passed` or shrink the verification target to close a Goal.
- Goal mode supplies continuation only, not SDD authorization. Inside an active Goal, read [Goal execution](references/goal-execution.md) and NEVER create or overwrite the active Goal. Without a Goal, run the same loop within the current turn without claiming cross-turn continuation.
- Plain `$sdd-run` runs in the main agent and NEVER starts Worker or Verifier sub-agents. When the user explicitly pairs `$sdd-agents $sdd-run <NNN>` (or explicitly enables multi-agent delegation in this run), load `sdd-agents`: authorization covers on-demand Workers (via Spawn Gate + Integration Gate) and a fresh-context Verifier per verification round across the loop, subject to write boundaries, the 2-round per-defect sub-agent repair cap, and the approved Plan scope.

## Startup & Resume

1. Fully read `.agents/skills/sdd-memory/SKILL.md`, then read `AGENTS.md`, both `.memory/` files, the target Iteration's `plan-index.md`, all concrete Plans, current `git status`/`git diff`, and any existing verification evidence.
2. Resolve the direct `.sdd/` subdirectory strictly by exact name or unique 3-digit ID; ask on missing, placeholder, or ambiguous IDs—NEVER guess by recency. Confirm the Iteration and involved Plans are `Approved` with zero blocking Open Decisions. If approval is missing, preserve state and report—NEVER self-approve.
3. Record original approved scope, selected Plan IDs (if any), pre-existing/unrelated edits, authorization source, and user/harness limits. Attributable prior implementation work may continue; clarify unattributable edits before touching them—NEVER discard, stash, or overwrite them. Do NOT invent token budgets if none were given, while honoring all configured limits. Note the run authorization, scope selection, and applicable limits in the concrete Plan's Implementation notes (without altering approved Goal/Scope/Approval) so resumes across sessions or harnesses stay auditable.
4. On resume, reconstruct progress strictly from real files, `git diff`, `python .agents/scripts/sdd_trace.py summary <Iteration>` (checking prior commands and any `external_edit` markers), Task backfills, and check outputs. Prior chat, `.memory/`, or stale `Passed` verdicts are leads only, NEVER proof that the current worktree passes. Execute only what is missing; if implementation is done, go directly to Verify. Before reusing any prior `Passed`, run:
   ```text
   python .agents/skills/sdd-verify/scripts/code_snapshot.py <Iteration> --check
   ```
   (Use `python3` on POSIX where needed.) If missing or mismatched, enter Verify—NEVER merely refresh digests to reuse stale conclusions.

## Execution Loop

1. **Implementation**: Load `sdd-implementation/SKILL.md`, implement approved Tasks in dependency order, check `[x]` (plus 1-line deviation notes only when needed), and finish implementation acceptance. Defer `.memory/context.md` writes to loop exit. Return control to this runner at stage end without asking the user to invoke Verify. If implementation acceptance is incomplete, stay in Implementation—NEVER fabricate formal pass.
2. **Verify**: Load `sdd-verify/SKILL.md`, run `sdd_stage.py verify-prep <Iteration>`, back-verify from original requirements and approved Plans, fill ONLY the semantic sections of `verify.md` (`G1 Checklist`, `Issues Found`, `Unverified / Human Checks`, `Verdict`), and run `sdd_stage.py verify-finalize`. Verify NEVER modifies code, tests, or Plans. Defer `.memory/context.md` writes to loop exit. Even when the main agent performed implementation, actively challenge failure hypotheses and rely strictly on verifiable evidence rather than implementation summaries.
3. **Dispatch by truthful verdict**:
   - **`Passed`**: End the run ONLY when evidence matches current diff, runtime environment, and snapshot `--check`, G1 evidence is sufficient, `Verification execution` is `Complete`, and G2/G3 dispositions follow Verify rules. Codex/Pi Goals and delegated runs enforce identical bars.
   - **`Failed`**: Map findings to Requirement, Plan/Task, Check ID, and failure evidence. If within the original approved & selected scope, formulate a focused repair target, re-enter Implementation, and then re-run Verify without re-asking for already granted repair authority. Uncheck (`[ ]`) any previously checked Task invalidated by a defect while keeping prior attempt records; re-check `[x]` only after repair and acceptance pass.
   - **`Blocked` / `Not run` draft**: Check whether authorized executable checks, environment recovery, or valid alternative evidence paths exist. Route `verification execution omission` back to Verify; route only code defects to Implementation repair. When external prerequisites, missing authority, or Human adjudication genuinely block progress, finish all independent checks first and then STOP.
4. **Attempt tracking & evidence invalidation**:
   - Before/after each repair, keep a concise attempt record in Task backfill and `verify.md` (issue + Check ID, failing baseline, actual fix, recheck result, current status). Preserve prior failure facts and their resolution evidence, clearly separating historical rounds from the active verdict.
   - Before entering Implementation/repair at a handoff, the orchestrator marks existing `verify.md` current verdict as `Not run` (noting post-change re-verification pending while preserving historical rounds). This is an invalidation marker only—Implementation still NEVER authors verification reports.
   - Repairs invalidate affected prior passing evidence; re-run required checks and regressions against the final code instead of rerunning only the originally failing check. Unaffected, still-valid evidence may be reused with explicit justification.

NEVER create a second Plan, standalone run-state file, `spec.md`, or `implement.md`. Keep Tasks/evidence inside the Iteration and keep `.memory/` bounded.

## Technical Discretion & Stop Conditions

Within approved constraints, repository conventions, and observed evidence, the main agent decides implementation details, debugging paths, equivalent implementations, and check execution order, recording impactful choices and rationale in Task backfill. Do NOT interrupt the user merely because multiple valid paths exist, a sub-agent suggested asking, or a stage finished. Log non-blocking questions and continue—NEVER mislabel an agent recommendation as a Human Decision.

Escalate back to the user ONLY when:
- Iteration identity, Plan approval, or a blocking Open Decision is missing, or progress requires changing requirements, public interfaces/data semantics, approved scope, selected Plans, acceptance criteria, or adding a new production dependency.
- Required credentials, services, access, or external-action authority are missing with no authorized workaround, or a G2 risk ruling requires Human judgment beyond approved deferral terms.
- The user requests stop, or a real user/harness/delegation execution limit is reached.
- Repeated attempts make no progress with no defensible next path. Adjust strategy using failure evidence instead of blindly repeating the same command or repair prompt, and NEVER quit on a first failure. When stopping on impasse, list attempts, identical failure evidence, ruled-out paths, and exact input required to continue.

When Plan revision is required, report the concrete gap and wait for explicit `$sdd-plan` revision and approval (confirming loop authorization still holds on resume). NEVER downgrade G1, drop requirements, turn failures into `Passed`, or self-accept G2 risks to force convergence. An intermediate `Failed` triggers repair rather than failing the whole run; hitting limits, waiting for input, or stopping is NOT Goal success.

## Wrap-Up

At loop exit (once per run—do NOT rewrite `.memory/context.md` between inner Implementation/Verify cycles), update `.memory/context.md` (and `.memory/project-map.md` if architecture/structure actually changed) silently with the terminal state: Active Iteration, Open Decisions/Blockers, and Next Action (verified, waiting for input, or operational limit, plus resume point). On `Passed`, Next Action points to awaiting explicit `$sdd-baseline` (wave checkpoint) or `$sdd-delivery` (final delivery)—NEVER mark Verified as Delivered, and do NOT duplicate stage entries into extra run logs.

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report to the user **in Simplified Chinese** (unless requested otherwise):
- **Outcome**: 1 sentence stating whether the run passed, failed, or paused.
- **Issues / Unverified / Decisions Needed**: Explain any real unresolved defect, manual/live verification still needed by the user, or decision needed clearly in plain human language (explain thoroughly if blocked or failed; NEVER hide behind bare `VxxM`/`Rxx`/`ev:` IDs; write "None" if completely clean).
- **Next Action**: 1–2 concrete next steps (e.g., invoke `$sdd-delivery` or `$sdd-baseline`, or supply needed input).
- Strictly omit file-by-file change lists, `ev:` pointers, SHA digests, raw test-suite recitations, and `.memory/` sync receipts. Inside a native Goal, follow the harness protocol; close the Goal ONLY when the entire authorized objective is backed by current passing evidence.
