# Shared Context

## Current Focus
Deliver verified Iteration `001-agy-sidepane-plugin` (deterministic stage JSON/mechanical CLI + repo-scoped AGY MCP App side-pane plugin + `sdd-sync` & sanitized design baseline).

## Active Iteration
None

## Open Decisions and Blockers
None

## Recent Activity
2026-12-26 — delivery: Delivered `001-agy-sidepane-plugin` on branch `feat/sdd-001-agy-sidepane-plugin` (deliver agy-sidepane-plugin); .sdd/001-agy-sidepane-plugin/delivery.md.

2026-12-26 — verify: Approved and completed `$sdd-run 001 all` (`P01`–`P03`) plus live-review polish (compact collapsible file tree, right-edge clipping fix, clickable 4-stage read-only review with Verify G1 checklist, and atomic `deliver-exec` ledger restaging/rollback fix) with formal verification `Passed` (`Complete`); `.sdd/001-agy-sidepane-plugin/verify.md`.

2026-12-25 — plan: Created Full Iteration Plan `001-agy-sidepane-plugin` (Waves `P01`–`P03`) on feature branch `feat/sdd-001-agy-sidepane-plugin` with all 5 key decisions confirmed (`CD-01`–`CD-05`) and rendered `plan-view.html`; `.sdd/001-agy-sidepane-plugin/plan-index.md`, `.sdd/001-agy-sidepane-plugin/plans/01..03-*.md`.

2026-12-20 — direct: Upgraded `README.md`, `README.zh-CN.md`, and `docs/workflow.md` to editorial layout with 6 custom Light/Dark vector SVGs (`docs/assets/hero-*.svg`, `arch-*.svg`, `workflow-*.svg`) under explicit `$sdd-root`; `README.md`, `README.zh-CN.md`, `docs/workflow.md`, `docs/assets/*.svg`, `.memory/project-map.md`.

2026-12-20 — direct: Replaced misaligned ASCII architecture boxes in `README.md` and `README.zh-CN.md` with GitHub-native Mermaid `flowchart LR` diagrams; .sdd/direct/2026-12-20-readme-mermaid-diagram.md

2026-12-20 — direct: Prepared Gantry-SDD for public MIT open-source release on GitHub: removed tracked `.codex/.env`, decoupled `sdd_sync.py` defaults to GitHub with `$SDD_SYNC_SOURCE`/`$SDD_SYNC_FALLBACK_URL`/`$SDD_SYNC_LOCAL_PATH` and `~/.config/sdd-sync/config.json` overrides, added `LICENSE`, rewrote bilingual `README.md` / `README.zh-CN.md`, and created `docs/` (`philosophy.md`, `workflow.md`, `harnesses.md`, `sync-and-upgrade.md`); `LICENSE`, `README.md`, `README.zh-CN.md`, `docs/*`, `AGENTS.md`, `.gitignore`, `.agents/scripts/sdd_sync.py`, `tests/test_sdd_checks.py`.

2026-12-20 — direct: Added unified deterministic stage CLI (`.agents/scripts/sdd_stage.py` for `plan-init`, `plan-render`, `verify-prep`, `verify-finalize`, `deliver-prep`), slimmed `verify.md` (machine-managed header/facts + mandatory anti-omission G1 checklist), replaced hand-authored `delivery.md` with 0-token auto-generated receipts, stripped redundant Implementation backfills and mid-run `.memory/` rewrites, and added repo-scoped Stage Completion Human Output Contract (preserving full depth during exploration/clarification); `.agents/scripts/sdd_stage.py`, `.agents/scripts/sdd_sync.py`, `.codex/hooks/check_iteration_delivery.py`, `.agents/skills/**`, `AGENTS.md`, `README.md`, `.github/copilot-instructions.md`, `tests/test_sdd_checks.py`.

2026-12-17 — direct: Added one-command downstream SDD sync CLI (`.agents/scripts/sdd_sync.py`) with `--install-global` shims for Windows/WSL `~/.local/bin/sdd-sync`, custom `AGENTS.md` conflict protection, idempotent `.gitignore` merge, stale `sdd-*` file pruning, `.agents/.sdd-version.json` manifest, and upstream script auto-delegation; `.agents/scripts/sdd_sync.py`, `README.md`, `tests/test_sdd_checks.py`.

## Next Action
None
