<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg" />
  <img alt="Gantry-SDD — A Rigid Engineering Gantry for AI Coding Agents" src="docs/assets/hero-dark.svg" width="100%" />
</picture>

<br />

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-dc2626?style=flat-square&labelColor=0f172a)](LICENSE)
[![Python 3.10+ Stdlib](https://img.shields.io/badge/Python-3.10%2B%20Stdlib%20Only-38bdf8?style=flat-square&labelColor=0f172a)](docs/sync-and-upgrade.md)
[![0-Token Stage Gates](https://img.shields.io/badge/Stage%20Gates-0%20LLM%20Tokens-10b981?style=flat-square&labelColor=0f172a)](#architecture)
[![Harnesses](https://img.shields.io/badge/Harnesses-AGY%20%7C%20Codex%20%7C%20Pi%20%7C%20Copilot-818cf8?style=flat-square&labelColor=0f172a)](#supported-harnesses)

<br />

**English** · [Chinese (zh-CN)](README.zh-CN.md)

[Why Gantry-SDD](#why-gantry-sdd) · [Capabilities](#core-capabilities) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Harnesses](#supported-harnesses) · [Docs](#documentation)

</div>

---

## Why Gantry-SDD?

Modern coding models deliver immense thrust, yet real engineering repositories repeatedly collide with two opposite failure modes:

- **Unbounded vibe coding drifts fast.** Casual bug diagnosis turns into surprise file edits, cross-session work forgets earlier invariants, and agents confidently claim "all tests passed" against stale code.
- **Prompt-only SDD kits are heavy yet soft.** They drown humans in 1,000-line Markdown walls nobody reads, burn LLM tokens hand-transcribing file inventories and logs, and still hope the model "remembers" to obey rules.

<table>
<tr>
<th width="50%">Without Gantry-SDD — Vibe Coding / Soft Prompts</th>
<th width="50%">With Gantry-SDD — Rigid Engineering Gantry</th>
</tr>
<tr>
<td>
<sub>You say: <code>"Why does SSE drop after restart?"</code></sub><br /><br />
The agent edits 6 files mid-discussion, forgets an earlier branch constraint, skips a retest after a last-second tweak, and pastes a wall of speculative logs claiming everything passed.
</td>
<td>
<sub>You say: <code>"Why does SSE drop after restart?"</code></sub><br /><br />
Ordinary chat stays strictly read-only until you explicitly pick <code>$sdd-direct</code> (bounded fix) or <code>$sdd-plan</code> (offline visual review + wave approval). Zero-token Python scripts enforce SHA256 freshness locks, atomic trace ledgers, and safe Git rollbacks.
</td>
</tr>
</table>

| Capability | Unbounded Vibe Coding | Prompt-Only SDD Kits | **Gantry-SDD** |
| :--- | :---: | :---: | :---: |
| Strictly read-only discovery by default | No | Rarely enforced | **Yes (Hard Conversation Gate)** |
| Human-readable visual plan review | No | 1,000-line Markdown | **Yes (Frozen Offline `plan-view.html`)** |
| Stale-verification prevention | None | Honor system | **Yes (SHA256 Code + Plan Lock)** |
| Safe multi-wave checkpoints & rollback | Manual `git` | Rarely built-in | **Yes (`b1..bN` + Protected Branch Guard)** |
| Objective execution evidence | Chat claims | LLM-transcribed logs | **Yes (Hook-Harvested Atomic Ledger)** |
| Zero-token stage plumbing & receipts | N/A | High token burn | **Yes (Pure Python 3.10+ Stdlib)** |

> [!IMPORTANT]
> **Design Principle:** Treat the LLM as a high-thrust rocket engine, not its own safety inspector. Semantic design, trade-offs, and approvals belong to humans and the model; state locks, SHA256 verification, baseline rollbacks, trace harvesting, and delivery receipts live in zero-dependency, zero-LLM-token Python scripts.

---

## Core Capabilities

<table>
<tr>
<td width="50%" valign="top">

**Read-Only Discovery + Two-Speed Execution**  
Ordinary conversation is strictly read-only—no accidental edits or deployments during debugging or architecture talks. Substantial changes flow through explicit stages (`$sdd-plan` → `$sdd-implementation` → `$sdd-verify` → `$sdd-baseline` → `$sdd-delivery`), while bounded fixes (`<= 3` files) take the audited `$sdd-direct` fast lane.  
→ [Workflow & Stage Reference](docs/workflow.md)

</td>
<td width="50%" valign="top">

**Two-Layer Plans & Frozen Offline Visual Workbench**  
`plan-index.md` serves as the concise Human Review Brief; `plans/0N-*.md` holds Agent Execution Specs. `render_plan_view.py` compiles them into a self-contained offline `plan-view.html` featuring Light/Dark themes, pan/zoom C4 architecture diagrams with component-to-file drill-down, `[NEW]/[MOD]/[DEL]` change trees, and evidence lightboxes—spending **0 LLM tokens on HTML/CSS**.  
→ [Design Philosophy](docs/philosophy.md)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**Zero-Token Deterministic Engineering Shell**  
Pure Python stdlib scripts bind dedicated non-protected feature branches (`feat/sdd-<NNN-slug>`), fingerprint code and Plans with SHA256 (invalidating stale `Passed` reports on any edit), manage multi-wave Git Baselines (`b1..bN`, auto-archiving local HEADs or using non-destructive `git revert` if pushed), and auto-generate `delivery.md` receipts.  
→ [Workflow & Stage Reference](docs/workflow.md)

</td>
<td width="50%" valign="top">

**Repo-Local Atomic Trace & Bounded Audit CLI**  
Lifecycle hooks automatically capture objective execution facts—file edits, commands and exit codes, sub-agent links, compaction checkpoints, and out-of-band `external_edit` deltas via working-tree watermarks—into `.sdd/.trace/`, compile deterministic `evidence-ledger.jsonl`, and expose bounded CLI queries (`summary`, `blame`, `timeline`, `query`, `show`).  
→ [Harness Adapters & Atomic Trace](docs/harnesses.md)

</td>
</tr>
</table>

---

## Architecture

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/arch-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/arch-light.svg" />
  <img alt="Gantry-SDD v2.3 System Architecture" src="docs/assets/arch-dark.svg" width="100%" />
</picture>
</div>

| Layer | Role | Implementation |
| :--- | :--- | :--- |
| **1. Human Control Plane** | Read-only exploration, visual plan review, approvals & plain-language recaps | `plan-index.md` + offline `plan-view.html` + Stage Completion Output Contract |
| **2. Deterministic Shell (0 Tokens)** | Mechanical orchestration, freshness locks, safe baselines & receipts | `sdd_stage.py`, `code_snapshot.py`, `baseline.py`, `render_plan_view.py`, `check_repository.py` |
| **3. Atomic Trace & Git SSOT** | Tamper-evident execution ledger & cross-session repository handoff | `sdd_trace.py` (`SessionStart`/`Stop` hooks) + `evidence-ledger.jsonl` + `.memory/` |
| **4. Agent Execution & Harnesses** | Explicit stage skills, optional Worker/Verifier delegation & host adapters | `.agents/skills/sdd-*`, `$sdd-agents`, AGY/Codex/Pi hooks, `sdd-sync` |

Read the complete architectural rationale in [Design Philosophy](docs/philosophy.md) and the full lifecycle diagram in [Workflow & Stage Reference](docs/workflow.md).

---

## Quick Start

Install the global `sdd-sync` command and global multi-repo AGY side-pane plugin once (requires only Python 3.10+ and Git, zero third-party packages):

```bash
git clone https://github.com/isKEKE/Gantry-SDD.git
python Gantry-SDD/.agents/scripts/sdd_sync.py --install-global
```

Sync Gantry-SDD into any target Git repository without touching its `.memory/`, `.sdd/`, custom skills, or customized `AGENTS.md`:

```bash
cd /path/to/your-project
sdd-sync
```

Then work naturally:

```text
# 1. Discuss requirements or diagnose bugs in normal chat (strictly read-only)
# 2. Explicitly choose your execution lane:
$sdd-direct fix stale SSE Last-Event-ID           # Bounded, low-risk fix (<= 3 files)
$sdd-plan create an Iteration from our discussion # Two-layer Plan + offline plan-view.html
$sdd-plan approve 001                             # Approve active wave
$sdd-run 001                                      # Implement -> Verify -> Repair loop
$sdd-baseline 001                                 # Lock verified Wave 1 as b1
$sdd-delivery 001                                 # Auto-generate delivery.md, commit & push
```

> Using a private mirror or self-hosted Git (e.g. Gitea / GitLab)? Point `sdd-sync` at your own upstream via `$SDD_SYNC_SOURCE` or `~/.config/sdd-sync/config.json`. See [Sync, Upgrade & Private Mirrors](docs/sync-and-upgrade.md).

---

## Supported Harnesses

Gantry-SDD separates portable repository rules and Python CLIs from thin host adapters:

| Harness | Support | Integration |
| :--- | :---: | :--- |
| **Antigravity (AGY)** | Native Hooks + Skills + Global Side-Pane Plugin | `.agents/hooks.json` (`SessionStart`/`Stop` checks & trace) + `.agents/skills/` + global singleton multi-repo MCP App side pane (`~/.gemini/config/plugins/gantry-sdd/`, installed via `sdd-sync --install-global` or `--install-agy-plugin`, 0 runtime deps) |
| **Codex CLI** | Native Hooks + Skills | `.codex/hooks.json` + `.codex/config.toml` + `agents/openai.yaml` (`allow_implicit_invocation: false`) |
| **Pi Coding Agent** | Native Extension + Skills | `.pi/extensions/sdd-checks.ts` (`agent_settled` checks & trace) + `/skill:sdd-*` |
| **GitHub Copilot** | Repository Instructions | `.github/copilot-instructions.md` + portable Python CLIs |
| **Claude Code / Cursor / Others** | Portable Core | Reads `AGENTS.md` & `.agents/skills/`; invokes `sdd_stage.py`, `baseline.py`, and `sdd_trace.py` directly |

<details>
<summary><strong>Inspect key deterministic CLIs &amp; atomic trace commands</strong></summary>

<br />

```bash
# Deterministic stage plumbing & 0-token actions
python .agents/scripts/sdd_stage.py status --json
python .agents/scripts/sdd_stage.py plan-init 001-feature --json
python .agents/scripts/sdd_stage.py plan-render 001
python .agents/scripts/sdd_stage.py plan-open 001
python .agents/scripts/sdd_stage.py plan-approve 001 --all --json
python .agents/scripts/sdd_stage.py verify-prep 001
python .agents/scripts/sdd_stage.py verify-finalize 001 --result Passed --execution Complete
python .agents/scripts/sdd_stage.py deliver-prep 001
python .agents/scripts/sdd_stage.py deliver-exec 001 --files src/app.py --push --json

# Bounded atomic trace queries (never read raw .sdd/.trace/ JSONL directly)
python .agents/scripts/sdd_trace.py summary 001
python .agents/scripts/sdd_trace.py blame path/to/file.py --iteration 001
python .agents/scripts/sdd_trace.py timeline 001 --kind cmd --limit 20
```

</details>

---

## Documentation

All design principles, workflow rules, harness integrations, and sync guides live in [`docs/`](docs/):

| Guide | What You'll Find |
| :--- | :--- |
| **[Design Philosophy](docs/philosophy.md)** | Why Gantry-SDD was built, the control-plane split, 0-token deterministic engineering, and anti-hallucination trace design |
| **[Workflow & Stage Reference](docs/workflow.md)** | Full end-to-end lifecycle diagram, stage boundaries, multi-baseline rollbacks, `$sdd-direct`, `$sdd-run`, `$sdd-agents`, and `$sdd-root` |
| **[Harness Adapters & Atomic Trace](docs/harnesses.md)** | Hook setup across AGY, Codex, Pi, and Copilot, plus `sdd_trace.py` query CLI and `plan-view.html` rendering |
| **[Sync, Upgrade & Private Mirrors](docs/sync-and-upgrade.md)** | One-command `sdd-sync` installation, conflict protection, stale file pruning, and personal/self-hosted upstream configuration |

---

## Repository Self-Test

```bash
python .agents/scripts/check_repository.py
python -m unittest discover -s tests -v
```

Optional installed-Pi native compatibility check:

```bash
node tests/check_pi_compat.mjs <path-to-installed-pi-coding-agent>
```

## License

Released under the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) (source-available: MIT-style terms for everyone except Anthropic, PBC).
