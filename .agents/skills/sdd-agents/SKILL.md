---
name: sdd-agents
description: Opt-in SDD sub-agent orchestration for Implementation Workers, fresh-context Verifiers, and continuous sdd-run loops.
disable-model-invocation: true
---

# SDD Agents

By default, SDD `Implementation`, `Verify`, and `sdd-run` execute directly in the main agent. This skill governs controlled delegation ONLY for the **two write- or audit-authoritative roles**: **`Worker`** (bounded parallel implementation) and **`Verifier`** (fresh-context independent audit). It NEVER replaces stage gates, artifacts, evidence bars, or stop conditions owned by the paired stage or runner.

## Scope & Authority Boundaries

- **Governed explicitly by this skill**:
  - `Worker` (code/test implementation delegation) and `Verifier` (independent formal verification)—BOTH require explicit user invocation paired with `$sdd-agents`.
- **Outside this skill's gate**:
  - **Read-only discovery (`Explorer`)**: During requirement discussion or large `$sdd-plan` discovery, if cross-module reading would pollute context, the main agent may transparently spawn a lightweight read-only sub-agent per host capability. Hard red lines: **strictly read-only, NEVER clarifies requirements with Human directly, NEVER edits code/Plan/Memory, and NEVER re-dispatches for small files already read in the current conversation**.
  - **Baseline & Delivery are NEVER delegated**: `$sdd-baseline` and `$sdd-delivery` are lightweight control-plane closings (branch guard, snapshot check, memory reconciliation, Git commit/push) and ALWAYS remain with the main agent.

## Usage Modes

1. **Delegated execution**: Pair this skill explicitly with the target stage or runner:
   - `$sdd-agents $sdd-implementation <NNN>` — delegate active-wave Tasks to `Worker`(s) subject to Spawn Gate;
   - `$sdd-agents $sdd-verify <NNN>` — dispatch a single fresh-context `Verifier` for independent audit;
   - `$sdd-agents $sdd-run <NNN>` — authorize one continuous `Implementation → Fresh Verifier → Focused Repair → Fresh Verifier` loop without re-asking per round.
   - MUST fully read and obey the paired stage/runner `SKILL.md`; ask if Iteration ID or target stage is missing—NEVER infer or advance lifecycle autonomously.
2. **Explain rules**: When asked how SDD sub-agents work, when to enable them, or what their boundaries are, answer from this skill and [orchestration.md](references/orchestration.md) without spawning sub-agents.
3. **Preview dispatch briefs**: When asked what input a sub-agent receives, display or pre-fill from [worker-brief.md](assets/worker-brief.md) or [verifier-brief.md](assets/verifier-brief.md) using repository facts without dispatching.

## Role Contracts & Spawn Gate

- **Worker (Implementation)**: Fully read [orchestration.md](references/orchestration.md) and [worker-brief.md](assets/worker-brief.md).
  - **Spawn Gate (refuse artificial splits)**: If the active wave is a Lite Plan (1–3 Tasks, ≤ 3 code/test/config files), or Tasks have tight sequential dependencies or touch the same core files, the main agent implements sequentially without spawning Workers as relay wrappers. Spawn Workers ONLY when ≥ 2 tasks have strictly disjoint write sets and clean interfaces, or a single noisy long task genuinely benefits from context isolation.
  - **Single-Writer rule**: Workers edit ONLY their exclusively assigned code/test files and **MUST NEVER edit `plan-index.md`, `plans/0N-*.md`, `.memory/*`, or locked `Baselined (bN)` outputs**. Worker tool activity and parent-child session links are harvested automatically into `.sdd/.trace/`; after passing the Integration Gate, the main agent checks `[x]` (plus 1-line deviation notes only when needed) in `plans/0N-*.md` and updates `.memory/` at stage/run exit.
- **Verifier (Verify)**: Fully read [orchestration.md](references/orchestration.md) and [verifier-brief.md](assets/verifier-brief.md).
  - **Independent debiased audit**: Whenever `$sdd-agents` runs Verify or Run, dispatch **one fresh-context Verifier** (NEVER reuse any Worker that implemented this wave) to eliminate self-review blind spots.
  - **Write boundary & self-verified snapshot**: Verifier's SOLE allowed write is target `verify.md` (if constrained by a read-only sandbox, it returns the complete English `verify.md` body for the main agent to persist verbatim while recording the real executor). Verifier MUST run `python .agents/scripts/sdd_stage.py verify-prep <Iteration>` at start and `verify-finalize` before concluding inside its own workspace (or `code_snapshot.py` directly in read-only sandboxes). NEVER repairs code or edits tests/Plans/Memory.

## Main-Agent Control Plane (Non-Delegable)

The main agent ALWAYS exclusively owns: requirement clarification, Plan authoring & approval, feature-branch guards (`baseline.py branch --check`), **Integration Gate** (merging isolated workspaces, boundary audits, cross-module wiring & integration tests), Plan `[x]` checkboxes & backfills, `.memory/` writes, `$sdd-baseline`, `$sdd-delivery`, all Git write operations, and user-facing Simplified Chinese summaries.

Sub-agents MUST NEVER recursively spawn sub-agents. Questions raised by sub-agents route back to the main agent: routine technical choices within approved constraints are decided and logged by the main agent; escalate to Human ONLY for requirement/scope/interface/dependency changes or risk adjudication. All dispatch briefs and internal agent handoffs are written in English.

## Capability-Tier Routing & Risk-Tiered Fallback

- **Harness-neutral capability tiers**: When the host supports per-subagent model or reasoning tiers, route by intent below; if unsupported, gracefully fall back to `inherit` without failing. Keep a spawned sub-agent's model immutable for its lifetime to protect prompt cache; open a fresh session to upgrade tier:
  - `Worker`: well-bounded standard implementation → **standard/execution tier**; complex cross-file debugging or second-round repair → **strong-reasoning tier** in a fresh session.
  - `Verifier`: **strong-reasoning tier** (at least equal to main-agent audit capability—NEVER downgrade audit rigor to save cost).
  - *(Read-only `Explorer`, outside this skill's gate, prefers a **fast/light tier**.)*
- **Risk-tiered fallback on dispatch failure / unsupported host**:
  - **`Worker` unavailable or dispatch fails**: inform the user clearly and **fall back to sequential main-agent execution** (delivery quality is preserved).
  - **`Verifier` unavailable or host lacks fresh-context sub-agents**: **STOP and ask the user** whether to accept main-agent self-verification—NEVER silently downgrade independent audit assurance.
