---
name: sdd-plan
description: Create, revise, incrementally extend, or approve an SDD Iteration Plan with feature-branch binding, Human Review Brief, Agent Execution Spec, and visual HTML view after the user explicitly invokes the planning stage. Do not use for implementation, verification, baseline commit, or delivery.
disable-model-invocation: true
---

# SDD Plan

Turn the requirement developed in conversation into an Iteration Plan that is **fast for humans to review, exact for agents to execute, and evolvable across waves**. This skill handles ONLY the Plan stage (creating, revising, appending a new wave after an existing Baseline, or recording approval); stop when finished.

## Preconditions & Discovery

1. Fully read `.agents/skills/sdd-memory/SKILL.md` and execute its **Plan** contract during this stage.
2. Read `AGENTS.md`, `.memory/context.md`, and `.memory/project-map.md`. After repository inspection, load ONLY the chosen template pair (Full or Lite) based on the sizing rule—never load both pairs at once.
3. Inspect relevant source files, tests, configs, CI/build scripts, similar implementations, and current Git status (branch + working tree). Plans MUST be grounded in repository evidence rather than paraphrasing user prose. For wide cross-subsystem discovery, the main agent may transparently spawn a lightweight read-only Explorer sub-agent per host capability to isolate context noise (do not re-dispatch for files already read in this conversation; requirement clarification and Plan authoring ALWAYS stay with the main agent).
4. After repository discovery and before finalizing Plan content that depends on a user choice, collect mature key decisions using the rules in "Decisions & Approval"; leave complex or unconverged questions as Open Decisions.
5. Record the original requirement, constraints, confirmed choices, and open decisions in the Plan so later stages can execute accurately without relying on chat history.

## Iteration Identity & Feature-Branch Binding

- **Create new Iteration & bind feature branch (MUST execute on creation)**:
  - Run one unified setup command:
    ```text
    python .agents/scripts/sdd_stage.py plan-init <short-slug>
    ```
    (Use `python` on Windows, `python3` on POSIX; append `--branch <name>` if the user specified a branch name. It allocates `max(existing NNN) + 1`, creates `.sdd/<NNN-short-slug>/plans/`, and binds/creates the non-protected feature branch via `baseline.py`.)
  - Copy the emitted `Iteration`, `Branch`, `Base branch`, and `Base commit` into `plan-index.md` under `## 1. Metadata & Branch`. NEVER implement or baseline large requirements directly on protected branches (`main`, `master`, `develop`, `release*`, `production`).
- **Revise, append next wave, or approve**: Resolve by the user's exact Iteration name or unique 3-digit ID. Ask if ambiguous—NEVER guess by recency.
  - If the Iteration already has prior Baselines (e.g., appending Wave 2 after `b1`, or replanning after `$sdd-baseline rollback`), first run:
    ```text
    python .agents/skills/sdd-baseline/scripts/baseline.py list <Iteration>
    ```
  - Mark Plans committed into a valid Baseline as `Baselined (bN)` and **lock** them in both `plan-index.md` and the concrete Plan; sync the real Baseline list into `## 4. Baseline Ledger` of `plan-index.md`. Append new waves as `P02`, `P03`, ... (or revise unlocked Plans after rollback), and focus the Human Review Brief on the new/changed wave so the human does not re-read locked history.
- Iterations are append-only identity records; if cancelled, record the status—NEVER delete the directory to recycle its ID.

## Language & Two-Layer Structure (Human Review Brief vs. Agent Execution Spec)

- **Language rule (SSOT for `plan-view.html`)**: Keep Markdown headings, field labels, status enums (`Planned`, `Approved`, `Baselined (bN)`, `NEW`/`MOD`/`DEL`, `G1`/`G2`/`G3`), file paths, symbol names, CLI commands, and standard technical terms in **English**. Write all human-reviewed business prose inside `plan-index.md` and `plans/0N-*.md` (problem, solution, scope, Mermaid component labels, change-tree summaries, decisions, risks, task objectives, and acceptance descriptions) in concise **Simplified Chinese**, unless the user explicitly requests another language.
- **Separation of concerns (zero duplication)**: Lift global problem, architecture, change tree, decisions, and plain-language acceptance into `plan-index.md`; push wave-specific symbols, Task checklists, and runnable commands into `plans/0N-*.md`. NEVER duplicate full Scope, Requirement, or Risk prose across both files—reference `../plan-index.md` when unchanged.

Select ONE template pair by size:
- **Lite (default for small / single-wave features)**: Single Plan, 1–4 Tasks, cohesive small scope (no multi-wave rollout, no new dependencies, no major cross-module refactor or blocking Open Decision). Use `assets/plan-index-lite.md` and `assets/plan-lite.md`.
- **Full**: Multi-wave / multi-Baseline requirements, major architecture changes, new dependencies, migrations, or blocking Open Decisions. Use `assets/plan-index.md` and `assets/plan.md`. Upgrade from Lite to Full if discovery or revision exceeds Lite bounds; substantive scope changes still require re-approval.

### Upper Layer: `plan-index.md` (2–5 Minute Human Review Brief)
- **Anti-wall-of-text density rules**: Keep `plan-index.md` scannable—core goal ≤ 2 sentences; `In scope` / `Out of scope` items concise (≤ 20 Chinese characters per item, no long paragraphs); each risk formatted as `**Short Title (高/中/低)**：one-sentence impact and mitigation`. Push full background analysis and per-file symbol details down into `plans/0N-*.md`.
- **Problem, Requirements & Solution**: Plain-language pain point, observable outcome, G1 minimum success criteria, and explicit Out of scope.
- **Architecture & Roadmap**: Core design rationale + **System Architecture Diagram** (Full uses Mermaid `subgraph` blocks for runtime/subsystem boundaries with Chinese responsibility labels and protocol/data-contract edge labels; **NEVER pass filenames or function call chains off as an architecture diagram**; Lite uses a one-line end-to-end flow) + Wave / Baseline Plan Catalog.
- **Change Tree & Blast Radius**: One annotated `[NEW]` / `[MOD]` / `[DEL]` directory tree with one-sentence responsibilities + blast-radius summary (file counts, new dependencies, public API / migration impact).
- **Decisions & Key Risks**: Surface and pin all Open Decisions (option comparison, recommendation, blocking flag), Confirmed Decisions, and Top Risks.
- **How to Verify OK**: Plain-language guide to verifying G1 (exact action/command → observable pass signal), plus G2 risk-acceptance boundaries and G3 deferral conditions.
- **Requirement Baseline, Baseline Ledger & Approval**: Verifiable `R1/R2...` entries strictly aligned with concrete Plan G1/G2/G3 tiers, branch Baseline history, and wave approval state.

### Lower Layer: `plans/0N-<short-name>.md` (Agent Execution Spec)
- Capture the exact execution boundary: Metadata (Wave/Target Baseline, Status), Goal & Requirement Mapping, **Component Architecture** (`### 3.2 Component Architecture`, using `subgraph` for module boundaries and external dependencies with responsibility-level labels—not filenames/functions—and `%% map: nodeId -> path/to/file` comments to link to changed files), symbol-level Impact Surface (grounded in inspected code, with `NEW`/`MOD`/`DEL`, file, symbol, and responsibility; do NOT write implementation code in Plan), detailed Decision analysis, Task checklist (`[ ] T1` + Objective + Expected/Actual files + Implementation backfill placeholder), Validation (full R/T/V traceability matrix, runnable commands discovered from manifests/CI/README, Implementation evidence backfill slot, Manual checks), Local Risks & Approval.
- **Tier definitions (MUST match across `plan-index.md` and all concrete Plans)**:
  - `G1` (Core path): Directly determines whether the target goal works or results are trustworthy; requires minimum sufficient evidence.
  - `G2` (Current risk): May occur now without necessarily breaking the core path; record impact, acceptance conditions, and escalation triggers to G1.
  - `G3` (Future scenario): Outside the current goal; may be deferred with rationale and future recheck triggers.
- NEVER downgrade required functionality to G2/G3 to bypass verification.
- NEVER create `spec.md` or `implement.md`, and NEVER modify production code during `$sdd-plan`.

## Plan Gate & Frozen HTML Visualization

- Before approval, verify: non-protected feature branch bound, repository files & similar implementations inspected, all 5 Human Review Brief sections complete, concrete Plan(s) have symbol-level Impact Surface, concrete Tasks, tiered Validation, and executable commands.
- **Frozen UI template & zero-token-waste rule**: `.agents/skills/sdd-plan/assets/plan-view-template.html` is a frozen offline two-layer review workbench (1080p/2K/4K responsive, Light/Dark themes, container-aware C4 diagrams with pan/zoom/LR-TD flip, IDE code outline, Task-bound checks, and evidence Lightbox). **Agents MUST NEVER hand-author, copy-edit, or regenerate HTML/CSS/JS**—author only Plan content. Keep diagrams strictly architectural (Chinese component labels + protocols) and link code symbols via `%% map: nodeId -> file1, file2`.
- After every Plan creation or revision, run repository checks and render `plan-view.html` in one step:
  ```text
  python .agents/scripts/sdd_stage.py plan-render <Iteration>
  ```
  Useful flags: `--theme auto|light|dark` (default `auto`), `--embed-images`, `--open`. (Direct `render_plan_view.py --from-json <data.json>` remains available when rendering from structured JSON.)
- `.sdd/<Iteration>/plan-view.html` is a read-only derived view (gitignored, excluded from code/Plan snapshots, never replaces Markdown SSOT).

## Decisions & Approval

- After discovery, if a choice materially changes Goal, Scope, architecture, dependencies, data semantics, public interfaces, user-visible behavior, or acceptance criteria—and its options, impacts, and recommendation are clear—collect the decision interactively using available host tools (1–3 independent decisions per prompt, recommended option first and marked; if no dedicated tool exists, ask concisely in chat without fabricating tools).
- NEVER treat a recommendation as the user's choice, and NEVER finalize Plan content that depends on an unanswered decision; keep unanswered/deferred items as Open Decisions. Block approval ONLY when an unresolved item prevents defining scope, implementation, or verification cleanly.
- Keep complex, open-ended, or unconverged questions in Open Decisions with context, option impacts, pros/cons, recommendation, and what Human Review must confirm.
- Once the user explicitly decides, immediately move the item to Confirmed Decisions (recording source, date, reason) and sync `plan-index.md` §2.4 plus any affected Goal/Scope/Task/Validation/Risks.
- **Per-wave approval**: Answering decision prompts confirms choices—it does NOT approve the Plan. Mark the active wave (`plan-index.md` and unlocked active Plans) as `Approved` ONLY after explicit user approval with zero blocking Open Decisions. Substantive edits to an unlocked wave reset its approval status to `Pending`; historical `Baselined (bN)` waves stay locked.

## Completion Contract

Complete the loaded `sdd-memory` **Plan** memory contract silently before responding.

Follow the **Stage Output & Automation Contract** in `AGENTS.md` and respond in Simplified Chinese (unless requested otherwise):
- **Outcome**: 1 sentence stating the Plan state (created/revised/approved) + clickable link to `plan-view.html` as the visual review entry point.
- **Open Decisions / Risks**: Explain any unresolved decisions or key risks clearly in plain human language (do NOT hide behind bare `OD-01` / `R1` IDs; write "None" if clear).
- **Next Action**: Exact command to approve or proceed—then STOP. Do NOT re-narrate the Plan wave/file/test catalog already rendered in `plan-view.html`, do NOT echo `.memory/` updates, and do NOT proceed to Implementation, Verify, Baseline, Delivery, or Git commit/push.
