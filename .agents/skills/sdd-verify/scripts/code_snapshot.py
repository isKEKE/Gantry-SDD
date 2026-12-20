#!/usr/bin/env python3
"""Fingerprint the current code and one Iteration's Plan without writing files."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
FIELDS = ("Snapshot HEAD", "Snapshot code SHA256", "Snapshot Plan SHA256")
MEMORY = {".memory/context.md", ".memory/project-map.md"}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.PIPE)


def iteration_path(identity: str) -> Path:
    matches = [
        path for path in (ROOT / ".sdd").glob("*")
        if path.is_dir() and re.fullmatch(r"\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*", path.name)
        and (path.name == identity or path.name[:3] == identity)
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one Iteration for {identity!r}; found {len(matches)}")
    return matches[0]


def digest(paths: list[str]) -> str:
    result = hashlib.sha256()
    for name in sorted(set(paths)):
        path = ROOT / name
        if path.is_symlink():
            mode, content = b"symlink", os.fsencode(os.readlink(path))
        elif path.is_file():
            mode = b"executable" if path.stat().st_mode & 0o111 else b"file"
            content = path.read_bytes()
        elif not path.exists():
            mode, content = b"missing", b""
        else:
            raise ValueError(f"Cannot fingerprint directory/submodule {name}; verify its contents explicitly")
        for part in (os.fsencode(name), mode, content):
            result.update(len(part).to_bytes(8, "big"))
            result.update(part)
    return result.hexdigest()


def snapshot(iteration: Path) -> dict[str, str]:
    try:
        head = git("rev-parse", "--verify", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        git("rev-parse", "--show-toplevel")
        head = "UNBORN"
    names = [os.fsdecode(name) for name in git(
        "ls-files", "--cached", "--others", "--exclude-standard", "-z",
    ).split(b"\0") if name]
    code = [name for name in names if not name.startswith(".sdd/") and name not in MEMORY]
    index = iteration / "plan-index.md"
    plans = sorted((iteration / "plans").rglob("*.md"))
    if not index.is_file() or not plans:
        raise ValueError("Plan Index and at least one concrete Plan are required")
    baseline = [path.relative_to(ROOT).as_posix() for path in [index, *plans]]
    return dict(zip(FIELDS, (head, digest(code), digest(baseline))))


def check_snapshot(iteration: Path, current: dict[str, str]) -> None:
    report = (iteration / "verify.md").read_text(encoding="utf-8")
    for field, value in current.items():
        recorded = re.findall(rf"^- {re.escape(field)}: `([^`\r\n]+)`\s*$", report, re.M)
        if recorded != [value]:
            raise ValueError(f"Missing, ambiguous or stale {field}; rerun sdd-verify")


def check_staged() -> None:
    staged = set(git("diff", "--cached", "--no-renames", "--name-only", "-z").split(b"\0")) - {b""}
    unstaged = set(git("diff", "--name-only", "-z").split(b"\0")) - {b""}
    # A staged deletion can leave a recreated, untracked working file behind.
    unstaged.update(git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0"))
    mismatch = staged & unstaged
    if mismatch:
        names = ", ".join(os.fsdecode(name) for name in sorted(mismatch))
        raise ValueError(f"Staged files differ from the verified working files: {names}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iteration", help="Exact name or unique three-digit ID")
    parser.add_argument("--check", action="store_true", help="Compare with verify.md")
    parser.add_argument("--check-staged", action="store_true", help="Reject partial/stale staging")
    args = parser.parse_args()
    try:
        iteration = iteration_path(args.iteration)
        current = snapshot(iteration)
        if args.check:
            check_snapshot(iteration, current)
        if args.check_staged:
            check_staged()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"SDD snapshot check failed: {error}", file=sys.stderr)
        return 2
    if args.check:
        print("SDD snapshot matches the current code and Plan.")
    else:
        for field, value in current.items():
            print(f"- {field}: `{value}`")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
