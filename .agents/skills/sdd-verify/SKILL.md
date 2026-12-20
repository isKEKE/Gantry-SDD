---
name: sdd-verify
description: Verify one explicitly named implemented SDD Iteration against its requirement baseline, approved Plans, code, and runtime evidence. Do not repair defects or deliver.
disable-model-invocation: true
---

# SDD Verify

Back-verify the implementation against the original requirements and approved Plans, recording auditable evidence in English inside the target Iteration's `verify.md`. Runs in the current main agent by default; this stage **verifies without repairing**. Inside an explicitly authorized `sdd-run`, return the recorded outcome to the runner without repairing defects or closing the runner's Goal.

## Preconditions

1. Resolve the direct `.sdd/` subdirectory using the user's exact Iteration name or unique 3-digit ID. Ask if ambiguous—NEVER guess by recency.
2. Fully read `.agents/skills/sdd-memory/SKILL.md` and execute its **Verify** contract during this stage.
3. Read `AGENTS.md`, `.memory/context.md`, `.memory/project-map.md`, target `plan-index.md`, all concrete Plans, this skill's `assets/verify.md`, current `git status`/`git diff`, and relevant implementation/test files. Run `python .agents/scripts/sdd_trace.py summary <Iteration>` (NEVER read raw `.sdd/.trace/` shards directly) to inspect recorded session/Worker provenance, prior command runs, and any `external_edit` vacuum markers.
4. Target Plans MUST be approved. If required Implementation Tasks or backfills are obviously incomplete, you may still record findings, but `Overall result` MUST NOT be `Passed`.

## Verification & Code/Plan Snapshots

Before running checks, run one deterministic setup command from the repository root:
```text
python .agents/scripts/sdd_stage.py verify-prep <Iteration>
```
(Use `python` on Windows, `python3` on POSIX; pass `--executor` / `--mode` when run by a delegated Verifier.) This compiles `evidence-ledger.jsonl`, runs `code_snapshot.py <Iteration>` and `check_repository.py`, and writes the machine header + snapshot digests + auto-collected file/command facts directly into `.sdd/<Iteration>/verify.md` with 0 LLM tokens—NEVER hand-copy SHA digests, file inventories, or raw command tables.

- The snapshot hashes HEAD, all tracked and non-ignored untracked working files (including deletions and file modes), and the target Iteration's `plan-index.md` + concrete Plans. The code digest excludes `.sdd/` and `.memory/` so Verify/Baseline/Delivery/HTML view (`plan-view.html`) and handoff writes do not self-invalidate; Plan content is covered by its dedicated Plan digest.
- Git-ignored runtime configs, external services, and browser states are outside the digest and MUST still be noted under `## 4. Unverified / Human Checks` if unverified or environment-dependent.
- Unsupported directories/submodules fail explicitly—NEVER bypass a snapshot failure.

After finishing all checks and filling the semantic sections in `verify.md`, finalize in one deterministic step:
```text
python .agents/scripts/sdd_stage.py verify-finalize <Iteration> --result <Passed|Failed|Blocked> --execution <Complete|Incomplete>
```
This re-compiles `evidence-ledger.jsonl`, runs `code_snapshot.py <Iteration> --check`, stamps the final verdict/recheck timestamp into `verify.md`, refreshes machine facts, and updates `plan-view.html`. If HEAD, code, or Plan changed in the meantime, `verify-finalize` fails and refuses `Passed`—identify the change, re-run `verify-prep`, and rerun affected checks. NEVER overwrite only the digest to wrap stale evidence. If external runtime state changed despite an unchanged digest, re-evaluate whether affected evidence still holds.

- Perform requirement-to-Plan comparison, implementation mapping, actual diff / Task backfill audit, consistency checks, and G1 edge/error-path checks. Scope, evidence standards, and verdict rules do NOT vary by executor.
- Inspect package manifests, CI workflows, build scripts, test configs, and README to spot missing checks that could invalidate G1 conclusions. Classify newly discovered checks by causal impact on the current goal—do NOT auto-escalate every possible check into a delivery blocker. Prefer real browser/DOM evidence over code-reading alone for UI behavior.
- For decomposable G1 checks, record independently observable sub-results and step dependencies. NEVER skip authorized, safely executable portions merely because another part is blocked; partial passes do NOT lower the overall G1 bar.
- NEVER infer requirement pass solely from passing tests, and NEVER ignore original requirements merely because code matches the Plan. Ground every verdict in concrete files, symbols, command outputs, or manual evidence.
- For runtime or interactive checks, record the runtime environment, accessibility state, executor, and existing evidence. Any action that mutates target system state or triggers external side effects MUST have a traceable authorization source, scope, limits, and stop/recovery rules. NEVER infer authorization (or lack of it) from `Manual` labels, past runs, or the no-production-code-edits rule. If authorization or safety conditions are insufficient, skip that action, log the exact reason, and continue other independent checks.
- Every operational restriction MUST trace to explicit user constraints, the approved Plan, this skill, or concrete safety boundaries—NEVER invent vague self-imposed read-only bans.

## Tiering & Human Adjudication

- **`G1` (Core path)**: Directly determines goal achievement or trustworthiness. Gather minimum sufficient evidence; an observed failure is `Failed`, and unobtainable required evidence is `Blocked`. Manual checks performed by Human count as valid evidence when scope, action/observation, source, and date are recorded; do NOT discount them just because the agent did not repeat them. If Human evidence conflicts with other evidence, investigate the conflict instead of overwriting a failure as passed.
- **`G2` (Current risk)**: Preserve the truthful check result, impact scope, and evidence. Known issues or unrun checks may be explicitly accepted or deferred by Human with recorded decision, rationale, and boundary; accepting a risk NEVER converts a failed/unrun check into `Passed`. Without pre-approved deferral terms or an explicit Human ruling, do NOT assume a G2 risk is accepted. If a G2 Human ruling is the sole remaining decision, keep a `Not run` draft and ask Human rather than mislabeling G2 uncertainty as a G1 `Blocked` verdict.
- **`G3` (Future scenario)**: When explicitly outside the current Plan scope, mark as `Deferred` with rationale and future recheck triggers; do NOT run it just for 100% coverage. If investigation reveals actual G1 impact, reclassify upward instead of keeping G3.
- Judge tiers strictly by the current artifact's use and provable impact path—hypothetical future multi-user or long-term deployment scenarios do NOT block current delivery. For a misclassified gate in a Plan, Human may explicitly rule it inapplicable or accept residual risk; record the original tier, new ruling, basis, source, and scope in `verify.md` without editing the Plan or erasing the original finding (this exception applies only to the current delivery and does not alter future baselines). An observed core-goal failure CANNOT be converted to `Passed` via risk acceptance.
- For legacy Plans lacking G1/G2/G3 tags, reconstruct delivery boundaries from original requirements, approved Goal/Scope, and current use; evaluate legacy `Mandatory` items as G1 first and tier remaining checks by impact path.

## Execution Completeness & Missing-Evidence Attribution

- Track `Verification execution` separately from `Overall result`:
  - `Complete`: Every applicable G1 check was executed or covered by acceptable alternative/Human evidence; unrun checks have concrete, valid boundary reasons.
  - `Incomplete`: At least one authorized, executable G1 check was skipped due to verification execution omission, misunderstanding, or self-imposed restriction. This is a process defect, not a product failure.
- For every `Not run` G1 check, record the cause category and evidence gap. Omitted checks MUST be attributed to `verification execution omission` with source and impact—NEVER blame Verify rules, external conditions, or product defects. An `Incomplete` run CANNOT be `Passed` until omitted checks are executed.
- When required G1 evidence is missing with no acceptable substitute, set `Overall result: Blocked`, specifying whether the cause is external condition, authorization/safety boundary, or verification execution omission (also set `Verification execution: Incomplete` for omissions). None of these automatically proves product failure. Unknown/unrun G2 or G3 checks NEVER cause `Overall result: Blocked`.

## Verdict & Recording

Fill ONLY the semantic sections of `.sdd/<Iteration>/verify.md` **in English** (`## 2. G1 Checklist`, `## 3. Issues Found`, `## 4. Unverified / Human Checks`, `## 5. Verdict`), then run `python .agents/scripts/sdd_stage.py verify-finalize <Iteration> --result <Passed|Failed|Blocked> --execution <Complete|Incomplete>`:

- **`## 2. G1 Checklist` (anti-omission guard)**: Record one concise line per G1 requirement/check (`Pass` / `Fail` / `Unverified` + observed signal) so no core requirement is rubber-stamped or skipped.
- **`Passed`**: Sufficient passing evidence for all current G1 requirements and core paths, zero core failures or G1 blockers, `Verification execution: Complete`, snapshot `--check` matches, G2 items accepted per approved terms or Human ruling, and G3 deferrals recorded.
- **`Failed`**: Reproducible implementation defect, missing requirement, or substantive deviation affecting the core goal.
- **`Blocked`**: Required G1 evidence unobtainable with no valid substitute or Human evidence (with attributed cause; G2/G3 gaps alone do NOT cause `Blocked`).

Record observed result and delivery disposition separately for any unrun/deferred check; NEVER misreport `Failed`, `Not run`, or `Deferred` items as passed. An overall `Passed` may carry explicitly documented non-core reservations.

Verify MUST NOT modify production code, tests, or Plans, MUST NOT add a "Fixes Applied" section, and MUST NOT start repairs, Baseline commits, Delivery, `git commit`, or `git push`. Standalone `$sdd-verify` updates `.memory/context.md` silently; inside `$sdd-run`, defer memory updates to loop exit.

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and report to the user **in Simplified Chinese** (unless requested otherwise):
- 1-sentence verification verdict;
- Every real issue, unverified manual/live check, or G2/G3 gap explained clearly in plain human language (NEVER dump bare `VxxM`/`Rxx`/`ev:` codes, SHA hashes, or file/test inventories; write "None" if clean);
- Concrete next action:
  - Standalone: failures require explicit `$sdd-implementation` repair; `Passed` allows explicit `$sdd-baseline` or `$sdd-delivery`.
  - Inside `sdd-run`: return control to the runner without a chat wrap-up.
