# Verify

> Language: Machine-audited verification record (English). Machine blocks are managed automatically by `python .agents/scripts/sdd_stage.py verify-prep` and `verify-finalize` (NEVER hand-copy SHA digests, file inventories, or raw command logs).

## 1. Metadata & Snapshot

<!-- sdd:machine-header:start -->
- Iteration: `<NNN-short-title>`
- Verified at:
- Executor: Main agent
- Execution mode: Main agent (default)
- Overall result: Not run
- Verification execution: Not run
- Snapshot HEAD: `<commit hash or UNBORN>`
- Snapshot code SHA256: `<code digest>`
- Snapshot Plan SHA256: `<Plan digest>`
- Snapshot captured at:
- Snapshot rechecked at / result: Pending
- Trace ledger: `evidence-ledger.jsonl`
<!-- sdd:machine-header:end -->

Allowed final values: `Overall result` is `Passed`, `Failed`, or `Blocked`; `Verification execution` is `Complete` or `Incomplete` (`Not run` for drafts).

## 2. G1 Checklist

Mandatory anti-omission checklist: record one concise line per G1 requirement/check (`Pass` / `Fail` / `Unverified`) with the real observed signal (do NOT paste file lists or raw logs):

- [ ] `R1` (`V1`): `Not run` — `<concise observed evidence or gap>`

## 3. Issues Found

None. (List reproducible defects, requirement gaps, or out-of-scope edits with impact path; Verify NEVER repairs code.)

## 4. Unverified / Human Checks

None. (List any unrun G2/manual/live checks, deferred G3 items, or Human rulings in plain terms: what was not verified, current risk/disposition, and exact trigger to recheck.)

## 5. Verdict

`<2-3 sentences explaining the final Passed/Failed/Blocked conclusion and required next stage if not Passed.>`

## 6. Machine-Collected Facts (Auto-Generated)

<!-- sdd:machine-facts:start -->
- Managed automatically by `sdd_stage.py verify-prep` / `verify-finalize`.
<!-- sdd:machine-facts:end -->
