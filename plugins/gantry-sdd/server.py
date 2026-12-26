#!/usr/bin/env python3
"""Pure Python 3 stdlib stateless multi-repo MCP App stdio server for Gantry-SDD.

Installed once globally (e.g. `~/.gemini/config/plugins/gantry-sdd/`), this single
server process routes every tool call dynamically to the target repository's own
`.agents/scripts/sdd_stage.py` and `baseline.py` CLIs.

Exposes 1 aux_pane entrypoint tool (`open_sdd_panel`) and 9 app-only tools
(`visibility: ["app"]`), including `sdd_list_repos`, with graceful onboarding
states for non-SDD or outdated repositories. Zero third-party dependencies.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

PLUGIN_ROOT = Path(__file__).resolve().parent
APP_URI = "ui://gantry-sdd/panel.html"
APP_MIME = "text/html;profile=mcp-app"
SERVER_INFO = {"name": "gantry-sdd", "version": "2.0.0"}
ACTIVE_STATE_FILENAME = "active-workspace.json"
_WIN_DRIVE_PREFIX_RE = re.compile(r"^/[A-Za-z]:(?:$|/)")

APP_ONLY_META = {"ui": {"visibility": ["app"]}}
PANE_ENTRYPOINT_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {
                "type": "aux_pane",
                "title": "Gantry SDD",
                "hideFloatingComposer": True,
            }
        ]
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_data_dir(explicit: str | None = None) -> Path:
    for candidate in (explicit, os.environ.get("PLUGIN_DATA")):
        if candidate:
            cleaned = str(candidate).strip()
            if cleaned and "${" not in cleaned:
                return Path(cleaned).expanduser().resolve()
    return (Path.home() / ".config" / "gantry-sdd").resolve()


def resolve_repos_file() -> Path:
    override = os.environ.get("SDD_SYNC_REPOS_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".config" / "sdd-sync" / "repos.json").resolve()


def repo_dedupe_key(path: Path | str) -> str:
    raw = str(path).strip()
    if not raw:
        return ""
    try:
        resolved = str(Path(raw).expanduser().resolve())
    except OSError:
        resolved = raw
    norm = os.path.normcase(resolved).replace("\\", "/")
    if len(norm) > 1 and not (len(norm) == 3 and norm[1:3] == ":/"):
        norm = norm.rstrip("/")
    return norm


def _uri_or_path_to_path(raw: str | Path) -> Path | None:
    if isinstance(raw, Path):
        text = str(raw).strip()
    else:
        text = str(raw or "").strip()
    if not text:
        return None
    if text.lower().startswith("file://"):
        parsed = urlparse(text)
        decoded = unquote(parsed.path or "")
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            if len(parsed.netloc) == 2 and parsed.netloc[1] == ":":
                decoded = f"{parsed.netloc}{decoded}"
            else:
                decoded = f"//{parsed.netloc}{decoded}"
        elif _WIN_DRIVE_PREFIX_RE.match(decoded):
            decoded = decoded[1:]
        text = decoded
    if not text:
        return None
    try:
        return Path(text).expanduser().resolve()
    except OSError:
        return None


def _find_git_root(start_dir: Path) -> Path:
    for candidate in (start_dir, *start_dir.parents):
        git_marker = candidate / ".git"
        if git_marker.is_dir() or git_marker.is_file():
            return candidate
    return start_dir


def normalize_repo_path(raw: str | Path) -> Path | None:
    resolved = _uri_or_path_to_path(raw)
    if resolved is None or not resolved.exists():
        return None
    target_dir = resolved if resolved.is_dir() else resolved.parent
    if not target_dir.is_dir():
        return None
    return _find_git_root(target_dir)


def _read_git_branch_fast(repo: Path) -> str:
    """Read current Git branch quickly without spawning a subprocess when possible."""
    git_marker = repo / ".git"
    head_file: Path | None = None
    if git_marker.is_dir():
        head_file = git_marker / "HEAD"
    elif git_marker.is_file():
        try:
            text = git_marker.read_text(encoding="utf-8", errors="replace").strip()
            if text.startswith("gitdir:"):
                gd = text.split(":", 1)[1].strip()
                gd_path = Path(gd)
                if not gd_path.is_absolute():
                    gd_path = (repo / gd_path).resolve()
                head_file = gd_path / "HEAD"
        except OSError:
            head_file = None
    if head_file and head_file.is_file():
        try:
            head = head_file.read_text(encoding="utf-8", errors="replace").strip()
            if head.startswith("ref: refs/heads/"):
                return head[len("ref: refs/heads/"):]
            if head.startswith("ref: "):
                return head[len("ref: "):]
            if head:
                return head[:7]
        except OSError:
            pass
    return ""


def _stage_script(repo: Path) -> Path:
    return repo / ".agents/scripts/sdd_stage.py"


def _baseline_script(repo: Path) -> Path:
    return repo / ".agents/skills/sdd-baseline/scripts/baseline.py"


def _probe_repo_sdd_status(repo: Path | None) -> str:
    if repo is None:
        return "none"
    if not repo.is_dir():
        return "missing"
    stage_py = _stage_script(repo)
    if not stage_py.is_file():
        return "not_sdd"
    try:
        src = stage_py.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "outdated_sdd"
    if 'add_parser("status"' in src or "add_parser('status'" in src or "def cmd_status(" in src:
        return "ready"
    return "outdated_sdd"


def _read_json_file(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _read_active_workspace_state(data_dir: Path) -> dict[str, Any]:
    parsed = _read_json_file(data_dir / ACTIVE_STATE_FILENAME)
    return parsed if isinstance(parsed, dict) else {}


def _read_registered_repos() -> list[dict[str, str]]:
    parsed = _read_json_file(resolve_repos_file())
    entries: list[Any] = []
    if isinstance(parsed, dict) and isinstance(parsed.get("repos"), list):
        entries = parsed["repos"]
    elif isinstance(parsed, list):
        entries = parsed
    out: list[dict[str, str]] = []
    for item in entries:
        if isinstance(item, str) and item.strip():
            out.append({"path": item.strip(), "last_seen": ""})
        elif isinstance(item, dict) and str(item.get("path") or "").strip():
            out.append({
                "path": str(item["path"]).strip(),
                "last_seen": str(item.get("last_synced_at") or item.get("last_seen") or ""),
            })
    return out


def _extract_host_context_paths(obj: Any) -> list[Path]:
    """Probe optional MCP `_meta` or `initialize` params for host-supplied workspace URIs."""
    found: list[Path] = []
    seen: set[str] = set()

    def _add(raw: Any) -> None:
        if isinstance(raw, str) and raw.strip():
            p = normalize_repo_path(raw)
            if p is not None:
                k = repo_dedupe_key(p)
                if k and k not in seen:
                    seen.add(k)
                    found.append(p)
        elif isinstance(raw, list):
            for elem in raw:
                if isinstance(elem, dict):
                    _add(elem.get("uri") or elem.get("path"))
                else:
                    _add(elem)

    if not isinstance(obj, dict):
        return found

    for key in (
        "workspaceUri",
        "workspacePath",
        "workspacePaths",
        "workspaceUris",
        "workspaceFolders",
        "rootUri",
        "rootPath",
        "roots",
        "cwd",
        "repo",
        "com.google.antigravity/workspaceUri",
        "com.google.antigravity/workspacePath",
    ):
        if key in obj:
            _add(obj[key])

    for nested_key in ("com.google.antigravity/context", "context", "workspace"):
        nested = obj.get(nested_key)
        if isinstance(nested, dict):
            for p in _extract_host_context_paths(nested):
                k = repo_dedupe_key(p)
                if k and k not in seen:
                    seen.add(k)
                    found.append(p)

    return found


def load_repo_catalog(
    data_dir: Path,
    *,
    fallback_repo: Path | None = None,
    host_roots: list[Path] | None = None,
) -> dict[str, Any]:
    """Merge registered repos, hook-observed active/recent repos, and host roots."""
    active_state = _read_active_workspace_state(data_dir)
    active_raw = str(active_state.get("active_repo") or "").strip()
    active_repo = normalize_repo_path(active_raw) if active_raw else None
    active_key = repo_dedupe_key(active_repo) if active_repo else ""
    active_updated = str(active_state.get("updated_at") or "")

    entries_by_key: dict[str, dict[str, Any]] = {}

    def _register(raw_path: str | Path, source: str, last_seen: str = "") -> None:
        repo = normalize_repo_path(raw_path)
        if repo is None:
            return
        key = repo_dedupe_key(repo)
        if not key:
            return
        if key not in entries_by_key:
            sdd_status = _probe_repo_sdd_status(repo)
            entries_by_key[key] = {
                "path": str(repo),
                "name": repo.name or str(repo),
                "sdd_ready": sdd_status == "ready",
                "sdd_status": sdd_status,
                "branch": _read_git_branch_fast(repo),
                "is_active_hook": key == active_key,
                "sources": [source],
                "last_seen": last_seen,
            }
        else:
            existing = entries_by_key[key]
            if source not in existing["sources"]:
                existing["sources"].append(source)
            if last_seen and last_seen > existing.get("last_seen", ""):
                existing["last_seen"] = last_seen

    if active_repo is not None:
        _register(active_repo, "active_hook", active_updated)

    recent = active_state.get("recent_repos")
    if isinstance(recent, list):
        for item in recent:
            if isinstance(item, dict) and item.get("path"):
                _register(str(item["path"]), "hook_recent", str(item.get("last_seen") or ""))
            elif isinstance(item, str):
                _register(item, "hook_recent")

    for item in _read_registered_repos():
        _register(item["path"], "registry", item.get("last_seen", ""))

    if host_roots:
        for hr in host_roots:
            _register(hr, "host_context")

    if fallback_repo is not None:
        _register(fallback_repo, "cli_fallback")

    repos = sorted(
        entries_by_key.values(),
        key=lambda r: (
            0 if r["is_active_hook"] else 1,
            0 if r["sdd_ready"] else 1,
            r["name"].lower(),
            r["path"].lower(),
        ),
    )

    return {
        "ok": True,
        "active_hook_repo": str(active_repo) if active_repo else "",
        "active_hook_updated_at": active_updated,
        "repos": repos,
    }


def resolve_target_repo(
    args: dict[str, Any],
    *,
    data_dir: Path,
    fallback_repo: Path | None = None,
    call_meta: dict[str, Any] | None = None,
    host_roots: list[Path] | None = None,
) -> tuple[Path | None, dict[str, Any], list[dict[str, Any]]]:
    """Resolve target repo using priority: explicit > host_context > active_hook > cli_fallback > registry."""
    catalog_info = load_repo_catalog(
        data_dir,
        fallback_repo=fallback_repo,
        host_roots=host_roots,
    )
    active_hook_repo = catalog_info["active_hook_repo"]
    active_hook_updated_at = catalog_info["active_hook_updated_at"]
    active_key = repo_dedupe_key(active_hook_repo) if active_hook_repo else ""

    target_repo: Path | None = None
    source = "none"
    confidence = "none"

    # 1. Explicit `repo` tool argument
    raw_arg_repo = str(args.get("repo") or "").strip()
    if raw_arg_repo:
        norm = normalize_repo_path(raw_arg_repo)
        if norm is not None:
            target_repo = norm
            source = "explicit_arg"
            confidence = "exact"
        else:
            # Preserve requested path as missing so callers get a clear onboarding/error state
            candidate = _uri_or_path_to_path(raw_arg_repo)
            target_repo = candidate
            source = "explicit_arg"
            confidence = "exact"

    # 2. Host context (`_meta` on tools/call or `initialize` workspace roots)
    if target_repo is None:
        meta_paths = _extract_host_context_paths(call_meta or {})
        if not meta_paths and host_roots:
            meta_paths = list(host_roots)
        if meta_paths:
            target_repo = meta_paths[0]
            source = "host_context"
            confidence = "exact"

    # 3. Active workspace tracked by global plugin hooks (`${PLUGIN_DATA}/active-workspace.json`)
    if target_repo is None and active_hook_repo:
        norm = normalize_repo_path(active_hook_repo)
        if norm is not None:
            target_repo = norm
            source = "active_hook"
            confidence = "hook"

    # 4. Optional CLI `--repo` fallback
    if target_repo is None and fallback_repo is not None:
        norm = normalize_repo_path(fallback_repo)
        if norm is not None:
            target_repo = norm
            source = "cli_fallback"
            confidence = "exact"

    # 5. First ready (or existing) repo from `~/.config/sdd-sync/repos.json`
    if target_repo is None and catalog_info["repos"]:
        preferred = next((r for r in catalog_info["repos"] if r["sdd_ready"]), catalog_info["repos"][0])
        target_repo = Path(preferred["path"])
        source = "registry_default"
        confidence = "fallback"

    sdd_status = _probe_repo_sdd_status(target_repo)
    matches_active_hook = bool(
        target_repo is not None and active_key and repo_dedupe_key(target_repo) == active_key
    )
    binding = {
        "repo": str(target_repo) if target_repo is not None else "",
        "source": source,
        "confidence": confidence,
        "active_hook_repo": active_hook_repo,
        "active_hook_updated_at": active_hook_updated_at,
        "matches_active_hook": matches_active_hook,
        "sdd_status": sdd_status,
    }
    return target_repo, binding, catalog_info["repos"]


def build_onboarding_payload(
    repo: Path | None,
    sdd_status: str,
    binding: dict[str, Any],
    catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return a structured non-error StatusPayload for non-SDD, outdated, or missing repos."""
    view_state = "outdated_sdd" if sdd_status == "outdated_sdd" else "not_sdd"
    if sdd_status == "outdated_sdd":
        title = "SDD scripts need an upgrade"
        description = (
            "This repository has an older Gantry-SDD installation that predates "
            "`sdd_stage.py status`. Run `sdd-sync` to upgrade its framework scripts."
        )
        sync_cmd = "sdd-sync"
    elif sdd_status == "missing":
        title = "Repository path not found"
        description = (
            "The requested workspace directory does not exist on disk. "
            "Switch to an existing SDD repository below or enter a valid path."
        )
        sync_cmd = "sdd-sync ."
    elif sdd_status == "none":
        title = "No repository selected"
        description = (
            "Start a chat in any workspace or register a repository with `sdd-sync` "
            "to track it from the global Gantry-SDD side pane."
        )
        sync_cmd = "sdd-sync ."
    else:
        title = "Not a Gantry-SDD repository yet"
        description = (
            "This workspace does not have `.agents/scripts/sdd_stage.py`. "
            "Initialize Gantry-SDD with `sdd-sync` or switch to another SDD repository."
        )
        sync_cmd = "sdd-sync ."

    ready_repos = [
        {
            "path": item["path"],
            "name": item["name"],
            "branch": item["branch"],
            "is_active_hook": item["is_active_hook"],
        }
        for item in catalog
        if item.get("sdd_ready")
    ]

    return {
        "schema_version": 1,
        "generated_at": utc_now(),
        "repo": {
            "name": (repo.name or str(repo)) if repo is not None else "No repository",
            "root": str(repo) if repo is not None else "",
            "branch": _read_git_branch_fast(repo) if (repo is not None and repo.is_dir()) else "",
            "head": "",
            "is_protected_branch": False,
            "has_remote": False,
            "upstream": "",
        },
        "view_state": view_state,
        "stages": [],
        "allowed_actions": [],
        "active_iteration": None,
        "history": {
            "iterations": [],
            "direct_records": [],
        },
        "workspace_binding": binding,
        "onboarding": {
            "reason": sdd_status,
            "title": title,
            "description": description,
            "sync_command": sync_cmd,
            "available_sdd_repos": ready_repos,
        },
    }


def _run_cli(repo: Path, cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _panel_html_path() -> Path:
    override = os.environ.get("GANTRY_SDD_PANEL_HTML", "").strip()
    if override:
        return Path(override)
    return PLUGIN_ROOT / "ui/panel.html"


def _parse_json_stdout(res: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    raw = (res.stdout or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    msg = (res.stderr or res.stdout or f"Command exited with code {res.returncode}").strip()
    return {"ok": res.returncode == 0, "output": raw, "error": "" if res.returncode == 0 else msg}


def _tool_result(
    payload: dict[str, Any],
    *,
    is_error: bool = False,
    summary: str | None = None,
) -> dict[str, Any]:
    text = summary if summary is not None else json.dumps(payload, ensure_ascii=False)
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": payload,
        "isError": is_error,
    }


def handle_initialize(params: dict[str, Any]) -> dict[str, Any]:
    client_version = params.get("protocolVersion") or "2025-03-26"
    return {
        "protocolVersion": client_version,
        "capabilities": {
            "tools": {"listChanged": False},
            "resources": {"listChanged": False},
        },
        "serverInfo": SERVER_INFO,
    }


def handle_tools_list() -> dict[str, Any]:
    repo_prop = {
        "type": "string",
        "description": "Optional target repository path or file:// URI. Defaults to active workspace.",
    }
    return {
        "tools": [
            {
                "name": "open_sdd_panel",
                "title": "Gantry SDD",
                "description": (
                    "Open the global multi-repo Gantry-SDD side pane showing live iteration status, "
                    "waves, task progress, verification freshness, and zero-token delivery controls."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {
                            "type": "string",
                            "description": "Optional Iteration ID or exact folder name (e.g. 001).",
                        },
                        "repo": repo_prop,
                    },
                    "additionalProperties": False,
                },
                "_meta": PANE_ENTRYPOINT_META,
            },
            {
                "name": "sdd_list_repos",
                "title": "List Known Repositories",
                "description": (
                    "List registered SDD repositories and recently active AGY workspaces "
                    "with SDD readiness metadata."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_status",
                "title": "Read SDD Status",
                "description": "Read deterministic SDD status JSON for the target repository.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_plan_init",
                "title": "Initialize SDD Iteration",
                "description": "Allocate the next Iteration directory and create its feature branch.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "slug": {"type": "string"},
                        "branch": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "required": ["slug"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_plan_approve",
                "title": "Approve SDD Plan Waves",
                "description": "Deterministically approve unlocked wave(s) after checking blocking Open Decisions.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "waves": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "all": {"type": "boolean"},
                        "by": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "required": ["iteration"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_deliver_exec",
                "title": "Deliver & Push Verified Iteration",
                "description": "Stage explicit files, run delivery gates, commit, and optionally push the feature branch.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "commit_only": {"type": "boolean"},
                        "push": {"type": "boolean"},
                        "type": {"type": "string", "enum": ["feat", "fix", "docs"]},
                        "summary": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "required": ["iteration", "files"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_baseline_create",
                "title": "Create Verified Baseline Checkpoint",
                "description": "Stage explicit files and create the next verified bN Baseline commit on the feature branch.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "summary": {"type": "string"},
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "plans": {"type": "string"},
                        "type": {"type": "string", "enum": ["feat", "fix", "docs", "refactor", "chore"]},
                        "repo": repo_prop,
                    },
                    "required": ["iteration", "summary"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_baseline_rollback",
                "title": "Rollback to Baseline",
                "description": "Safely roll back the Iteration feature branch to a prior Baseline or base.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "to": {"type": "string"},
                        "mode": {"type": "string", "enum": ["auto", "reset", "revert"]},
                        "discard_working": {"type": "boolean"},
                        "reason": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "required": ["iteration", "to"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_plan_open",
                "title": "Open Plan View in Default Browser",
                "description": "Render if missing and open plan-view.html in the system default browser.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "rerender": {"type": "boolean"},
                        "no_browser": {"type": "boolean"},
                        "repo": repo_prop,
                    },
                    "required": ["iteration"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
            {
                "name": "sdd_plan_render",
                "title": "Re-render Plan View HTML",
                "description": "Run repository checks and re-render plan-view.html.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
                        "repo": repo_prop,
                    },
                    "required": ["iteration"],
                    "additionalProperties": False,
                },
                "_meta": APP_ONLY_META,
            },
        ]
    }


def handle_resources_list() -> dict[str, Any]:
    return {
        "resources": [
            {
                "uri": APP_URI,
                "name": "Gantry SDD Side Pane",
                "description": "Offline single-file multi-repo AGY side pane for Gantry-SDD.",
                "mimeType": APP_MIME,
                "_meta": {"ui": {"prefersBorder": False}},
            }
        ]
    }


def handle_resources_read(params: dict[str, Any]) -> dict[str, Any]:
    uri = str(params.get("uri") or "")
    if uri != APP_URI:
        raise KeyError(f"Unknown resource URI: {uri}")
    html_file = _panel_html_path()
    if not html_file.is_file():
        raise FileNotFoundError(f"Panel UI bundle missing: {html_file}")
    html_text = html_file.read_text(encoding="utf-8")
    return {
        "contents": [
            {
                "uri": APP_URI,
                "mimeType": APP_MIME,
                "text": html_text,
                "_meta": {"ui": {"prefersBorder": False}},
            }
        ]
    }


def _call_status(
    repo: Path | None,
    iteration: str | None,
    binding: dict[str, Any],
    catalog: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    sdd_status = binding.get("sdd_status", "none")
    if repo is None or sdd_status != "ready":
        return build_onboarding_payload(repo, sdd_status, binding, catalog), False

    cmd = [sys.executable, str(_stage_script(repo)), "status", "--json"]
    if iteration:
        cmd.extend(["--iteration", str(iteration)])
    res = _run_cli(repo, cmd)
    data = _parse_json_stdout(res)
    if res.returncode != 0:
        err_text = str(data.get("error") or res.stderr or res.stdout or "")
        if "invalid choice: 'status'" in err_text or "unrecognized arguments" in err_text:
            updated_binding = dict(binding, sdd_status="outdated_sdd")
            return build_onboarding_payload(repo, "outdated_sdd", updated_binding, catalog), False
        data["workspace_binding"] = binding
        return data, True

    data["workspace_binding"] = binding
    return data, False


def _require_ready_repo(repo: Path | None, binding: dict[str, Any]) -> dict[str, Any] | None:
    sdd_status = binding.get("sdd_status", "none")
    if repo is None or not repo.is_dir():
        return _tool_result(
            {"ok": False, "error": "No valid target repository resolved. Select an SDD repository first.", "workspace_binding": binding},
            is_error=True,
        )
    if sdd_status == "not_sdd":
        return _tool_result(
            {"ok": False, "error": f"Repository '{repo.name}' is not initialized with Gantry-SDD. Run `sdd-sync .` first.", "workspace_binding": binding},
            is_error=True,
        )
    if sdd_status == "outdated_sdd":
        return _tool_result(
            {"ok": False, "error": f"Repository '{repo.name}' has an outdated Gantry-SDD install. Run `sdd-sync` to upgrade.", "workspace_binding": binding},
            is_error=True,
        )
    return None


def handle_tools_call(
    params: dict[str, Any],
    *,
    data_dir: Path,
    fallback_repo: Path | None = None,
    host_roots: list[Path] | None = None,
) -> dict[str, Any]:
    name = str(params.get("name") or "")
    args = params.get("arguments") or {}
    call_meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    if not isinstance(args, dict):
        return _tool_result({"ok": False, "error": "Tool arguments must be an object"}, is_error=True)

    if name == "sdd_list_repos":
        catalog_info = load_repo_catalog(
            data_dir,
            fallback_repo=fallback_repo,
            host_roots=host_roots,
        )
        return _tool_result(catalog_info, is_error=False)

    repo, binding, catalog = resolve_target_repo(
        args,
        data_dir=data_dir,
        fallback_repo=fallback_repo,
        call_meta=call_meta,
        host_roots=host_roots,
    )

    if name == "open_sdd_panel":
        data, failed = _call_status(repo, args.get("iteration"), binding, catalog)
        if failed:
            return _tool_result(data, is_error=True)
        active = data.get("active_iteration") or {}
        repo_name = data.get("repo", {}).get("name") or (repo.name if repo else "none")
        summary = (
            f"Gantry SDD side pane opened ({repo_name} | "
            f"state={data.get('view_state', 'idle')} | "
            f"iteration={active.get('id', 'none')} | "
            f"binding={binding.get('source', 'none')})."
        )
        return _tool_result(data, is_error=False, summary=summary)

    if name == "sdd_status":
        data, failed = _call_status(repo, args.get("iteration"), binding, catalog)
        return _tool_result(data, is_error=failed)

    not_ready = _require_ready_repo(repo, binding)
    if not_ready is not None:
        return not_ready
    assert repo is not None

    stage = _stage_script(repo)
    baseline = _baseline_script(repo)

    if name == "sdd_plan_init":
        slug = str(args.get("slug") or "").strip()
        if not slug:
            return _tool_result({"ok": False, "error": "slug is required"}, is_error=True)
        cmd = [sys.executable, str(stage), "plan-init", slug, "--json"]
        if args.get("branch"):
            cmd.extend(["--branch", str(args["branch"]).strip()])
        res = _run_cli(repo, cmd)
        data = _parse_json_stdout(res)
        data["workspace_binding"] = binding
        return _tool_result(data, is_error=res.returncode != 0)

    if name == "sdd_plan_approve":
        it = str(args.get("iteration") or "").strip()
        if not it:
            return _tool_result({"ok": False, "error": "iteration is required"}, is_error=True)
        cmd = [sys.executable, str(stage), "plan-approve", it, "--json"]
        waves = args.get("waves")
        if isinstance(waves, list) and waves and not args.get("all"):
            cmd.extend(["--waves", ",".join(str(w).strip() for w in waves if str(w).strip())])
        else:
            cmd.append("--all")
        if args.get("by"):
            cmd.extend(["--by", str(args["by"]).strip()])
        res = _run_cli(repo, cmd)
        data = _parse_json_stdout(res)
        data["workspace_binding"] = binding
        return _tool_result(data, is_error=res.returncode != 0)

    if name == "sdd_deliver_exec":
        it = str(args.get("iteration") or "").strip()
        files = args.get("files") or []
        if not it or not isinstance(files, list) or not files:
            return _tool_result({"ok": False, "error": "iteration and non-empty files are required"}, is_error=True)
        cmd = [sys.executable, str(stage), "deliver-exec", it, "--files", *[str(f) for f in files], "--json"]
        if args.get("type"):
            cmd.extend(["--type", str(args["type"])])
        if args.get("summary"):
            cmd.extend(["--summary", str(args["summary"])])
        if args.get("push") and not args.get("commit_only"):
            cmd.append("--push")
        else:
            cmd.append("--commit-only")
        res = _run_cli(repo, cmd)
        data = _parse_json_stdout(res)
        data["workspace_binding"] = binding
        return _tool_result(data, is_error=res.returncode != 0)

    if name == "sdd_baseline_create":
        it = str(args.get("iteration") or "").strip()
        summary_text = str(args.get("summary") or "").strip()
        if not it or not summary_text:
            return _tool_result({"ok": False, "error": "iteration and summary are required"}, is_error=True)
        files = args.get("files") or []
        if isinstance(files, list) and files:
            pre_res = _run_cli(repo, ["git", "diff", "--cached", "--name-only"])
            pre_staged = {ln.strip() for ln in pre_res.stdout.splitlines() if ln.strip()}
            selected = []
            for f in files:
                cleaned = str(f).replace("\\", "/").strip()
                while cleaned.startswith("./"):
                    cleaned = cleaned[2:]
                if cleaned:
                    selected.append(cleaned)
            unexpected = sorted(pre_staged - set(selected))
            if unexpected:
                return _tool_result(
                    {"ok": False, "error": "Unexpected pre-staged files: " + ", ".join(unexpected)},
                    is_error=True,
                )
            for rel in selected:
                abs_p = repo / rel
                gcmd = ["git", "add", "--", rel] if (abs_p.exists() or abs_p.is_symlink()) else ["git", "add", "-u", "--", rel]
                ares = _run_cli(repo, gcmd)
                if ares.returncode != 0:
                    return _tool_result({"ok": False, "error": (ares.stderr or ares.stdout).strip()}, is_error=True)
        cmd = [sys.executable, str(baseline), "create", it, "--summary", summary_text]
        if args.get("type"):
            cmd.extend(["--type", str(args["type"])])
        if args.get("plans"):
            cmd.extend(["--plans", str(args["plans"])])
        res = _run_cli(repo, cmd)
        out = (res.stdout or res.stderr).strip()
        return _tool_result({"ok": res.returncode == 0, "output": out, "workspace_binding": binding}, is_error=res.returncode != 0)

    if name == "sdd_baseline_rollback":
        it = str(args.get("iteration") or "").strip()
        to_ref = str(args.get("to") or "").strip()
        if not it or not to_ref:
            return _tool_result({"ok": False, "error": "iteration and to are required"}, is_error=True)
        cmd = [sys.executable, str(baseline), "rollback", it, "--to", to_ref]
        if args.get("mode"):
            cmd.extend(["--mode", str(args["mode"])])
        if args.get("discard_working"):
            cmd.append("--discard-working")
        if args.get("reason"):
            cmd.extend(["--reason", str(args["reason"])])
        res = _run_cli(repo, cmd)
        out = (res.stdout or res.stderr).strip()
        return _tool_result({"ok": res.returncode == 0, "output": out, "workspace_binding": binding}, is_error=res.returncode != 0)

    if name == "sdd_plan_open":
        it = str(args.get("iteration") or "").strip()
        if not it:
            return _tool_result({"ok": False, "error": "iteration is required"}, is_error=True)
        cmd = [sys.executable, str(stage), "plan-open", it, "--json"]
        if args.get("rerender"):
            cmd.append("--rerender")
        if args.get("no_browser"):
            cmd.append("--no-browser")
        res = _run_cli(repo, cmd)
        data = _parse_json_stdout(res)
        data["workspace_binding"] = binding
        return _tool_result(data, is_error=res.returncode != 0)

    if name == "sdd_plan_render":
        it = str(args.get("iteration") or "").strip()
        if not it:
            return _tool_result({"ok": False, "error": "iteration is required"}, is_error=True)
        res = _run_cli(repo, [sys.executable, str(stage), "plan-render", it])
        out = (res.stdout or res.stderr).strip()
        return _tool_result({"ok": res.returncode == 0, "output": out, "workspace_binding": binding}, is_error=res.returncode != 0)

    raise KeyError(f"Unknown tool: {name}")


def _write_message(msg: dict[str, Any]) -> None:
    line = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def serve_stdio(data_dir: Path, fallback_repo: Path | None = None) -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    host_roots: list[Path] = []

    while True:
        raw_line = sys.stdin.readline()
        if not raw_line:
            break
        line = raw_line.strip()
        if not line:
            continue
        req_id: Any = None
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                continue
            req_id = req.get("id")
            method = str(req.get("method") or "")
            params = req.get("params") or {}

            # Notifications (no id) require no response
            if req_id is None:
                continue

            if method == "initialize":
                init_params = params if isinstance(params, dict) else {}
                host_roots = _extract_host_context_paths(init_params)
                result = handle_initialize(init_params)
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = handle_tools_list()
            elif method == "tools/call":
                result = handle_tools_call(
                    params if isinstance(params, dict) else {},
                    data_dir=data_dir,
                    fallback_repo=fallback_repo,
                    host_roots=host_roots,
                )
            elif method == "resources/list":
                result = handle_resources_list()
            elif method == "resources/read":
                result = handle_resources_read(params if isinstance(params, dict) else {})
            elif method == "prompts/list":
                result = {"prompts": []}
            else:
                _write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
                continue

            _write_message({"jsonrpc": "2.0", "id": req_id, "result": result})
        except KeyError as err:
            if req_id is not None:
                _write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": str(err)},
                })
        except Exception as err:  # noqa: BLE001
            if req_id is not None:
                _write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": str(err)},
                })
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Persistent plugin data directory (defaults to $PLUGIN_DATA or ~/.config/gantry-sdd).",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Optional fallback repository root path (for CLI testing or single-repo pinning).",
    )
    args = parser.parse_args()
    data_dir = resolve_data_dir(args.data_dir)
    fallback_repo = normalize_repo_path(args.repo) if args.repo else None
    return serve_stdio(data_dir=data_dir, fallback_repo=fallback_repo)


if __name__ == "__main__":
    raise SystemExit(main())
