# Plan Index — Human Review Brief

> Language: Keep section headings, field labels, status enums, file paths, symbol names, CLI commands, and standard technical terms in English. Fill all human-reviewed business prose, Mermaid labels, change-tree summaries, decisions, risks, and verification walkthroughs in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Target 2–5 minutes for human review and decision-making. Exact symbols, Task checklists, backfill placeholders, and full R/T/V traceability matrices belong in `plans/0N-*.md`.

## 1. Metadata & Branch

- Iteration: `<NNN-short-title>`
- Plan mode: Full
- Created at:
- Status: Planned
- Owner:
- Branch: `feat/sdd-<NNN-short-title>`
- Base branch: `main`
- Base commit: `<short-sha or UNBORN>`
- Active wave: Wave 1 (`P01`)

## 2. Human Review Brief

### 2.1 Problem, Requirements & Solution

- **Problem**: `<1-2 concise Chinese sentences: current pain point or missing capability and why now>`
- **Core Requirements**: `<2-4 concise Chinese product/experience goals; verifiable entries live in Section 3>`
- **Solution**: `<1-2 concise Chinese sentences summarizing architecture direction and key trade-offs>`

#### In scope
- `<short Chinese item, <= 20 chars>`

#### Out of scope
- `<short Chinese exclusion to prevent scope creep, <= 20 chars>`

### 2.2 Architecture & Roadmap

`<One short Chinese paragraph explaining architecture rationale and key trade-offs. Diagram MUST show runtime boundaries, subsystem responsibilities in Chinese, and protocol/data-contract edge labels — NEVER filenames or function call chains.>`

```mermaid
flowchart LR
    subgraph ext["<Chinese external / upstream boundary>"]
        actor["<Chinese trigger / actor><br/><role>"]
    end
    subgraph sys["<Chinese core system boundary>"]
        api["<Chinese ingress component><br/>API / CLI"]
        svc["<Chinese core domain service><br/><responsibility>"]
        db[("<Chinese persistence><br/><store / cache>")]
    end
    subgraph client["<Chinese consumer / egress>"]
        ui["<Chinese UI / downstream>"]
    end
    actor -->|<protocol / event>| api
    api --> svc
    svc -->|<read / write>| db
    svc -->|<response / push>| ui
```

#### Plan Catalog (Waves & Baselines)

| Wave / Target Baseline | Plan ID | Outcome | Depends on | Status | Spec Link |
|---|---|---|---|---|---|
| Wave 1 (`b1`) | P01 | TBD | None | Planned | `plans/01-<short-name>.md` |

> Status lifecycle: `Planned` → `Approved` → `Baselined (bN)` (verified and committed on the feature branch; locked against re-review when appending later waves).

### 2.3 Change Tree & Blast Radius

- **Blast Radius**: Files `+N NEW / ~M MOD / -K DEL` | New dependencies: `None` | Public API / migration impact: `None`

```text
src/
├── [NEW] path/to/new_module.py      — <one-sentence Chinese responsibility>
└── [MOD] path/to/existing_entry.py  — <one-sentence Chinese change summary>
tests/
└── [NEW] path/to/test_module.py     — <covers G1 core path>
```

### 2.4 Decisions & Key Risks

#### Open Decisions

| Decision ID | Decision Question | Options & Main Impact | Recommendation | Blocking Approval? |
|---|---|---|---|---|
| None | `<replace when open decisions exist; full option trees live in concrete Plan Section 4>` | - | - | No |

#### Confirmed Decisions

| Decision ID | Confirmed Choice | Source / Date | Reason |
|---|---|---|---|
| None | - | - | - |

#### Top Risks

- `**<Chinese short title> (高/中/低)**：<one-sentence Chinese impact and mitigation>` (write `None` if no cross-Plan risk).

### 2.5 How to Verify OK

`<Plain-language Chinese guide to how acceptance is verified; detailed commands and R/T/V tables live in concrete Plan Section 6.>`

- **G1 Must Pass (Delivery Gate)**:
  - `V1` (`R1`): `<action or command>` → `<observable pass signal in Chinese>`.
- **G2 Current Risks (Conditionally Acceptable)**:
  - None / `<impact, acceptance condition, and escalation trigger to G1 in Chinese>`.
- **G3 Future Scenarios (Deferred)**:
  - None / `<rationale and future recheck trigger in Chinese>`.

## 3. Requirement Baseline

Write standalone verifiable requirements independent of chat history; tiers MUST match concrete Plan Validation sections.

| Requirement ID | Requirement | Source | Verification tier | Reason for tier |
|---|---|---|---|---|
| R1 | TBD | User conversation / issue / document | G1 | TBD |

## 4. Baseline Ledger

Verified Baselines committed on this Iteration's feature branch (cross-check real commits via `baseline.py list <NNN>`).

| Baseline | Commit | Plans | Summary | Status |
|---|---|---|---|---|
| None | - | - | No Baseline created yet (recorded by `$sdd-baseline` after Wave 1 Verify passes) | - |

## 5. Approval

- Current wave: Wave 1 (`P01`)
- Status: Pending human review
- Approved by:
- Approval date:
- Locked baselines: None
- Notes: Substantive edits to an unlocked wave's Requirement Baseline, Scope, Decision, Task, or Validation reset Status to Pending; `Baselined (bN)` waves remain locked.
