# Plan <N> — <short title> (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P01
- Iteration: `<NNN-short-title>`
- Wave / Target Baseline: Wave 1 (`b1`)
- Status: Planned
- Depends on: None
- Requirement IDs: R1

## 2. Goal & Scope

`<Concise Chinese summary of this Plan's exact delivery boundary; prior Baselined (bN) outputs MUST NOT be regressed.>`

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R1 | TBD | TBD |

### Scope Boundary

#### In scope
- `<concise Chinese item>`

#### Out of scope
- `<concise Chinese exclusion>`

- Dependencies / configuration changes: None

## 3. Impact Surface

- Inspected repository evidence / similar implementation:

### 3.1 File & Symbol Map

List added/modified/deleted `class` / `fn` / `var` / `route` / `ui` symbols per file with one-sentence Chinese descriptions (structure and contracts only — do NOT write implementation code in Plan):

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| NEW / MOD / DEL | `path/to/file` | `<Chinese module role>` | `class Foo — <Chinese desc>; fn run_task — <Chinese desc>` |

### 3.2 Component Architecture

Use `subgraph` to separate internal component boundaries and external dependencies (responsibility-level Chinese labels + protocols — NEVER filenames or function names; use `%% map: nodeId -> path/to/file` to bind hover drill-down in `plan-view.html`):

```mermaid
flowchart LR
    subgraph ext["<Chinese upstream / caller>"]
        src["<Chinese caller / source>"]
    end
    subgraph mod["<Chinese module boundary>"]
        compA["<Chinese core component><br/><responsibility>"]
        compB[("<Chinese local state / store><br/><persistence>")]
    end
    src -->|<protocol / data>| compA
    compA -->|<read / write>| compB
    %% map: compA -> path/to/file
```

## 4. Decision

> Surface a summary of all decisions here into `../plan-index.md` §2.4 for centralized human review.

### 4.1 Open Decision

#### OD-01 — `<decision title>`

- Decision question: `<what needs to be decided in Chinese>`
- Why it matters: `<impact on implementation, scope, or verification in Chinese>`
- Option A — `<name>`
  ```text
  Meaning: <Chinese summary>
  Impact: <affected files, symbols, flows, or dependencies>
  Pros:
  Cons:
  ```
- Option B — `<name>`
  ```text
  Meaning: <Chinese summary>
  Impact: <affected files, symbols, flows, or dependencies>
  Pros:
  Cons:
  ```
- Recommendation: `<recommended option and Chinese rationale>`
- Human decision needed: `<exact confirmation needed from user>`
- Status: Open

### 4.2 Confirmed Decision

- None yet (move resolved items from 4.1 here with Decision ID, Confirmed choice, Source, Date, Reason, and sync `../plan-index.md`).

## 5. Task

Use checkboxes exclusively for Task completion: `[ ]` pending, `[x]` completed. Define acceptance checks and commands in Section 6 mapped by Task ID. During Implementation, check `[x]` when done and add a concise 1-line `Deviation / Note` ONLY when implementation diverged from Plan or hit a caveat (do NOT duplicate `Actual` file inventories or command logs already captured by Git and `evidence-ledger.jsonl`).

- [ ] T1 — `<concise Chinese task title>`
  - Objective: `<concise Chinese objective>`
  - Expected files: `<comma-separated or bullet list>`
  - Deviation / Note: None

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R1 | T1 | TBD | G1: TBD | TBD | TBD |

### Commands

- Target runtime / test command (tag Check ID):
- Static check (tag Check ID):
- Targeted test (tag Check ID):

### Manual / browser checks

- None / `<Check ID> — <action, observable outcome, and recordable evidence>`

## 7. Risks & Approval

### Local Risks

- None / `**<Chinese short title> (高/中/低)**：<local implementation or regression risk and mitigation>`

### Approval

- Status: Pending human review
- Approved by:
- Approval date:
- Baseline commit: Pending
- Notes: Substantive edits to Goal, Scope, Decision, Task, or Validation reset Status to Pending; lock as `Baselined (bN)` once committed into a Baseline.
