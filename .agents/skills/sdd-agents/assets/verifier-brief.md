# Verifier Dispatch Brief

Thin English dispatch template for the main agent to launch a **single fresh-context `Verifier`** for independent formal verification. **MUST be isolated from every Worker that implemented this wave; pass ONLY pointers and out-of-Plan deltas—NEVER pre-copy Plan prose or snapshot hashes.**

## 1. Pointer (Source of Truth)

- Repository root:
- Iteration & Active Wave: `<NNN-short-title>` / `Wave <K>`
- Feature branch: `<branch>`
- Active Plans to verify: `plans/0N-<name>.md`
- Locked historical Baselines (regression guard only unless modified by Active Plan): `None` / `b1..bK`
- Self-read required: `AGENTS.md`, `.agents/skills/sdd-verify/SKILL.md`, `.agents/skills/sdd-verify/assets/verify.md`, read-only `.memory/*`, `plan-index.md`, relevant Plans, current `git status` / `git diff`

## 2. Freshness & Execution Rules

- Context: fresh context without parent conversation or Worker history; suggested tier `strong-reasoning` (fall back to `inherit` if unsupported).
- Snapshot self-verification: run `python .agents/scripts/sdd_stage.py verify-prep <Iteration> --executor Verifier --mode Delegated` in your own workspace before checks, fill ONLY the semantic sections (`G1 Checklist`, `Issues Found`, `Unverified / Human Checks`, `Verdict`), and finish with `python .agents/scripts/sdd_stage.py verify-finalize <Iteration> --result <Passed|Failed|Blocked> --execution <Complete|Incomplete>` (fall back to `code_snapshot.py` in read-only sandboxes; mismatched snapshots CANNOT be `Passed`).

## 3. Delta (Out-of-Plan Context Only)

- Runtime environment, available services, and access state:
- Existing Human / automation evidence (scope, observation, source, date; or `None`):
- State-changing / external action authorization boundaries & stop/recovery rules (or `None`):
- High-risk diff areas or regression focus noted by Main Agent (optional):

## 4. Write Boundary & Return Contract

- Sole allowed write: target `.sdd/<Iteration>/verify.md` in English (if constrained by a read-only sandbox, return the complete English `verify.md` content for the main agent to write verbatim).
- Strictly prohibited: editing source code, tests, Plans, `.memory/*`, or unrelated files; performing repairs; or spawning sub-agents.
- Return (in concise English): `Overall result`, `Verification execution`, snapshot recheck result, key G1 evidence, issues/gaps list, and any items requiring Human adjudication.
