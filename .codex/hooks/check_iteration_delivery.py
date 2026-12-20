#!/usr/bin/env python3
"""Explicit Delivery gate for one named Iteration, never a global Stop hook."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / ".agents/skills/sdd-verify/scripts/code_snapshot.py"
BASELINE = ROOT / ".agents/skills/sdd-baseline/scripts/baseline.py"
sys.path.insert(0, str(SNAPSHOT.parent))
from code_snapshot import iteration_path
if BASELINE.is_file():
    sys.path.insert(0, str(BASELINE.parent))
    from baseline import check_branch_guard, parse_index_branch_meta
else:
    check_branch_guard = None
    parse_index_branch_meta = None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iteration", help="Exact name or unique three-digit ID")
    parser.add_argument("--check-staged", action="store_true")
    args = parser.parse_args()
    try:
        iteration = iteration_path(args.iteration)
        if check_branch_guard is not None and parse_index_branch_meta is not None:
            meta = parse_index_branch_meta(iteration)
            if meta.get("Branch"):
                check_branch_guard(iteration)
        report = (iteration / "verify.md").read_text(encoding="utf-8")
        for field, expected in (("Overall result", "Passed"), ("Verification execution", "Complete")):
            values = re.findall(rf"^- {field}: (.+?)\s*$", report, re.M)
            if len(values) not in (1, 2) or any(value != expected for value in values):
                raise ValueError(f"Verify report must consistently record {field}: {expected}")
        delivery = iteration / "delivery.md"
        if not delivery.is_file() or not delivery.read_text(encoding="utf-8").strip():
            raise ValueError("The target Iteration needs its own Delivery report")
    except (OSError, ValueError) as error:
        print(f"SDD Delivery gate failed: {error}", file=sys.stderr)
        return 2
    command = [sys.executable, str(SNAPSHOT), iteration.name, "--check"]
    if args.check_staged:
        command.append("--check-staged")
    return subprocess.run(command, cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
