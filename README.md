# Gantry-SDD

**A rigid engineering gantry for AI coding agents — human control plane, deterministic stage gates, offline visual plan review, and atomic execution traces.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/Python-3.10%2B%20stdlib%20only-2ea44f.svg)](docs/sync-and-upgrade.md)
[![Harnesses](https://img.shields.io/badge/Harnesses-AGY%20%7C%20Codex%20%7C%20Pi%20%7C%20Copilot-6f42c1.svg)](docs/harnesses.md)

English | [Chinese (zh-CN)](README.zh-CN.md)

---

## Why Gantry-SDD Exists

Modern coding models have immense thrust, but two opposite failure modes keep showing up in real repositories:

- **Unbounded vibe coding drifts fast.** Casual diagnosis turns into surprise file edits, multi-session work forgets earlier invariants, regressions slip in, and agents confidently report "tests passed" on stale code.
- **Prompt-only SDD kits are heavy yet soft.** They drown humans in 1,000-line Markdown walls nobody reads, burn LLM tokens hand-transcribing file lists, hashes, and delivery reports, and still rely on the model "remembering" to follow rules.

**Gantry-SDD takes a different architectural stance:** treat an LLM like a rocket engine and build a **rigid external engineering gantry** around the repository.

- **Semantic design, trade-offs, and judgment** belong to humans and the model.
- **State locks, SHA256 freshness verification, feature-branch baseline checkpoints, evidence harvesting, and delivery receipts** move down into **zero-dependency, zero-LLM-token Python scripts**.

```mermaid
flowchart LR
    subgraph CP["Human Control Plane"]
        C1["Read-only discovery"]
        C2["plan-view.html visual review"]
        C3["Explicit wave approvals"]
        C4["Plain-language stage recaps"]
    end

    subgraph SHELL["Deterministic Engineering Shell · 0 LLM Tokens"]
        S1["sdd_stage.py · stage plumbing"]
        S2["code_snapshot · SHA256 freshness lock"]
        S3["baseline.py · b1..bN safe rollback"]
        S4["sdd_trace.py · atomic evidence ledger"]
    end

    subgraph EXEC["Agent Execution Plane"]
        E1["Explicit stage skills"]
        E2["plans/0N-*.md execution specs"]
        E3["Optional $sdd-agents delegation"]
        E4["Feature branch & single-writer isolation"]
    end

    CP -- "Approve" --> SHELL
    SHELL -- "Gate & dispatch" --> EXEC
    EXEC -- "Edits & command facts" --> SHELL
    SHELL -- "Verified evidence" --> CP
```

Read the full rationale in [Design Philosophy](docs/philosophy.md).

---

## Core Pillars

1. **Read-Only Discovery + Two-Speed Execution**  
   Ordinary conversation is strictly read-only—no accidental edits or deployments during debugging or design talks. Complex work flows through explicit stages (`$sdd-plan` -> `$sdd-implementation` -> `$sdd-verify` -> `$sdd-baseline` -> `$sdd-delivery`), while bounded low-risk fixes take the audited `$sdd-direct` fast path (recording `.sdd/direct/YYYY-MM-DD-<slug>.md`).
2. **Two-Layer Plans & Frozen Offline Visual Workbench**  
   `plan-index.md` is the **Human Review Brief**; `plans/0N-*.md` are the **Agent Execution Specs**. `render_plan_view.py` compiles them into a self-contained offline HTML dashboard (`plan-view.html`) with Light/Dark themes, container-aware C4 architecture diagrams (pan/zoom + component-to-file hover drill-down), annotated `[NEW]/[MOD]/[DEL]` change trees, surfaced Open Decisions, and evidence previews—with **zero tokens spent generating HTML/CSS**.
3. **Deterministic Engineering Shell (0 LLM Tokens)**  
   Pure Python stdlib scripts bind dedicated non-protected feature branches (`feat/sdd-<NNN-slug>`), fingerprint working trees and Plans with SHA256 (invalidating stale `Passed` reports on any edit), create/rollback verified multi-wave Git Baselines (`b1..bN`, auto-archiving local HEADs or using non-destructive `git revert` if pushed), and auto-generate `delivery.md` receipts.
4. **Repo-Local Atomic Trace Layer**  
   Lifecycle hooks capture objective execution facts—file edits, commands and exit codes, sub-agent links, compaction checkpoints, and out-of-band `external_edit` deltas via working-tree watermarks—into gitignored `.sdd/.trace/`, compile deterministic `.sdd/<NNN>/evidence-ledger.jsonl`, and provide bounded CLI queries (`summary`, `blame`, `timeline`, `query`, `show`).

---

## Quick Start (30 Seconds)

Install the global `sdd-sync` CLI once (requires Python 3.10+ and Git, zero third-party packages):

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
# 2. Choose your lane explicitly:
$sdd-direct fix stale SSE Last-Event-ID          # Bounded, low-risk fix (<= 3 files)
$sdd-plan create an Iteration from our discussion # Full/Lite Plan + plan-view.html
$sdd-plan approve 001
$sdd-run 001                                      # Implement -> Verify -> Repair loop
$sdd-baseline 001                                 # Lock verified Wave 1 as b1
$sdd-delivery 001                                 # Generate receipt, commit & push branch
```

> Using a private mirror or self-hosted Git (e.g. Gitea / GitLab)? Point `sdd-sync` at your own upstream via `$SDD_SYNC_SOURCE` or `~/.config/sdd-sync/config.json`. See [Sync & Upgrade Guide](docs/sync-and-upgrade.md).

---

## Harness Compatibility

Gantry-SDD separates portable repository rules and Python CLIs from thin host adapters:

| Harness | Support | Integration |
|---|---|---|
| **Antigravity (AGY)** | Native Hooks + Skills | `.agents/hooks.json` (`SessionStart`/`Stop` checks & atomic trace) + `.agents/skills/` |
| **Codex CLI** | Native Hooks + Skills | `.codex/hooks.json` + `.codex/config.toml` + `agents/openai.yaml` (`allow_implicit_invocation: false`) |
| **Pi Coding Agent** | Native Extension + Skills | `.pi/extensions/sdd-checks.ts` (`agent_settled` checks & trace) + `/skill:sdd-*` |
| **GitHub Copilot** | Repository Instructions | `.github/copilot-instructions.md` + portable Python CLIs |
| **Claude Code / Cursor / Others** | Portable Core | Reads `AGENTS.md` & `.agents/skills/`; run `sdd_stage.py`, `baseline.py`, and `sdd_trace.py` directly |

---

## Documentation Index

- **[Design Philosophy](docs/philosophy.md)** — Why Gantry-SDD was built, the control-plane split, 0-token deterministic engineering, and anti-hallucination trace design.
- **[Workflow & Stage Reference](docs/workflow.md)** — Complete guide to `$sdd-plan`, `$sdd-implementation`, `$sdd-verify`, `$sdd-baseline`, `$sdd-delivery`, `$sdd-direct`, `$sdd-run`, `$sdd-agents`, `$sdd-root`, and `.memory/`.
- **[Harness Adapters & Atomic Trace](docs/harnesses.md)** — Hook setup across AGY, Codex, Pi, and Copilot, plus `sdd_trace.py` query CLI and `plan-view.html` rendering.
- **[Sync, Upgrade & Private Mirrors](docs/sync-and-upgrade.md)** — One-command `sdd-sync` installation, conflict protection, pruning, and personal/self-hosted upstream configuration.

---

## Repository Self-Test

```bash
python .agents/scripts/check_repository.py
python -m unittest discover -s tests -v
```

Optional installed-Pi native compatibility validation:

```bash
node tests/check_pi_compat.mjs <path-to-installed-pi-coding-agent>
```

## License

Released under the [MIT License](LICENSE).
