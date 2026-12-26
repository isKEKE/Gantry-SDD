# Sync, Upgrade & Private Mirror Configuration (`sdd-sync`)

`sdd-sync` installs or upgrades Gantry-SDD framework files in any downstream Git repository with one command while protecting project-specific state.

---

## 1. One-Time Global Install

Clone Gantry-SDD once and install the global `sdd-sync` shim into `~/.local/bin` together with the global multi-repo AGY side-pane plugin into `~/.gemini/config/plugins/gantry-sdd/` (works on Windows PowerShell/CMD, WSL, macOS, and Linux):

```bash
git clone https://github.com/isKEKE/Gantry-SDD.git
python Gantry-SDD/.agents/scripts/sdd_sync.py --install-global
```

Ensure `~/.local/bin` is on your `PATH`. To install or update only the global AGY side-pane plugin later from anywhere, run:

```bash
sdd-sync --install-agy-plugin
```

---

## 2. Everyday Usage in Downstream Repos

Run inside any target repository root:

```bash
sdd-sync                       # Sync latest main, register repo in repos.json, prune legacy repo plugin, run check
sdd-sync --dry-run             # Preview created/updated/pruned files without writing
sdd-sync --ref v2.3.0          # Pin a specific tag, branch, or commit SHA
sdd-sync --local               # Sync from a configured local Gantry-SDD checkout
sdd-sync --force-agents        # Explicitly overwrite a customized AGENTS.md
sdd-sync --self-update         # Also refresh ~/.local/bin/sdd-sync and any installed global AGY plugin
sdd-sync --install-agy-plugin  # Install or update only ~/.gemini/config/plugins/gantry-sdd/
sdd-sync --version-info        # Print currently synced version manifest
```

---

## 3. What Gets Synced vs. Preserved

| Category | Behavior |
|---|---|
| **Synced framework files** | `AGENTS.md`, `.agents/`, `.codex/` (excluding `.codex/.env`), `.pi/`, `.github/copilot-instructions.md` |
| **Merged idempotently** | Missing SDD rules from `.gitignore` are appended under `# SDD Starter` without touching existing lines |
| **Pruned automatically** | Obsolete files previously managed by `sdd-sync`, removed files inside upstream `.agents/skills/sdd-*`, and legacy workspace-scoped `.agents/plugins/gantry-sdd/` directories (migrated to the global AGY plugin) |
| **Always preserved** | `.memory/`, `.sdd/`, custom non-`sdd-*` skills under `.agents/skills/`, third-party custom plugins under `.agents/plugins/`, project `README.md`, `docs/`, `LICENSE`, `tests/` |
| **Multi-repo registry** | Registers each synced repository in `~/.config/sdd-sync/repos.json` (overridable via `$SDD_SYNC_REPOS_PATH`) so the global AGY side pane can switch projects in one click |
| **Global AGY plugin** | Installed once into `~/.gemini/config/plugins/gantry-sdd/` (`$GANTRY_SDD_AGY_PLUGIN_DIR`) via `--install-global` or `--install-agy-plugin` and refreshed on `--self-update` if already installed; upstream `plugins/` and `tools/` never leak into downstream repos |
| **Conflict-protected** | Customized `AGENTS.md` files (extra headings or local edits since last sync) are never overwritten unless `--force-agents` is passed |
| **Version tracking** | Records synced commit, tag, source, and managed file list in `.agents/.sdd-version.json` |

---

## 4. Configuring Private Mirrors or Custom Upstreams

If you host an internal mirror (for example, a company GitLab or homelab Gitea instance) or develop Gantry-SDD locally, keep private URLs and paths **completely out of the repository** by configuring them in your personal environment.

### Resolution Precedence

1. CLI flag: `--source <url-or-path>`
2. Environment variables:
   - `SDD_SYNC_SOURCE`: primary Git URL or local path
   - `SDD_SYNC_FALLBACK_URL`: optional fallback Git URL tried automatically if the primary clone fails
   - `SDD_SYNC_LOCAL_PATH`: local checkout path used when running `sdd-sync --local`
   - `SDD_SYNC_CONFIG`: optional custom path to a JSON config file
3. User config file: `~/.config/sdd-sync/config.json`
4. Built-in default: `https://github.com/isKEKE/Gantry-SDD.git`

### Example `~/.config/sdd-sync/config.json`

```json
{
  "source": "https://git.internal.example/org/Gantry-SDD.git",
  "fallback_url": "http://192.168.1.10:3000/org/Gantry-SDD.git",
  "local_path": "/path/to/local/Gantry-SDD"
}
```

With this file in your home directory (outside any Git repository), plain `sdd-sync` automatically pulls from your internal mirror with automatic LAN fallback, while the open-source codebase remains 100% clean and portable.

---

## 5. Manual Copy Fallback

If you prefer not to install `sdd-sync`:

1. Copy only `AGENTS.md`, `.agents/`, `.codex/`, `.pi/`, and `.github/copilot-instructions.md` into the target repository root, plus the ignore rules from `.gitignore`.
2. Do **not** copy Gantry-SDD's own `.memory/context.md` or `.memory/project-map.md`.
3. When you invoke `$sdd-plan` or `$sdd-direct` in the target repo, `sdd-memory` automatically initializes missing `.memory/` files from `.agents/skills/sdd-memory/assets/*.template`.
