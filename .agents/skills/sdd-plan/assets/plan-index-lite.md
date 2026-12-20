# Plan Index — Human Review Brief (Lite)

> Language: Keep headings, field labels, status enums, file paths, symbols, commands, and standard technical terms in English. Fill business prose, change-tree summaries, and verification walkthroughs in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

## 1. Metadata & Branch

- Iteration: `<NNN-short-title>`
- Plan mode: Lite
- Created at:
- Status: Planned
- Owner:
- Branch: `feat/sdd-<NNN-short-title>`
- Base branch: `main`
- Base commit: `<short-sha or UNBORN>`
- Active wave: Wave 1 (`P01`)

## 2. Human Review Brief

- **Problem & Goal**: `<one concise Chinese sentence: current pain point, expected change, and G1 minimum success criteria>`
- **Out of scope**: `<concise Chinese exclusions>`
- **Core approach & flow**: `<entry → core processing → observable outcome (one Chinese sentence)>`
- **Blast Radius**: Files `+N NEW / ~M MOD / -K DEL` (<= 3 files) | New dependencies: `None` | Public API / migration: `None`

```text
path/
├── [MOD] file_a — <one-sentence Chinese change summary>
└── [NEW] test_a — <covers G1 core path>
```

- **Decisions / Risks**: `None` (upgrade to Full template if blocking Open Decisions or cross-module risks exist).
- **How to Verify OK (G1)**: `V1` (`R1`) — `<run command or action>` → `<observable pass result in Chinese>`.

## 3. Requirement Baseline & Plan Catalog

| Requirement ID | Requirement / source | Tier and reason |
|---|---|---|
| R1 | TBD | G1: TBD |

| Wave / Target Baseline | Plan ID | Outcome | Depends on | Status | Spec Link |
|---|---|---|---|---|---|
| Wave 1 (`b1`) | P01 | TBD | None | Planned | `plans/01-<short-name>.md` |

## 4. Baseline Ledger

- Baselines: None (optionally checkpoint via `$sdd-baseline` after Verify passes, or deliver directly via `$sdd-delivery`).

## 5. Approval

- Current wave: Wave 1 (`P01`)
- Status: Pending human review
- Approved by:
- Approval date:
- Locked baselines: None
- Notes: Substantive revisions reset Status to Pending until re-approved.
