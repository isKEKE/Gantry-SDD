# Harness Adapters, Visual Workbench & Atomic Trace

Gantry-SDD keeps its workflow rules and Python tooling harness-neutral while providing native lifecycle adapters for Antigravity (AGY), Codex CLI, Pi, and GitHub Copilot.

---

## 1. Host Adapters

None of the bundled lifecycle hooks start an SDD stage, approve a Plan, or trigger Delivery—they only validate repository hygiene and harvest objective execution traces.

### Antigravity (AGY)
- **Registration**: `.agents/hooks.json` and `.agents/plugins/gantry-sdd/`
- **Lifecycle Hooks**:
  - `SessionStart`: runs `.agents/scripts/sdd_trace.py --agy-session-start`, emitting a compact live state card (branch, active iteration, code SHA, dirty count, recent checks).
  - `Stop`: runs `.agents/scripts/check_repository.py --agy-stop` (emits strict protojson `{"decision": "continue", "reason": "..."}` at most once per turn on blocking `.sdd/` naming errors, and `{}` otherwise) and `.agents/scripts/sdd_trace.py --agy-stop` for zero-tool-latency trace harvesting.
- **Explicit invocation**: every skill defines `disable-model-invocation: true` in `SKILL.md`.
- **Repo-Scoped Side-Pane Plugin (`.agents/plugins/gantry-sdd/`)**:
  - Discovered automatically at workspace scope (`CUSTOMIZATION_SCOPE_WORKSPACE`) only in repositories synced with Gantry-SDD—never pollutes non-SDD workspaces.
  - **Zero downstream dependencies**: `server.py` runs on pure Python 3 stdlib over MCP stdio JSON-RPC 2.0 and serves the pre-built offline single-file UI (`ui/panel.html`, bundled upstream with `@modelcontextprotocol/ext-apps` + `esbuild`, zero external CDN requests).
  - **Zero model tool bloat**: exposes only 1 `aux_pane` entrypoint (`open_sdd_panel`, `hideFloatingComposer: true`); all 8 local actions (`sdd_status`, `sdd_plan_init`, `sdd_plan_approve`, `sdd_deliver_exec`, `sdd_baseline_create`, `sdd_baseline_rollback`, `sdd_plan_open`, `sdd_plan_render`) declare `visibility: ["app"]` so the model never sees them.
  - **Opening the panel**: open the AGY side pane `+` menu and select **Gantry SDD** (or invoke `open_sdd_panel`). Clicking **Plan View** opens `.sdd/<NNN>/plan-view.html` in the system default browser; clicking **Approve & Run** runs local `plan-approve` first and then dispatches `$sdd-run` into a new or current chat session.
  - **Platform & multi-window notes**: `mcp_config.json` invokes `python -u ${PLUGIN_ROOT}/server.py --repo ${PLUGIN_ROOT}/../../..` (on POSIX hosts without a `python` shim, alias `python` to `python3` or adjust the command locally). Because AGY namespaces workspace plugin servers as `gantry-sdd_sdd` (`<plugin>_<server>`), when opening two distinct SDD repositories in parallel AGY windows verify each pane displays the expected repository name in the top header and refresh MCP servers if needed.

### Codex CLI
- **Registration**: `.codex/hooks.json` and `.codex/config.toml`
- **Behavior**:
  - Resolves the Git root automatically (including Windows and subdirectory launches).
  - Runs `check_repository.py --codex-stop` at `Stop` and `sdd_trace.py --codex-session-start` / `--codex-stop` across `SessionStart` and `Stop`.
  - After syncing or editing hooks, inspect and trust them via `/hooks` inside Codex (untrusted hooks are skipped).
- **Explicit invocation**: each skill includes `agents/openai.yaml` with `allow_implicit_invocation: false`.

### Pi Coding Agent
- **Registration**: `.pi/extensions/sdd-checks.ts`
- **Behavior**:
  - After `/reload`, runs `check_repository.py` (notifications only) and `sdd_trace.py --pi-stop` (fail-open trace harvest) at `agent_settled` without triggering an extra turn.
  - Requires only Git and Python—zero npm dependencies.
- **Explicit invocation**: invoke stages via `/skill:sdd-plan`, `/skill:sdd-run 001`, etc.

### GitHub Copilot & Generic Harnesses (Claude Code / Cursor / Windsurf)
- `.github/copilot-instructions.md` mirrors the core repository contract for Copilot.
- Any agent harness that reads `AGENTS.md` and `.agents/skills/` can follow Gantry-SDD immediately and run `.agents/scripts/sdd_stage.py`, `baseline.py`, `code_snapshot.py`, and `render_plan_view.py` directly.

### Cross-Harness UI Extension Contract (`status --json`)
Because all state derivation, wave/task progress, snapshot freshness, file classification, and mechanical actions live inside `.agents/scripts/sdd_stage.py`, future thin UI adapters for other harnesses reuse the exact same JSON contract without duplicating workflow logic:
- **Pi Coding Agent**: status footer or `/sdd` command reading `sdd_stage.py status --json`.
- **Codex CLI**: `/statusline` widget or wrapper reading `sdd_stage.py status --json`.
- **Claude Code / Generic CLI**: lightweight terminal HUD or hook calling `sdd_stage.py status --json`, `plan-approve`, `plan-open`, and `deliver-exec`.

---

## 2. Offline Visual Plan Workbench (`plan-view.html`)

`.agents/skills/sdd-plan/scripts/render_plan_view.py` renders `.sdd/<NNN>/plan-index.md` and `plans/0N-*.md` (or a structured JSON file conforming to `assets/plan-view-schema.json`) into a self-contained offline `.sdd/<NNN>/plan-view.html` using the frozen template `.agents/skills/sdd-plan/assets/plan-view-template.html`:

```bash
python .agents/skills/sdd-plan/scripts/render_plan_view.py 001 --theme auto --open
python .agents/skills/sdd-plan/scripts/render_plan_view.py --from-json content.json --theme dark --out plan-view.html
```

Capabilities:
- 1080p / 2K / 4K adaptive widescreen layout with Light and Dark themes.
- Container-aware orthogonal C4 architecture diagrams (`subgraph` boundaries, LR/TD flip, fullscreen pan/zoom, and `%% map:` component-to-file hover drill-down).
- Unified IDE directory tree with `[NEW]` / `[MOD]` / `[DEL]` badges and symbol outlines.
- Surfaced Open Decisions, risks, Task-bound checks, evidence image Lightbox, and compiled Atomic Trace summary card.
- Zero external CDN requests—100% offline, gitignored, and excluded from `code_snapshot.py` code digests.

---

## 3. Repo-Local Atomic Trace Layer (`sdd_trace.py`)

Raw per-session trace shards and working-tree watermarks live under gitignored `.sdd/.trace/`. Credentials (tokens, bearer headers, passwords) are redacted while real repository paths are preserved.

**Mandatory bounded read path**: Agents and humans inspect execution history through the bounded CLI—never by loading raw `.sdd/.trace/` JSONL shards into context:

```bash
python .agents/scripts/sdd_trace.py compile 001
python .agents/scripts/sdd_trace.py summary 001
python .agents/scripts/sdd_trace.py blame src/module.py
python .agents/scripts/sdd_trace.py timeline 001
python .agents/scripts/sdd_trace.py query 001 --kind cmd --failed
python .agents/scripts/sdd_trace.py show ev:001#001
```

What gets captured:
- File edits/writes (repeated edits to the same file within a session compact with edit counts).
- Executed commands, exit codes (including asynchronous background task completion upgrades), and compact output summaries.
- Sub-agent parent-child links, compaction checkpoints, and token rollups.
- Non-agent manual workspace modifications (`external_edit`) detected via working-tree watermarks between hook runs.
- Deterministic compilation into tracked `.sdd/<NNN>/evidence-ledger.jsonl` with stable `ev:<NNN>#...` IDs (excluded from code digests so compiling evidence never invalidates verification).

---

## 4. Verification Snapshot & Delivery Gate Scripts

You can also invoke the underlying deterministic validators directly from any repository root:

```bash
python .agents/scripts/check_repository.py
python .agents/skills/sdd-verify/scripts/code_snapshot.py 001
python .agents/skills/sdd-verify/scripts/code_snapshot.py 001 --check
python .codex/hooks/check_iteration_delivery.py 001 --check-staged
```
