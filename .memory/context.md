# Shared Context

## Current Focus
None

## Active Iteration
None

## Open Decisions and Blockers
None

## Recent Activity

2026-12-20 — direct: Prepared Gantry-SDD for public MIT open-source release on GitHub: removed tracked `.codex/.env`, decoupled `sdd_sync.py` defaults to GitHub with `$SDD_SYNC_SOURCE`/`$SDD_SYNC_FALLBACK_URL`/`$SDD_SYNC_LOCAL_PATH` and `~/.config/sdd-sync/config.json` overrides, added `LICENSE`, rewrote bilingual `README.md` / `README.zh-CN.md`, and created `docs/` (`philosophy.md`, `workflow.md`, `harnesses.md`, `sync-and-upgrade.md`); `LICENSE`, `README.md`, `README.zh-CN.md`, `docs/*`, `AGENTS.md`, `.gitignore`, `.agents/scripts/sdd_sync.py`, `tests/test_sdd_checks.py`.

2026-12-20 — direct: Added unified deterministic stage CLI (`.agents/scripts/sdd_stage.py` for `plan-init`, `plan-render`, `verify-prep`, `verify-finalize`, `deliver-prep`), slimmed `verify.md` (machine-managed header/facts + mandatory anti-omission G1 checklist), replaced hand-authored `delivery.md` with 0-token auto-generated receipts, stripped redundant Implementation backfills and mid-run `.memory/` rewrites, and added repo-scoped Stage Completion Human Output Contract (preserving full depth during exploration/clarification); `.agents/scripts/sdd_stage.py`, `.agents/scripts/sdd_sync.py`, `.codex/hooks/check_iteration_delivery.py`, `.agents/skills/**`, `AGENTS.md`, `README.md`, `.github/copilot-instructions.md`, `tests/test_sdd_checks.py`.

2026-12-17 — direct: Added one-command downstream SDD sync CLI (`.agents/scripts/sdd_sync.py`) with `--install-global` shims for Windows/WSL `~/.local/bin/sdd-sync`, custom `AGENTS.md` conflict protection, idempotent `.gitignore` merge, stale `sdd-*` file pruning, `.agents/.sdd-version.json` manifest, and upstream script auto-delegation; `.agents/scripts/sdd_sync.py`, `README.md`, `tests/test_sdd_checks.py`.

2026-12-16 — direct: Hardened V1 Atomic Trace (`v2.2.1`–`v2.2.2`) in `sdd_trace.py` based on live multi-agent audits: added mid-turn live transcript sweep before `compile`/queries (trimming in-flight trailing turns with strict `ANTIGRAVITY_PROJECT_ID` + `workspacePaths` cross-repo isolation), fixed background-task `pending_cmds` off-by-one shift with `SYSTEM_MESSAGE` exit-code upgrades, added positional `<iteration>` and `--kind`/`--type` aliases on `query`/`timeline`, filtered self-trace plumbing commands, compacted multi-line inline scripts, and collapsed repeated `(session, path)` `file_mut` entries with edit counts; `.agents/scripts/sdd_trace.py`, `tests/test_sdd_checks.py`.

2026-12-16 — direct: Added V1 Repo-Local Atomic Trace Layer (`sdd_trace.py`) with `SessionStart`/`Stop` hooks across AGY, Codex, and Pi, working-tree watermark `external_edit` detection, credential-only redaction preserving real paths, deterministic `evidence-ledger.jsonl` compilation, bounded query CLI (`summary`/`blame`/`timeline`/`query`/`show`), lean `ev:<NNN>#...` backfill templates/skills, and offline HTML Trace card in `plan-view.html`; `.agents/scripts/sdd_trace.py`, `.agents/hooks.json`, `.codex/hooks.json`, `.pi/extensions/sdd-checks.ts`, `.codex/hooks/check_iteration_names.py`, `.gitignore`, `.agents/skills/**`, `AGENTS.md`, `README.md`, `.github/copilot-instructions.md`, `tests/test_sdd_checks.py`.

2026-12-11 — direct: Added explicit `$sdd-direct` fast-path skill with read-only default conversation and interactive confirmation gate, reserved `.sdd/direct/YYYY-MM-DD-<short-slug>.md` validation in `check_iteration_names.py`, isolated clean starter memory templates under `.agents/skills/sdd-memory/assets/*.template` with auto-bootstrap when absent, and added Antigravity (AGY) `.agents/hooks.json` + `check_repository.py --agy-stop` adapter; `.agents/skills/sdd-direct/`, `.agents/skills/sdd-memory/`, `.agents/hooks.json`, `.agents/scripts/check_repository.py`, `AGENTS.md`, `README.md`, `.github/copilot-instructions.md`, `.codex/hooks/check_iteration_names.py`, `tests/`.

2026-12-09 — direct: Redesigned `sdd-agents` around Worker + fresh-context Verifier + `$sdd-agents $sdd-run` loops (retired Delivery agent, allowed transparent read-only exploration outside `sdd-agents`), replaced copy-paste envelopes with thin Pointer+Delta briefs (`worker-brief.md`, `verifier-brief.md`), unlocked within-Plan parallel Tasks via Single-Writer + isolated/shared workspace + Integration Gate, and aligned with SDD v2 feature-branch/Active Wave/`Baselined (bN)` guards; `.agents/skills/sdd-agents/`, `AGENTS.md`, `sdd-run`, `sdd-plan`, `sdd-memory`, `sdd-verify`, `README.md`, `tests/`.

2026-12-08 — direct: Finalized SDD v2 upgrade on `main`: feature-branch binding, verified multi-Baseline checkpoints & safe rollback (`sdd-baseline`, `baseline.py`), Delivery branch guard, two-layer Human Review Brief / Agent Execution Spec Plan templates, and frozen offline 1080p/2K/4K Light/Dark Plan Review template (`assets/plan-view-template.html`, `plan-view-schema.json`, `render_plan_view.py`) featuring container-aware C4 architecture diagrams, unified IDE code outline, Task-bound checks, and evidence Lightbox.

## Next Action
None (Gantry-SDD v2.3.0 open-source release ready on `main`).
