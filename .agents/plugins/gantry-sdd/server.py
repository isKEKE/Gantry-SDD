#!/usr/bin/env python3
"""Pure Python 3 stdlib MCP App stdio server for the Gantry-SDD AGY side pane.

Exposes 1 aux_pane entrypoint tool (`open_sdd_panel`) and 8 app-only tools
(`visibility: ["app"]`) backed directly by the repository's deterministic
`.agents/scripts/sdd_stage.py` and `baseline.py` CLIs. Zero third-party deps.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent
APP_URI = "ui://gantry-sdd/panel.html"
APP_MIME = "text/html;profile=mcp-app"
SERVER_INFO = {"name": "gantry-sdd", "version": "1.0.0"}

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


def _run_cli(repo: Path, cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _stage_script(repo: Path) -> Path:
    return repo / ".agents/scripts/sdd_stage.py"


def _baseline_script(repo: Path) -> Path:
    return repo / ".agents/skills/sdd-baseline/scripts/baseline.py"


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


def _tool_result(payload: dict[str, Any], *, is_error: bool = False, summary: str | None = None) -> dict[str, Any]:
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
    return {
        "tools": [
            {
                "name": "open_sdd_panel",
                "title": "Gantry SDD",
                "description": (
                    "Open the repo-scoped Gantry-SDD side pane showing live iteration status, "
                    "waves, task progress, verification freshness, and zero-token delivery controls."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {
                            "type": "string",
                            "description": "Optional Iteration ID or exact folder name (e.g. 001).",
                        }
                    },
                    "additionalProperties": False,
                },
                "_meta": PANE_ENTRYPOINT_META,
            },
            {
                "name": "sdd_status",
                "title": "Read SDD Status",
                "description": "Read deterministic SDD status JSON for the current repository.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "iteration": {"type": "string"},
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
                "description": "Offline single-file AGY side pane for Gantry-SDD.",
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


def _call_status(repo: Path, iteration: str | None) -> tuple[dict[str, Any], bool]:
    cmd = [sys.executable, str(_stage_script(repo)), "status", "--json"]
    if iteration:
        cmd.extend(["--iteration", str(iteration)])
    res = _run_cli(repo, cmd)
    data = _parse_json_stdout(res)
    return data, res.returncode != 0


def handle_tools_call(repo: Path, params: dict[str, Any]) -> dict[str, Any]:
    name = str(params.get("name") or "")
    args = params.get("arguments") or {}
    if not isinstance(args, dict):
        return _tool_result({"ok": False, "error": "Tool arguments must be an object"}, is_error=True)

    stage = _stage_script(repo)
    baseline = _baseline_script(repo)

    if name == "open_sdd_panel":
        data, failed = _call_status(repo, args.get("iteration"))
        if failed:
            return _tool_result(data, is_error=True)
        active = data.get("active_iteration") or {}
        summary = (
            f"Gantry SDD side pane opened ({data.get('repo', {}).get('name', repo.name)} | "
            f"state={data.get('view_state', 'idle')} | "
            f"iteration={active.get('id', 'none')})."
        )
        return _tool_result(data, is_error=False, summary=summary)

    if name == "sdd_status":
        data, failed = _call_status(repo, args.get("iteration"))
        return _tool_result(data, is_error=failed)

    if name == "sdd_plan_init":
        slug = str(args.get("slug") or "").strip()
        if not slug:
            return _tool_result({"ok": False, "error": "slug is required"}, is_error=True)
        cmd = [sys.executable, str(stage), "plan-init", slug, "--json"]
        if args.get("branch"):
            cmd.extend(["--branch", str(args["branch"]).strip()])
        res = _run_cli(repo, cmd)
        data = _parse_json_stdout(res)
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
        return _tool_result({"ok": res.returncode == 0, "output": out}, is_error=res.returncode != 0)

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
        return _tool_result({"ok": res.returncode == 0, "output": out}, is_error=res.returncode != 0)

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
        return _tool_result(data, is_error=res.returncode != 0)

    if name == "sdd_plan_render":
        it = str(args.get("iteration") or "").strip()
        if not it:
            return _tool_result({"ok": False, "error": "iteration is required"}, is_error=True)
        res = _run_cli(repo, [sys.executable, str(stage), "plan-render", it])
        out = (res.stdout or res.stderr).strip()
        return _tool_result({"ok": res.returncode == 0, "output": out}, is_error=res.returncode != 0)

    raise KeyError(f"Unknown tool: {name}")


def _write_message(msg: dict[str, Any]) -> None:
    line = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def serve_stdio(repo: Path) -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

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
                result = handle_initialize(params if isinstance(params, dict) else {})
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = handle_tools_list()
            elif method == "tools/call":
                result = handle_tools_call(repo, params if isinstance(params, dict) else {})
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
        "--repo",
        default=str(PLUGIN_ROOT.parents[2]),
        help="Repository root path (defaults to three levels above plugin root)",
    )
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    return serve_stdio(repo)


if __name__ == "__main__":
    raise SystemExit(main())
