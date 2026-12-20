#!/usr/bin/env python3
"""Shared repository checks; adapt their output to Codex and Antigravity Stop protocols."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _read_stdin_json() -> dict:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def main() -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--codex-stop", action="store_true")
    mode.add_argument("--agy-stop", action="store_true")
    args = parser.parse_args()
    event = _read_stdin_json() if (args.codex_stop or args.agy_stop) else {}
    messages: list[str] = []
    failed = False
    for name in ("check_iteration_names.py", "check_root_business_files.py"):
        result = subprocess.run(
            [sys.executable, str(ROOT / ".codex/hooks" / name)],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        failed |= result.returncode != 0
        output = (result.stdout + result.stderr).strip()
        if output:
            messages.append(output)
    reason = "\n".join(messages)
    if args.codex_stop:
        # A Stop continuation is feedback, never authority to invoke an SDD stage.
        # Do not repeatedly continue the turn when a pre-existing issue persists.
        payload = {}
        if failed and not event.get("stop_hook_active", False):
            payload = {"decision": "block", "reason": reason}
        elif reason:
            payload = {"systemMessage": reason}
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    if args.agy_stop:
        # Strict AGY StopHookResult protojson: only "decision" and "reason" are valid keys.
        # Continue at most once on blocking naming errors during normal turn completion;
        # never force another turn on warning-only output, repeated continuation, or cancel/error.
        payload = {}
        termination = str(event.get("terminationReason") or "")
        normal_stop = termination in ("", "NO_TOOL_CALL")
        if failed and normal_stop and not event.get("continuationActive", False):
            payload = {"decision": "continue", "reason": reason}
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    if reason:
        print(reason)
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
