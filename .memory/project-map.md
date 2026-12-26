# Project Map

## Technology Stack
| Area | Technology | Purpose |
|---|---|---|
| SDD workflow | Markdown skills and templates | Define stages, multi-Baseline feature-branch workflow, Human/Agent layered Plans, continuous runs, Goal handling, memory, and delegation |
| Repository automation | Python 3, standard library unittest | Shared checks, code/Plan fingerprints, feature-branch Baseline/rollback CLI, offline HTML Plan visualizer, deterministic stage plumbing, atomic trace ledger, Delivery gates, and regression tests |
| Harness adapters | Antigravity (AGY) JSON hooks & global singleton multi-repo MCP App side-pane plugin, Codex TOML/JSON, Pi TypeScript extension | Register native lifecycle checks, explicit-only skill invocation, and zero-token multi-repo AGY side-pane control plane across hosts |
| Upstream UI build | Node.js, TypeScript, esbuild, `@modelcontextprotocol/ext-apps` (dev-only under `tools/agy-sidepane/`) | Compile the offline single-file Style A v4 AGY side-pane bundle (`plugins/gantry-sdd/ui/panel.html`); never synced downstream |
| Documentation | Bilingual Markdown (`README.md`, `README.zh-CN.md`, `docs/`) | Public onboarding entrypoints, design philosophy, stage reference, harness integration, and sync configuration guides |

## Directory Tree
```text
.
├── AGENTS.md
├── LICENSE
├── README.md
├── README.zh-CN.md
├── docs/
│   ├── assets/ (hero-{dark,light}.svg, arch-{dark,light}.svg, workflow-{dark,light}.svg)
│   ├── design/ (sdd-agy-sidepane-v4.fig)
│   ├── philosophy.md
│   ├── workflow.md
│   ├── harnesses.md
│   └── sync-and-upgrade.md
├── plugins/
│   └── gantry-sdd/ (plugin.json, mcp_config.json, hooks.json, track_workspace.py, server.py, ui/panel.html)
├── tools/
│   └── agy-sidepane/ (upstream-only TypeScript/esbuild builder for panel.html)
├── .agents/
│   ├── hooks.json
│   ├── scripts/ (check_repository.py, sdd_stage.py, sdd_sync.py, sdd_trace.py)
│   └── skills/
│       ├── sdd-plan/ (SKILL.md, assets/ Full & Lite templates + frozen HTML template & schema, scripts/render_plan_view.py)
│       ├── sdd-implementation/ (SKILL.md)
│       ├── sdd-verify/ (SKILL.md, assets/, scripts/code_snapshot.py)
│       ├── sdd-baseline/ (SKILL.md, agents/, scripts/baseline.py)
│       ├── sdd-delivery/ (SKILL.md, assets/)
│       ├── sdd-direct/ (SKILL.md, agents/, assets/direct-record.md)
│       ├── sdd-run/ (SKILL.md, agents/, references/goal-execution.md)
│       ├── sdd-root/ (SKILL.md, agents/)
│       ├── sdd-memory/ (SKILL.md, assets/ context.md.template & project-map.md.template)
│       └── sdd-agents/ (SKILL.md, assets/ worker & verifier briefs, references/orchestration.md)
├── .codex/
│   ├── config.toml
│   ├── hooks.json
│   └── hooks/*.py
├── .pi/extensions/sdd-checks.ts
├── tests/ (Python regression suite and optional Pi SDK integration check)
├── .github/copilot-instructions.md
└── .memory/
    ├── context.md
    └── project-map.md
```

## Path Descriptions
| Path | Description |
|---|---|
| `AGENTS.md` | Repository-wide Gantry-SDD workflow, stage invocation, branch/baseline rules, and editing boundaries. |
| `LICENSE` | MIT open-source license. |
| `README.md` | Concise English landing page, value proposition, quick start, and documentation index. |
| `README.zh-CN.md` | Simplified Chinese landing page, value proposition, quick start, and documentation index. |
| `docs/assets/` | Dual-theme (Light/Dark) custom vector SVGs for Hero banner, System Architecture, and End-to-End Workflow diagrams. |
| `docs/design/` | Sanitized OpenPencil Style A v4 design baseline (`sdd-agy-sidepane-v4.fig`) for the AGY side-pane UI. |
| `plugins/gantry-sdd/` | Upstream source for the global singleton multi-repo AGY MCP App side-pane plugin (pure Python 3 stdlib `server.py` + fail-open active-workspace `hooks.json`/`track_workspace.py` + pre-built offline `ui/panel.html`, installed to `~/.gemini/config/plugins/gantry-sdd/` via `sdd-sync`). |
| `tools/agy-sidepane/` | Upstream-only TypeScript + `@modelcontextprotocol/ext-apps` + `esbuild` toolchain compiling `plugins/gantry-sdd/ui/panel.html` (excluded from downstream `sdd-sync`). |
| `docs/philosophy.md` | Architecture and design philosophy explaining why Gantry-SDD exists and how it splits human control from deterministic engineering. |
| `docs/workflow.md` | Detailed lifecycle guide for all SDD stages, Baselines, `$sdd-direct`, `$sdd-run`, `$sdd-agents`, and `$sdd-root`. |
| `docs/harnesses.md` | Harness integration guide for Antigravity (AGY), Codex, Pi, GitHub Copilot, and generic AGENTS-compatible tools. |
| `docs/sync-and-upgrade.md` | Guide for installing, upgrading, and configuring private/custom upstream sources with `sdd-sync`. |
| `.agents/skills/sdd-plan/` | Two-layer Plan workflow (Human Review Brief + Agent Execution Spec), feature-branch binding, wave approval, frozen Light/Dark HTML template (`assets/plan-view-template.html`, `plan-view-schema.json`), and `scripts/render_plan_view.py`. |
| `.agents/skills/sdd-implementation/` | Implementation-stage workflow scoped to the approved active wave on the feature branch. |
| `.agents/skills/sdd-verify/` | Verification workflow, template, and code/Plan snapshot helper. |
| `.agents/skills/sdd-baseline/` | Feature-branch guard, verified `b1..bN` Baseline commit creator, history lister, and safe rollback CLI (`scripts/baseline.py`). |
| `.agents/skills/sdd-delivery/` | Final Delivery workflow and template, verifying branch guard, fresh snapshots, Baseline summary, and staged content. |
| `.agents/skills/sdd-direct/` | Explicitly invoked or interactively confirmed fast path for bounded, low-risk changes with lightweight `.sdd/direct/YYYY-MM-DD-<short-slug>.md` trace records and memory handoff. |
| `.agents/skills/sdd-run/` | Explicit approved Implementation/Verify/repair orchestration and cross-harness Goal execution contract. |
| `.agents/skills/sdd-root/` | User-invoked, task-scoped authority over SDD workflow rules. |
| `.agents/skills/sdd-memory/` | Rules for maintaining repository context and project map across stages, Baseline checkpoints, and `$sdd-direct` changes, plus clean starter templates (`assets/*.template`) for auto-bootstrap without overwriting downstream memory. |
| `.agents/skills/sdd-agents/` | Explicit Worker/Verifier/`sdd-run` delegation protocol: Spawn Gate, Single-Writer isolation, Integration Gate, capability-tier routing, and thin Pointer+Delta dispatch briefs. |
| `.agents/hooks.json` | Antigravity (AGY) workspace `Stop` (`sdd-checks`) and `SessionStart`/`Stop` (`sdd-trace`) hook registrations. |
| `.codex/config.toml` | Project-level Codex settings. |
| `.codex/hooks.json` | Codex `SessionStart` and `Stop` hook registrations (`check_repository.py` and `sdd_trace.py`). |
| `.agents/scripts/check_repository.py` | Shared repository checker and Stop JSON adapters for Antigravity (`--agy-stop`) and Codex (`--codex-stop`). |
| `.agents/scripts/sdd_stage.py` | Unified deterministic SDD stage automation CLI (`status`, `plan-init`, `plan-approve`, `plan-open`, `plan-render`, `verify-prep`, `verify-finalize`, `deliver-prep`, `deliver-exec`) managing state JSON, snapshots, `verify.md` machine blocks, and 0-token delivery. |
| `.agents/scripts/sdd_sync.py` | One-command downstream Gantry-SDD sync CLI with GitHub default, configurable env/file overrides, global AGY plugin installer (`--install-global`/`--install-agy-plugin`/`--self-update`), `repos.json` registry, conflict guards, and legacy/stale file pruning. |
| `.agents/scripts/sdd_trace.py` | V1 repo-local atomic trace harvester (`SessionStart`/`Stop`), working-tree watermark `external_edit` detector, `evidence-ledger.jsonl` compiler, and bounded query CLI (`summary`, `blame`, `timeline`, `query`, `show`). |
| `.codex/hooks/` | Repository checks and explicitly invoked target Iteration Delivery gate (with feature-branch verification). |
| `.pi/extensions/sdd-checks.ts` | Pi `agent_settled` repository checks (notifications only) and fail-open V1 atomic trace harvest. |
| `tests/` | Disposable Git regression tests and optional installed-Pi compatibility check. |
| `.github/copilot-instructions.md` | Repository instructions for GitHub Copilot. |
| `.memory/context.md` | Bounded cross-session focus, activity, and next-action state. |
| `.memory/project-map.md` | Maintained repository technology and directory map. |
