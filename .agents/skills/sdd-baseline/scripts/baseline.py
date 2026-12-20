#!/usr/bin/env python3
"""Manage SDD Iteration feature branches, verified Baseline commits, and safe rollbacks."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SNAPSHOT_SCRIPT = ROOT / ".agents/skills/sdd-verify/scripts/code_snapshot.py"
sys.path.insert(0, str(SNAPSHOT_SCRIPT.parent))
from code_snapshot import check_snapshot, check_staged, iteration_path, snapshot  # noqa: E402

PROTECTED_BRANCHES = {"main", "master", "develop", "release", "production"}
COMMIT_TYPES = ("feat", "fix", "docs", "refactor", "chore")
BASELINE_ID_RE = re.compile(r"^b(\d+)$")
BASELINE_SUBJECT_RE = re.compile(r"^sdd\((\d{3})\)\[b(\d+)\]:\s*(.+)$")


def git_run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        msg = (result.stderr or result.stdout).strip()
        raise ValueError(f"git {' '.join(args)} failed: {msg}")
    return result


def current_branch() -> str:
    # symbolic-ref works even on an unborn HEAD (fresh git init with 0 commits)
    res = git_run("symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return ""


def current_head() -> str:
    res = git_run("rev-parse", "--verify", "HEAD", check=False)
    if res.returncode == 0:
        return res.stdout.strip()
    return "UNBORN"


def short_sha(ref: str) -> str:
    if ref == "UNBORN":
        return "UNBORN"
    res = git_run("rev-parse", "--short", ref, check=False)
    return res.stdout.strip() if res.returncode == 0 else ref[:7]


def is_protected_branch(branch: str) -> bool:
    if not branch:
        return True
    return branch in PROTECTED_BRANCHES or branch.startswith("release/")


def default_branch_name(iteration: Path) -> str:
    return f"feat/sdd-{iteration.name}"


def parse_index_branch_meta(iteration: Path) -> dict[str, str]:
    index = iteration / "plan-index.md"
    if not index.is_file():
        return {}
    text = index.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    for key in ("Branch", "Base branch", "Base commit"):
        match = re.search(rf"^- {re.escape(key)}:\s*`?([^`\r\n]+?)`?\s*$", text, re.M)
        if match:
            value = match.group(1).strip()
            if value and not (value.startswith("<") and value.endswith(">")) and value.lower() != "tbd":
                meta[key] = value
    return meta


def check_branch_guard(iteration: Path, *, require_declared: bool = False) -> tuple[str, dict[str, str]]:
    branch = current_branch()
    meta = parse_index_branch_meta(iteration)
    if not branch:
        raise ValueError("Detached HEAD is not allowed for SDD branch/baseline operations; checkout the Iteration feature branch")
    if is_protected_branch(branch):
        expected = meta.get("Branch") or default_branch_name(iteration)
        raise ValueError(
            f"Protected branch {branch!r} cannot receive SDD baseline commits or rollbacks; "
            f"switch to feature branch {expected!r}"
        )
    declared = meta.get("Branch")
    if declared and branch != declared:
        raise ValueError(f"Current branch {branch!r} does not match plan-index.md Branch {declared!r}")
    if require_declared and not declared:
        raise ValueError(f"plan-index.md does not declare a feature Branch; bind {branch!r} in Metadata first")
    return branch, meta


def check_verify_passed(iteration: Path) -> dict[str, str]:
    verify_file = iteration / "verify.md"
    if not verify_file.is_file():
        raise ValueError("verify.md is missing; run sdd-verify before creating a Baseline")
    report = verify_file.read_text(encoding="utf-8")
    for field, expected in (("Overall result", "Passed"), ("Verification execution", "Complete")):
        values = re.findall(rf"^- {field}: (.+?)\s*$", report, re.M)
        if len(values) not in (1, 2) or any(value != expected for value in values):
            raise ValueError(f"Verify report must consistently record {field}: {expected}")
    current = snapshot(iteration)
    check_snapshot(iteration, current)
    return current


def parse_git_baselines(iteration: Path) -> list[dict[str, str]]:
    if current_head() == "UNBORN":
        return []
    # Read commit history on current HEAD (newest first, then reverse to chronological)
    sep = "\x1f"
    rec = "\x1e"
    fmt = f"%H{sep}%h{sep}%aI{sep}%s{sep}%b{rec}"
    res = git_run("log", "--format=" + fmt, "HEAD", check=False)
    if res.returncode != 0:
        return []
    entries: list[dict[str, str]] = []
    iter_num = iteration.name[:3]
    for raw in res.stdout.split(rec):
        raw = raw.strip()
        if not raw:
            continue
        parts = raw.split(sep)
        if len(parts) < 5:
            continue
        full_sha, short, date_iso, subject, body = parts[:5]
        trailers: dict[str, str] = {}
        for line in body.splitlines():
            m = re.match(r"^(SDD-[A-Za-z0-9-]+):\s*(.+?)\s*$", line)
            if m:
                trailers[m.group(1)] = m.group(2)
        if trailers.get("SDD-Iteration") == iteration.name and "SDD-Baseline" in trailers:
            entries.append({
                "id": trailers["SDD-Baseline"],
                "commit": full_sha,
                "short_commit": short,
                "date": date_iso,
                "subject": subject,
                "plans": trailers.get("SDD-Plans", ""),
                "code_sha256": trailers.get("SDD-Code-SHA256", ""),
                "plan_sha256": trailers.get("SDD-Plan-SHA256", ""),
                "kind": "baseline",
            })
            continue
        if trailers.get("SDD-Iteration") == iteration.name and "SDD-Rollback-To" in trailers:
            entries.append({
                "id": f"rollback->{trailers['SDD-Rollback-To']}",
                "commit": full_sha,
                "short_commit": short,
                "date": date_iso,
                "subject": subject,
                "plans": "",
                "code_sha256": "",
                "plan_sha256": "",
                "kind": "rollback",
                "target": trailers["SDD-Rollback-To"],
            })
            continue
        # Fallback match by canonical subject if trailers were stripped
        sm = BASELINE_SUBJECT_RE.match(subject)
        if sm and sm.group(1) == iter_num:
            entries.append({
                "id": f"b{sm.group(2)}",
                "commit": full_sha,
                "short_commit": short,
                "date": date_iso,
                "subject": subject,
                "plans": trailers.get("SDD-Plans", ""),
                "code_sha256": trailers.get("SDD-Code-SHA256", ""),
                "plan_sha256": trailers.get("SDD-Plan-SHA256", ""),
                "kind": "baseline",
            })
    entries.reverse()
    return entries


def next_baseline_id(iteration: Path) -> str:
    max_num = 0
    for entry in parse_git_baselines(iteration):
        if entry["kind"] != "baseline":
            continue
        m = BASELINE_ID_RE.match(entry["id"])
        if m:
            max_num = max(max_num, int(m.group(1)))
    ledger = iteration / "baselines.md"
    if ledger.is_file():
        for m in re.finditer(r"^\|\s*b(\d+)\s*\|", ledger.read_text(encoding="utf-8"), re.M):
            max_num = max(max_num, int(m.group(1)))
    return f"b{max_num + 1}"


def upstream_ref() -> str | None:
    res = git_run("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return None


def commits_pushed_after(target_sha: str) -> bool:
    upstream = upstream_ref()
    if not upstream:
        return False
    # Check if upstream contains any commit strictly after target_sha on current branch
    res = git_run("rev-list", f"{target_sha}..{upstream}", check=False)
    if res.returncode != 0:
        return False
    upstream_commits = set(res.stdout.splitlines())
    local_res = git_run("rev-list", f"{target_sha}..HEAD", check=False)
    if local_res.returncode != 0:
        return False
    local_commits = set(local_res.stdout.splitlines())
    return bool(upstream_commits & local_commits)


def update_baselines_ledger(
    iteration: Path,
    branch: str,
    meta: dict[str, str],
    new_entry: dict[str, str],
    existing: list[dict[str, str]],
) -> Path:
    ledger = iteration / "baselines.md"
    base_branch = meta.get("Base branch", "main")
    base_commit = meta.get("Base commit", "UNBORN")
    lines = [
        f"# Baseline Ledger — {iteration.name}",
        "",
        "Each verified Baseline commit on the Iteration feature branch is recorded here.",
        "Authoritative commit hashes are resolved live via `baseline.py list` from Git trailers.",
        "",
        "## Branch Metadata",
        "",
        f"- Iteration: `{iteration.name}`",
        f"- Branch: `{branch}`",
        f"- Base branch: `{base_branch}`",
        f"- Base commit: `{base_commit}`",
        "",
        "## Baselines",
        "",
        "| Baseline | Plans | Summary | Parent HEAD | Code SHA256 (short) | Plan SHA256 (short) | Recorded at |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in existing:
        if item["kind"] != "baseline":
            continue
        lines.append(
            f"| {item['id']} | {item.get('plans') or '-'} | {item['subject'].replace('|', '/')} "
            f"| `{item['short_commit']}` | `{item.get('code_sha256', '')[:12] or '-'}` "
            f"| `{item.get('plan_sha256', '')[:12] or '-'}` | {item['date']} |"
        )
    lines.append(
        f"| {new_entry['id']} | {new_entry['plans'] or '-'} | {new_entry['subject'].replace('|', '/')} "
        f"| `{new_entry['parent']}` | `{new_entry['code_sha256'][:12]}` "
        f"| `{new_entry['plan_sha256'][:12]}` | {new_entry['recorded_at']} |"
    )
    lines.append("")
    ledger.write_text("\n".join(lines), encoding="utf-8")
    return ledger


def save_working_backup(iteration: Path, *, include_untracked: bool = False) -> Path | None:
    status = git_run("status", "--porcelain", check=False).stdout.strip()
    if not status:
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = ROOT / ".git" / "sdd-backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_file = backup_dir / f"{iteration.name}-{stamp}.patch"
    diff_unstaged = git_run("diff", check=False).stdout
    diff_staged = git_run("diff", "--cached", check=False).stdout
    parts = [
        f"# SDD Rollback Safety Backup ({iteration.name} @ {stamp})\n",
        "# git status --porcelain:\n",
        "\n".join(f"# {line}" for line in status.splitlines()) + "\n",
    ]
    if diff_staged:
        parts.append("\n# --- STAGED DIFF ---\n" + diff_staged)
    if diff_unstaged:
        parts.append("\n# --- UNSTAGED DIFF ---\n" + diff_unstaged)
    backup_file.write_text("".join(parts), encoding="utf-8")
    if include_untracked:
        untracked = [
            line for line in git_run("ls-files", "--others", "--exclude-standard", check=False).stdout.splitlines()
            if line.strip()
        ]
        if untracked:
            ut_dir = backup_dir / f"{iteration.name}-{stamp}-untracked"
            for rel in untracked:
                src = ROOT / rel
                if src.is_file():
                    dst = ut_dir / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(src.read_bytes())
    return backup_file


def cmd_branch(args: argparse.Namespace) -> int:
    iteration = iteration_path(args.iteration)
    meta = parse_index_branch_meta(iteration)
    if args.check:
        branch, _ = check_branch_guard(iteration, require_declared=args.require_declared)
        print(f"SDD branch check passed: `{branch}` (HEAD `{short_sha(current_head())}`).")
        return 0

    target_branch = args.name or meta.get("Branch") or default_branch_name(iteration)
    if is_protected_branch(target_branch):
        raise ValueError(f"Refusing to use protected branch name {target_branch!r} for an SDD Iteration")

    cur = current_branch()
    head = current_head()
    base_branch = args.base or meta.get("Base branch") or (cur if cur else "main")
    base_commit = short_sha(head)

    if args.create:
        if cur == target_branch:
            action = "Already on target feature branch"
        else:
            exists = git_run("show-ref", "--verify", "--quiet", f"refs/heads/{target_branch}", check=False).returncode == 0
            if exists:
                if args.switch_existing:
                    git_run("checkout", target_branch)
                    action = "Switched to existing feature branch"
                else:
                    raise ValueError(
                        f"Branch {target_branch!r} already exists; pass --switch-existing or choose another --name"
                    )
            else:
                if args.base and head != "UNBORN":
                    git_run("checkout", "-b", target_branch, args.base)
                    base_commit = short_sha(current_head())
                else:
                    git_run("checkout", "-b", target_branch)
                action = "Created and switched to feature branch"
    else:
        action = "Resolved feature branch metadata (dry run; pass --create to create/switch)"

    print(f"{action}:")
    print(f"- Branch: `{target_branch}`")
    print(f"- Base branch: `{base_branch}`")
    print(f"- Base commit: `{base_commit}`")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    iteration = iteration_path(args.iteration)
    branch, _ = check_branch_guard(iteration)
    snap = check_verify_passed(iteration)
    if args.check_staged:
        check_staged()
    next_id = next_baseline_id(iteration)
    print(f"SDD Baseline gate passed on branch `{branch}`.")
    print(f"- Next baseline ID: `{next_id}`")
    print(f"- Snapshot HEAD: `{snap['Snapshot HEAD']}`")
    print(f"- Snapshot code SHA256: `{snap['Snapshot code SHA256']}`")
    print(f"- Snapshot Plan SHA256: `{snap['Snapshot Plan SHA256']}`")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    iteration = iteration_path(args.iteration)
    branch, meta = check_branch_guard(iteration)
    snap = check_verify_passed(iteration)
    check_staged()

    staged_files = [
        line for line in git_run("diff", "--cached", "--name-only").stdout.splitlines() if line.strip()
    ]
    if not staged_files:
        raise ValueError(
            "No staged changes found. Stage only in-scope files for this Baseline before calling baseline.py create."
        )

    baseline_id = next_baseline_id(iteration)
    iter_num = iteration.name[:3]
    summary = args.summary.strip()
    if not summary:
        raise ValueError("--summary must be non-empty")
    subject = f"sdd({iter_num})[{baseline_id}]: {args.type} {summary}"
    plans_str = ",".join(p.strip() for p in (args.plans or "").split(",") if p.strip()) or "ALL"
    existing = parse_git_baselines(iteration)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    parent_short = short_sha(current_head())

    ledger = update_baselines_ledger(
        iteration,
        branch,
        meta,
        {
            "id": baseline_id,
            "plans": plans_str,
            "subject": subject,
            "parent": parent_short,
            "code_sha256": snap["Snapshot code SHA256"],
            "plan_sha256": snap["Snapshot Plan SHA256"],
            "recorded_at": now_iso,
        },
        existing,
    )
    rel_ledger = ledger.relative_to(ROOT).as_posix()
    git_run("add", rel_ledger)
    # Re-verify staged content still matches verified working files (ledger is excluded from code/Plan digest)
    check_staged()

    body_lines = [
        f"Baseline checkpoint {baseline_id} for SDD Iteration {iteration.name}.",
        "",
        f"SDD-Iteration: {iteration.name}",
        f"SDD-Baseline: {baseline_id}",
        f"SDD-Plans: {plans_str}",
        f"SDD-Code-SHA256: {snap['Snapshot code SHA256']}",
        f"SDD-Plan-SHA256: {snap['Snapshot Plan SHA256']}",
    ]
    git_run("commit", "-m", subject, "-m", "\n".join(body_lines))
    new_sha = current_head()
    print(f"Created Baseline `{baseline_id}` on branch `{branch}`:")
    print(f"- Commit: `{short_sha(new_sha)}` ({new_sha})")
    print(f"- Subject: {subject}")
    print(f"- Plans: {plans_str}")
    print(f"- Ledger: `{rel_ledger}`")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    iteration = iteration_path(args.iteration)
    branch = current_branch()
    meta = parse_index_branch_meta(iteration)
    entries = parse_git_baselines(iteration)
    dirty = bool(git_run("status", "--porcelain", check=False).stdout.strip())
    payload = {
        "iteration": iteration.name,
        "current_branch": branch,
        "declared_branch": meta.get("Branch", ""),
        "base_branch": meta.get("Base branch", ""),
        "base_commit": meta.get("Base commit", ""),
        "head": current_head(),
        "short_head": short_sha(current_head()),
        "upstream": upstream_ref() or "",
        "dirty": dirty,
        "next_baseline": next_baseline_id(iteration),
        "baselines": entries,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"Iteration: {payload['iteration']}")
    print(f"Branch: {branch or '(detached)'} (declared: {payload['declared_branch'] or 'none'}, base: {payload['base_branch'] or 'unknown'} @ {payload['base_commit'] or 'unknown'})")
    print(f"HEAD: {payload['short_head']} | Working tree: {'dirty' if dirty else 'clean'} | Upstream: {payload['upstream'] or 'none'}")
    print(f"Next baseline ID: {payload['next_baseline']}")
    if not entries:
        print("Baselines: None recorded on current branch.")
        return 0
    print("\n| ID | Commit | Plans | Date | Subject |")
    print("|---|---|---|---|---|")
    for e in entries:
        print(f"| {e['id']} | `{e['short_commit']}` | {e['plans'] or '-'} | {e['date'][:10]} | {e['subject']} |")
    return 0


def resolve_target_commit(iteration: Path, meta: dict[str, str], target: str) -> tuple[str, str]:
    if target.lower() == "base":
        base = meta.get("Base commit")
        if not base or base == "UNBORN":
            raise ValueError("Cannot resolve `base`: plan-index.md has no valid Base commit")
        sha = git_run("rev-parse", "--verify", f"{base}^{{commit}}").stdout.strip()
        return "base", sha
    entries = parse_git_baselines(iteration)
    matches = [e for e in entries if e["kind"] == "baseline" and e["id"] == target]
    if not matches:
        raise ValueError(f"Baseline {target!r} not found in current branch history for {iteration.name}")
    # Take latest occurrence if any
    chosen = matches[-1]
    return chosen["id"], chosen["commit"]


def cmd_rollback(args: argparse.Namespace) -> int:
    iteration = iteration_path(args.iteration)
    branch, meta = check_branch_guard(iteration)
    if current_head() == "UNBORN":
        raise ValueError("Cannot rollback on an unborn branch with no commits")

    target_label, target_sha = resolve_target_commit(iteration, meta, args.to)
    head = current_head()

    # Check if target is an ancestor of HEAD
    if git_run("merge-base", "--is-ancestor", target_sha, head, check=False).returncode != 0:
        raise ValueError(f"Target {target_label} ({short_sha(target_sha)}) is not an ancestor of current HEAD")

    mode = args.mode
    if head != target_sha:
        pushed = commits_pushed_after(target_sha)
        if mode == "auto":
            mode = "revert" if pushed else "reset"
        elif mode == "reset" and pushed:
            raise ValueError(
                f"Commits after {target_label} have already been pushed to `{upstream_ref()}`. "
                "Destructive reset is blocked to avoid force push; use --mode revert (or --mode auto)."
            )

    status = git_run("status", "--porcelain").stdout.strip()
    backup_path: Path | None = None
    if status:
        if not args.discard_working:
            raise ValueError(
                "Working tree has uncommitted changes. Review/stash unrelated changes first, "
                "or pass --discard-working (a safety patch backup will be written under .git/sdd-backups/)."
            )
        backup_path = save_working_backup(iteration, include_untracked=args.clean_untracked)

    # Case 1: Already at target commit; only discard dirty working tree
    if head == target_sha:
        if status:
            git_run("reset", "--hard", "HEAD")
            if args.clean_untracked:
                git_run("clean", "-fd")
        print(f"Restored working tree to {target_label} (`{short_sha(target_sha)}`) on branch `{branch}`.")
        if backup_path:
            print(f"- Safety backup: `{backup_path.relative_to(ROOT).as_posix()}`")
        print("Next: invoke $sdd-plan to revise or append the next Plan wave.")
        return 0

    # Case 2: Commits exist after target_sha
    if mode == "reset":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_ref = f"refs/sdd-archive/{iteration.name}/{stamp}"
        git_run("update-ref", archive_ref, head)
        git_run("reset", "--hard", target_sha)
        if args.clean_untracked:
            git_run("clean", "-fd")
        print(f"Rolled back branch `{branch}` to {target_label} (`{short_sha(target_sha)}`) via safe local reset.")
        print(f"- Archived previous HEAD at: `{archive_ref}` (`{short_sha(head)}`)")
        if backup_path:
            print(f"- Working-tree safety backup: `{backup_path.relative_to(ROOT).as_posix()}`")
        print("Next: invoke $sdd-plan to revise or append the next Plan wave.")
        return 0

    # Non-destructive revert mode
    if status:
        git_run("reset", "--hard", "HEAD")
        if args.clean_untracked:
            git_run("clean", "-fd")
    # Revert range target_sha..head into one clean rollback commit
    try:
        git_run("revert", "--no-commit", f"{target_sha}..{head}")
    except ValueError:
        git_run("revert", "--abort", check=False)
        raise
    iter_num = iteration.name[:3]
    reason = args.reason.strip() if args.reason else f"rollback to {target_label}"
    subject = f"sdd({iter_num})[rollback]: revert to {target_label}"
    body = "\n".join([
        f"Non-destructive rollback to {target_label} ({short_sha(target_sha)}): {reason}",
        "",
        f"SDD-Iteration: {iteration.name}",
        f"SDD-Rollback-To: {target_label}",
        f"SDD-Rollback-Target-Commit: {target_sha}",
    ])
    git_run("commit", "-m", subject, "-m", body)
    new_sha = current_head()
    print(f"Rolled back branch `{branch}` to state of {target_label} via non-destructive revert commit `{short_sha(new_sha)}`.")
    if backup_path:
        print(f"- Working-tree safety backup: `{backup_path.relative_to(ROOT).as_posix()}`")
    print("Next: invoke $sdd-plan to revise or append the next Plan wave.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_branch = sub.add_parser("branch", help="Create, bind, or verify the Iteration feature branch")
    p_branch.add_argument("iteration", help="Exact Iteration name or unique three-digit ID")
    p_branch.add_argument("--name", help="Custom non-protected branch name (default: feat/sdd-<iteration>)")
    p_branch.add_argument("--base", help="Base branch to record or branch from")
    p_branch.add_argument("--create", action="store_true", help="Create and checkout the feature branch")
    p_branch.add_argument("--switch-existing", action="store_true", help="Checkout if branch already exists")
    p_branch.add_argument("--check", action="store_true", help="Verify current branch matches policy and plan-index.md")
    p_branch.add_argument("--require-declared", action="store_true", help="Fail --check if plan-index.md omits Branch")
    p_branch.set_defaults(func=cmd_branch)

    p_check = sub.add_parser("check", help="Run Baseline pre-commit gate (branch + Verify Passed + snapshot)")
    p_check.add_argument("iteration", help="Exact Iteration name or unique three-digit ID")
    p_check.add_argument("--check-staged", action="store_true", help="Also reject partial/stale staging")
    p_check.set_defaults(func=cmd_check)

    p_create = sub.add_parser("create", help="Create a verified Baseline commit on the feature branch")
    p_create.add_argument("iteration", help="Exact Iteration name or unique three-digit ID")
    p_create.add_argument("--summary", required=True, help="Short description of what this Baseline delivers")
    p_create.add_argument("--type", choices=COMMIT_TYPES, default="feat", help="Commit type (default: feat)")
    p_create.add_argument("--plans", default="", help="Comma-separated Plan IDs covered, e.g. P01 or P01,P02")
    p_create.set_defaults(func=cmd_create)

    p_list = sub.add_parser("list", help="List feature branch info and Baseline commits for an Iteration")
    p_list.add_argument("iteration", help="Exact Iteration name or unique three-digit ID")
    p_list.add_argument("--json", action="store_true", help="Emit structured JSON")
    p_list.set_defaults(func=cmd_list)

    p_rb = sub.add_parser("rollback", help="Safely roll back the feature branch to a prior Baseline or base")
    p_rb.add_argument("iteration", help="Exact Iteration name or unique three-digit ID")
    p_rb.add_argument("--to", required=True, help="Target baseline ID (e.g. b1) or `base`")
    p_rb.add_argument("--mode", choices=("auto", "reset", "revert"), default="auto")
    p_rb.add_argument("--reason", default="", help="Short reason recorded in revert commit")
    p_rb.add_argument("--discard-working", action="store_true", help="Backup and discard uncommitted working changes")
    p_rb.add_argument("--clean-untracked", action="store_true", help="Also remove untracked files when discarding")
    p_rb.set_defaults(func=cmd_rollback)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"SDD baseline error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
