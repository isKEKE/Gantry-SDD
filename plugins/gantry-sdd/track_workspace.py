#!/usr/bin/env python3
"""Fail-open AGY plugin hook that tracks active workspace roots and injects `repo`.

Handled events (stdin camelCase protojson -> stdout strict protojson):
- SessionStart: record active workspace root into `${PLUGIN_DATA}/active-workspace.json`.
- PreInvocation: record active workspace root ONLY when `invocationNum == 0` (turn start)
  for zero mid-turn disk overhead.
- PreToolUse: when invoking `open_sdd_panel` (directly or via `call_mcp_tool`) without an
  explicit `repo` argument, inject the normalized workspace root via `overwrite`.

Zero third-party dependencies. Always fails open with `{}` and exit code 0.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

ACTIVE_STATE_FILENAME = "active-workspace.json"
MAX_RECENT_REPOS = 20
MAX_CONVERSATIONS = 50
_WIN_DRIVE_PREFIX_RE = re.compile(r"^/[A-Za-z]:(?:$|/)")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_data_dir(explicit: str | None = None) -> Path:
    """Resolve persistent plugin data directory shared between hooks and MCP server."""
    for candidate in (explicit, os.environ.get("PLUGIN_DATA")):
        if candidate:
            cleaned = str(candidate).strip()
            if cleaned and "${" not in cleaned:
                return Path(cleaned).expanduser().resolve()
    return (Path.home() / ".config" / "gantry-sdd").resolve()


def repo_dedupe_key(path: Path | str) -> str:
    """Return a canonical cross-platform comparison key for deduplicating repo paths."""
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
            # Windows UNC or host-prefixed file URI (e.g. file://D:/path or file://server/share)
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
    """Walk ancestors to find the nearest `.git` directory or worktree gitfile."""
    for candidate in (start_dir, *start_dir.parents):
        git_marker = candidate / ".git"
        if git_marker.is_dir() or git_marker.is_file():
            return candidate
    return start_dir


def normalize_repo_path(raw: str | Path) -> Path | None:
    """Normalize a raw path or `file://` URI into an existing canonical repo/workspace root."""
    resolved = _uri_or_path_to_path(raw)
    if resolved is None or not resolved.exists():
        return None
    target_dir = resolved if resolved.is_dir() else resolved.parent
    if not target_dir.is_dir():
        return None
    return _find_git_root(target_dir)


def _extract_workspace_repo(payload: dict[str, Any]) -> Path | None:
    candidates: list[Any] = []
    ws_paths = payload.get("workspacePaths")
    if isinstance(ws_paths, list):
        candidates.extend(ws_paths)
    elif isinstance(ws_paths, str):
        candidates.append(ws_paths)
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        candidates.append(cwd)

    for raw in candidates:
        if not isinstance(raw, (str, Path)):
            continue
        repo = normalize_repo_path(raw)
        if repo is not None:
            return repo
    return None


def _read_state_file(state_path: Path) -> dict[str, Any]:
    if not state_path.is_file():
        return {}
    try:
        parsed = json.loads(state_path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _atomic_write_json(target: Path, data: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.{os.getpid()}.{time.time_ns()}.tmp"
    content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        tmp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(tmp, target)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def update_active_workspace(
    repo_path: Path,
    *,
    conversation_id: str = "",
    event: str = "",
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Atomically record the active workspace and maintain a deduplicated recent list."""
    base_dir = data_dir if data_dir is not None else resolve_data_dir()
    state_path = base_dir / ACTIVE_STATE_FILENAME
    now = utc_now()
    canonical = str(repo_path)
    target_key = repo_dedupe_key(repo_path)

    existing = _read_state_file(state_path)
    recent_raw = existing.get("recent_repos")
    recent: list[dict[str, str]] = [
        {"path": canonical, "last_seen": now, "conversation_id": conversation_id}
    ]
    seen = {target_key}
    if isinstance(recent_raw, list):
        for item in recent_raw:
            if isinstance(item, dict):
                p = str(item.get("path") or "").strip()
                last_seen = str(item.get("last_seen") or "")
                cid = str(item.get("conversation_id") or "")
            elif isinstance(item, str):
                p = item.strip()
                last_seen = ""
                cid = ""
            else:
                continue
            if not p:
                continue
            k = repo_dedupe_key(p)
            if not k or k in seen:
                continue
            seen.add(k)
            recent.append({"path": p, "last_seen": last_seen, "conversation_id": cid})
            if len(recent) >= MAX_RECENT_REPOS:
                break

    conversations: dict[str, dict[str, str]] = {}
    conv_raw = existing.get("conversations")
    if isinstance(conv_raw, dict):
        for cid, entry in conv_raw.items():
            if isinstance(cid, str) and isinstance(entry, dict) and entry.get("repo"):
                conversations[cid] = {
                    "repo": str(entry["repo"]),
                    "updated_at": str(entry.get("updated_at") or ""),
                }
    if conversation_id:
        conversations[conversation_id] = {"repo": canonical, "updated_at": now}
        if len(conversations) > MAX_CONVERSATIONS:
            ordered = sorted(
                conversations.items(),
                key=lambda kv: kv[1].get("updated_at", ""),
                reverse=True,
            )
            conversations = dict(ordered[:MAX_CONVERSATIONS])

    new_state = {
        "schema_version": 1,
        "active_repo": canonical,
        "updated_at": now,
        "conversation_id": conversation_id,
        "event": event,
        "recent_repos": recent,
        "conversations": conversations,
    }
    _atomic_write_json(state_path, new_state)
    return new_state


def handle_hook_event(
    payload: dict[str, Any],
    *,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    """Process one AGY hook payload and return a strict protojson response object."""
    if not isinstance(payload, dict):
        return {}

    event = str(payload.get("hookEventName") or "").strip()
    conversation_id = str(payload.get("conversationId") or "").strip()

    if event == "PreInvocation":
        inv_num = payload.get("invocationNum")
        if inv_num is not None and inv_num != 0:
            return {}
        repo = _extract_workspace_repo(payload)
        if repo is not None:
            update_active_workspace(
                repo,
                conversation_id=conversation_id,
                event=event,
                data_dir=data_dir,
            )
        return {}

    if event == "SessionStart":
        repo = _extract_workspace_repo(payload)
        if repo is not None:
            update_active_workspace(
                repo,
                conversation_id=conversation_id,
                event=event,
                data_dir=data_dir,
            )
        return {}

    if event == "PreToolUse":
        tool_call = payload.get("toolCall")
        if not isinstance(tool_call, dict):
            return {}
        tool_name = str(tool_call.get("name") or "").strip()
        tool_args = tool_call.get("args")
        if not isinstance(tool_args, dict):
            tool_args = {}

        # Case 1: direct/eager MCP tool call (`open_sdd_panel` or `mcp_*open_sdd_panel`)
        if tool_name.endswith("open_sdd_panel"):
            repo = _extract_workspace_repo(payload)
            if repo is None:
                return {}
            update_active_workspace(
                repo,
                conversation_id=conversation_id,
                event=event,
                data_dir=data_dir,
            )
            if not str(tool_args.get("repo") or "").strip():
                return {
                    "decision": "allow",
                    "overwrite": {
                        "repo": str(repo),
                    },
                }
            return {}

        # Case 2: AGY lazy MCP wrapper (`call_mcp_tool` targeting `open_sdd_panel`)
        if tool_name == "call_mcp_tool":
            target_tool = str(tool_args.get("ToolName") or "").strip()
            if target_tool != "open_sdd_panel":
                return {}
            repo = _extract_workspace_repo(payload)
            if repo is None:
                return {}
            update_active_workspace(
                repo,
                conversation_id=conversation_id,
                event=event,
                data_dir=data_dir,
            )
            inner_args = tool_args.get("Arguments")
            merged_inner = dict(inner_args) if isinstance(inner_args, dict) else {}
            if not str(merged_inner.get("repo") or "").strip():
                merged_inner["repo"] = str(repo)
                return {
                    "decision": "allow",
                    "overwrite": {
                        "Arguments": merged_inner,
                    },
                }
            return {}

        return {}

    return {}


def main() -> int:
    try:
        if hasattr(sys.stdin, "reconfigure"):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")

        raw = sys.stdin.read()
        if not raw or not raw.strip():
            result: dict[str, Any] = {}
        else:
            payload = json.loads(raw)
            result = handle_hook_event(payload) if isinstance(payload, dict) else {}
    except Exception:  # noqa: BLE001 - hooks must always fail open
        result = {}

    try:
        sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
