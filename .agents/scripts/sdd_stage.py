#!/usr/bin/env python3
"""Unified deterministic stage engineering CLI for SDD workflows.

Automates repetitive SDD stage plumbing (Plan init/render, Verify snapshot +
machine-fact assembly/finalization, Delivery gate + zero-token delivery receipt)
so LLMs focus strictly on code, semantic judgment, and human-facing decisions.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / ".agents/scripts"
CHECK_REPO = SCRIPTS_DIR / "check_repository.py"
TRACE_SCRIPT = SCRIPTS_DIR / "sdd_trace.py"
SNAPSHOT_SCRIPT = ROOT / ".agents/skills/sdd-verify/scripts/code_snapshot.py"
BASELINE_SCRIPT = ROOT / ".agents/skills/sdd-baseline/scripts/baseline.py"
RENDER_SCRIPT = ROOT / ".agents/skills/sdd-plan/scripts/render_plan_view.py"
DELIVERY_GATE = ROOT / ".codex/hooks/check_iteration_delivery.py"

sys.path.insert(0, str(SNAPSHOT_SCRIPT.parent))
from code_snapshot import check_snapshot, check_staged, iteration_path, snapshot  # noqa: E402

if BASELINE_SCRIPT.is_file():
    sys.path.insert(0, str(BASELINE_SCRIPT.parent))
    from baseline import (  # noqa: E402
        check_branch_guard,
        check_verify_passed,
        parse_index_branch_meta,
    )
else:
    check_branch_guard = None
    check_verify_passed = None
    parse_index_branch_meta = None

HEADER_START = "<!-- sdd:machine-header:start -->"
HEADER_END = "<!-- sdd:machine-header:end -->"
FACTS_START = "<!-- sdd:machine-facts:start -->"
FACTS_END = "<!-- sdd:machine-facts:end -->"

SEMANTIC_VERIFY_SKELETON = """## 2. G1 Checklist

Record one line per G1 requirement/check (`Pass` / `Fail` / `Unverified`) with a concise human-readable observation:

- [ ] `R1` — Pending

## 3. Issues Found

None.

## 4. Unverified / Human Checks

None.

## 5. Verdict

Pending verification.
"""


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _run(cmd: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _git_lines(*args: str) -> list[str]:
    res = _run(["git", *args])
    if res.returncode != 0:
        return []
    return [ln for ln in res.stdout.splitlines() if ln.strip()]


def _compile_trace_best_effort(iteration_name: str) -> tuple[bool, str]:
    if not TRACE_SCRIPT.is_file():
        return False, "sdd_trace.py unavailable"
    res = _run([sys.executable, str(TRACE_SCRIPT), "compile", iteration_name])
    if res.returncode == 0:
        return True, (res.stdout.strip() or "compiled")
    return False, (res.stderr or res.stdout).strip()


def _load_ledger_facts(iteration: Path) -> dict[str, Any]:
    ledger = iteration / "evidence-ledger.jsonl"
    if not ledger.is_file():
        return {"present": False, "commands": [], "files": [], "total_events": 0}
    cmds: list[dict[str, Any]] = []
    files: dict[str, int] = {}
    total = 0
    for raw in ledger.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        op = rec.get("op")
        if op in ("session_summary", "turn_usage"):
            continue
        total += 1
        if op == "cmd":
            cmds.append({
                "id": rec.get("id", ""),
                "exit": rec.get("exit_code"),
                "cmd": str(rec.get("cmd", "")).replace("\n", " ")[:110],
            })
        elif op in ("file_mut", "external_edit"):
            p = str(rec.get("path", ""))
            if p and not p.startswith(".sdd/") and not p.startswith(".memory/"):
                files[p] = files.get(p, 0) + int(rec.get("edits") or 1)
    return {
        "present": True,
        "commands": cmds[-12:],
        "files": sorted(files.keys()),
        "total_events": total,
    }


def _collect_git_changed_files() -> tuple[list[str], list[str]]:
    """Return (code_files, sdd_or_memory_files) modified/untracked in working tree."""
    code_files: list[str] = []
    meta_files: list[str] = []
    for line in _git_lines("status", "--porcelain", "-uall"):
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1].strip()
        path = path.strip('"')
        if path.startswith(".sdd/") or path.startswith(".memory/"):
            meta_files.append(path)
        else:
            code_files.append(path)
    return sorted(set(code_files)), sorted(set(meta_files))


def _render_machine_header(
    iteration: Path,
    snap: dict[str, str],
    *,
    executor: str,
    mode: str,
    overall: str,
    execution: str,
    verified_at: str,
    captured_at: str,
    recheck_status: str,
) -> str:
    ledger_present = (iteration / "evidence-ledger.jsonl").is_file()
    ledger_note = "`evidence-ledger.jsonl`" if ledger_present else "None"
    lines = [
        HEADER_START,
        f"- Iteration: `{iteration.name}`",
        f"- Verified at: {verified_at}",
        f"- Executor: {executor}",
        f"- Execution mode: {mode}",
        f"- Overall result: {overall}",
        f"- Verification execution: {execution}",
        f"- Snapshot HEAD: `{snap['Snapshot HEAD']}`",
        f"- Snapshot code SHA256: `{snap['Snapshot code SHA256']}`",
        f"- Snapshot Plan SHA256: `{snap['Snapshot Plan SHA256']}`",
        f"- Snapshot captured at: {captured_at}",
        f"- Snapshot rechecked at / result: {recheck_status}",
        f"- Trace ledger: {ledger_note}",
        HEADER_END,
    ]
    return "\n".join(lines)


def _render_machine_facts(iteration: Path, repo_check_msg: str) -> str:
    code_files, _ = _collect_git_changed_files()
    ledger = _load_ledger_facts(iteration)
    lines = [
        FACTS_START,
        f"- Repository check: {repo_check_msg}",
        f"- Working-tree code/test/config files changed: {len(code_files)}",
    ]
    if code_files:
        preview = ", ".join(f"`{p}`" for p in code_files[:15])
        if len(code_files) > 15:
            preview += f" (+{len(code_files) - 15} more)"
        lines.append(f"  - Files: {preview}")
    if ledger["present"]:
        lines.append(f"- Trace ledger events: {ledger['total_events']} (`evidence-ledger.jsonl`)")
        if ledger["commands"]:
            lines.append("- Recent traced commands:")
            for c in ledger["commands"][-8:]:
                ex = c["exit"] if c["exit"] is not None else "?"
                lines.append(f"  - `{c['id']}` [exit={ex}] `{c['cmd']}`")
    else:
        lines.append("- Trace ledger events: 0 (no trace shards captured)")
    lines.append(FACTS_END)
    return "\n".join(lines)


def _replace_or_insert_block(text: str, start: str, end: str, block: str) -> tuple[str, bool]:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if pattern.search(text):
        return pattern.sub(lambda _: block, text, count=1), True
    return text, False


def _extract_section(text: str, heading_prefix: str) -> str:
    pattern = re.compile(
        rf"^##\s+{re.escape(heading_prefix)}[^\n]*\n(.*?)(?=^##\s+|\Z)",
        re.M | re.S,
    )
    m = pattern.search(text)
    if not m:
        return ""
    body = m.group(1).strip()
    return body


def _parse_header_kv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in re.finditer(r"^- ([A-Za-z][A-Za-z0-9 /_-]+):\s*(.*?)\s*$", text, re.M):
        key = m.group(1).strip()
        if key not in out:
            out[key] = m.group(2).strip().strip("`")
    return out


# ---------------------------------------------------------------------------
# Subcommand: plan-init
# ---------------------------------------------------------------------------

def cmd_plan_init(args: argparse.Namespace) -> int:
    sdd_root = ROOT / ".sdd"
    sdd_root.mkdir(parents=True, exist_ok=True)
    raw = args.slug.strip()
    if re.fullmatch(r"\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*", raw):
        iter_name = raw
    else:
        slug = re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")
        if not slug or not slug[0].isalpha():
            print(f"Invalid Iteration slug: {raw!r} (must start with a letter)", file=sys.stderr)
            return 2
        existing = [
            int(p.name[:3])
            for p in sdd_root.iterdir()
            if p.is_dir() and re.fullmatch(r"\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*", p.name)
        ]
        next_num = (max(existing) + 1) if existing else 1
        iter_name = f"{next_num:03d}-{slug}"

    iter_dir = sdd_root / iter_name
    (iter_dir / "plans").mkdir(parents=True, exist_ok=True)

    branch_out = ""
    if BASELINE_SCRIPT.is_file():
        bcmd = [sys.executable, str(BASELINE_SCRIPT), "branch", iter_name, "--create"]
        if args.branch:
            bcmd.extend(["--name", args.branch])
        res = _run(bcmd)
        if res.returncode != 0:
            print((res.stderr or res.stdout).strip(), file=sys.stderr)
            return res.returncode
        branch_out = res.stdout.strip()

    print(f"- Iteration: `{iter_name}`")
    print(f"- Directory: `.sdd/{iter_name}`")
    print(f"- Created at: {_now_iso()}")
    if branch_out:
        print(branch_out)
    return 0


# ---------------------------------------------------------------------------
# Subcommand: plan-render
# ---------------------------------------------------------------------------

def cmd_plan_render(args: argparse.Namespace) -> int:
    try:
        iteration = iteration_path(args.iteration)
    except ValueError as err:
        print(f"sdd_stage plan-render failed: {err}", file=sys.stderr)
        return 2

    if CHECK_REPO.is_file():
        chk = _run([sys.executable, str(CHECK_REPO)])
        if chk.returncode != 0:
            print((chk.stderr or chk.stdout).strip(), file=sys.stderr)
            return chk.returncode

    if not RENDER_SCRIPT.is_file():
        print("render_plan_view.py not found", file=sys.stderr)
        return 2

    rcmd = [sys.executable, str(RENDER_SCRIPT), iteration.name]
    if args.theme:
        rcmd.extend(["--theme", args.theme])
    if args.embed_images:
        rcmd.append("--embed-images")
    if args.open:
        rcmd.append("--open")
    res = _run(rcmd)
    if res.returncode != 0:
        print((res.stderr or res.stdout).strip(), file=sys.stderr)
        return res.returncode
    if res.stdout.strip():
        print(res.stdout.strip())
    return 0


# ---------------------------------------------------------------------------
# Subcommand: verify-prep
# ---------------------------------------------------------------------------

def cmd_verify_prep(args: argparse.Namespace) -> int:
    try:
        iteration = iteration_path(args.iteration)
        snap = snapshot(iteration)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        print(f"sdd_stage verify-prep failed: {err}", file=sys.stderr)
        return 2

    _compile_trace_best_effort(iteration.name)

    repo_msg = "OK"
    if CHECK_REPO.is_file():
        chk = _run([sys.executable, str(CHECK_REPO)])
        out = (chk.stdout or chk.stderr).strip().replace("\n", " | ")
        if chk.returncode != 0:
            repo_msg = f"FAILED ({out})"
        elif out:
            repo_msg = f"OK ({out})"

    now = _now_iso()
    header = _render_machine_header(
        iteration,
        snap,
        executor=args.executor,
        mode=args.mode,
        overall="Not run",
        execution="Not run",
        verified_at=now,
        captured_at=now,
        recheck_status="Pending",
    )
    facts = _render_machine_facts(iteration, repo_msg)

    verify_path = iteration / "verify.md"
    if verify_path.is_file():
        existing = verify_path.read_text(encoding="utf-8")
        updated, had_header = _replace_or_insert_block(existing, HEADER_START, HEADER_END, header)
        if had_header:
            updated, had_facts = _replace_or_insert_block(updated, FACTS_START, FACTS_END, facts)
            if not had_facts:
                updated = updated.rstrip() + "\n\n## 6. Machine-Collected Facts (Auto-Generated)\n\n" + facts + "\n"
            verify_path.write_text(updated, encoding="utf-8")
        else:
            # Legacy verify.md without machine delimiters: preserve semantic sections cleanly
            issues = _extract_section(existing, "7.") or _extract_section(existing, "3.") or "None."
            unverified = _extract_section(existing, "8.") or _extract_section(existing, "4.") or "None."
            body = (
                "# Verify\n\n"
                "> Machine-audited verification record (English). Machine blocks are managed by `sdd_stage.py`.\n\n"
                "## 1. Metadata & Snapshot\n\n"
                f"{header}\n\n"
                "## 2. G1 Checklist\n\n"
                "- [ ] `R1` — Pending\n\n"
                f"## 3. Issues Found\n\n{issues}\n\n"
                f"## 4. Unverified / Human Checks\n\n{unverified}\n\n"
                "## 5. Verdict\n\nPending verification.\n\n"
                "## 6. Machine-Collected Facts (Auto-Generated)\n\n"
                f"{facts}\n"
            )
            verify_path.write_text(body, encoding="utf-8")
    else:
        body = (
            "# Verify\n\n"
            "> Machine-audited verification record (English). Machine blocks are managed by `sdd_stage.py`.\n\n"
            "## 1. Metadata & Snapshot\n\n"
            f"{header}\n\n"
            f"{SEMANTIC_VERIFY_SKELETON}\n"
            "## 6. Machine-Collected Facts (Auto-Generated)\n\n"
            f"{facts}\n"
        )
        verify_path.write_text(body, encoding="utf-8")

    print(f"verify-prep OK: {verify_path.relative_to(ROOT).as_posix()}")
    print(f"  HEAD={snap['Snapshot HEAD'][:12]} code={snap['Snapshot code SHA256'][:12]} plan={snap['Snapshot Plan SHA256'][:12]} repo={repo_msg}")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: verify-finalize
# ---------------------------------------------------------------------------

def cmd_verify_finalize(args: argparse.Namespace) -> int:
    if args.result == "Passed" and args.execution != "Complete":
        print(
            "sdd_stage verify-finalize refused: Passed requires --execution Complete",
            file=sys.stderr,
        )
        return 2

    try:
        iteration = iteration_path(args.iteration)
        verify_path = iteration / "verify.md"
        if not verify_path.is_file():
            raise ValueError("verify.md missing; run verify-prep first")
        current = snapshot(iteration)
        check_snapshot(iteration, current)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        print(f"sdd_stage verify-finalize failed: {err}", file=sys.stderr)
        return 2

    _compile_trace_best_effort(iteration.name)

    repo_msg = "OK"
    if CHECK_REPO.is_file():
        chk = _run([sys.executable, str(CHECK_REPO)])
        out = (chk.stdout or chk.stderr).strip().replace("\n", " | ")
        if chk.returncode != 0:
            repo_msg = f"FAILED ({out})"
        elif out:
            repo_msg = f"OK ({out})"

    text = verify_path.read_text(encoding="utf-8")
    kv = _parse_header_kv(text)
    now = _now_iso()
    header = _render_machine_header(
        iteration,
        current,
        executor=kv.get("Executor", "Main agent"),
        mode=kv.get("Execution mode", "Main agent (default)"),
        overall=args.result,
        execution=args.execution,
        verified_at=now,
        captured_at=kv.get("Snapshot captured at", now),
        recheck_status=f"{now} / Matched (`code_snapshot.py {iteration.name} --check`)",
    )
    facts = _render_machine_facts(iteration, repo_msg)

    updated, had_header = _replace_or_insert_block(text, HEADER_START, HEADER_END, header)
    if not had_header:
        print(
            "sdd_stage verify-finalize failed: verify.md missing machine-header markers; run verify-prep first",
            file=sys.stderr,
        )
        return 2
    updated, had_facts = _replace_or_insert_block(updated, FACTS_START, FACTS_END, facts)
    if not had_facts:
        updated = updated.rstrip() + "\n\n## 6. Machine-Collected Facts (Auto-Generated)\n\n" + facts + "\n"
    verify_path.write_text(updated, encoding="utf-8")

    # Best-effort HTML refresh
    if not args.skip_render and RENDER_SCRIPT.is_file() and (iteration / "plan-index.md").is_file():
        _run([sys.executable, str(RENDER_SCRIPT), iteration.name])

    print(
        f"verify-finalize OK: {iteration.name} -> {args.result} / {args.execution} "
        f"(snapshot Matched, code={current['Snapshot code SHA256'][:12]})"
    )
    return 0


# ---------------------------------------------------------------------------
# Subcommand: deliver-prep
# ---------------------------------------------------------------------------

def _collect_baselines_md_lines(iteration: Path) -> list[str]:
    if not BASELINE_SCRIPT.is_file():
        return []
    res = _run([sys.executable, str(BASELINE_SCRIPT), "list", iteration.name])
    if res.returncode != 0:
        return []
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]


def cmd_deliver_prep(args: argparse.Namespace) -> int:
    try:
        iteration = iteration_path(args.iteration)
        if check_branch_guard is not None and parse_index_branch_meta is not None:
            meta = parse_index_branch_meta(iteration)
            if meta.get("Branch"):
                check_branch_guard(iteration)
        else:
            meta = {}
        if check_verify_passed is not None:
            current = check_verify_passed(iteration)
        else:
            current = snapshot(iteration)
            check_snapshot(iteration, current)
        if args.check_staged:
            check_staged()
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        print(f"sdd_stage deliver-prep failed: {err}", file=sys.stderr)
        return 2

    _compile_trace_best_effort(iteration.name)

    verify_text = (iteration / "verify.md").read_text(encoding="utf-8")
    vkv = _parse_header_kv(verify_text)
    unverified = _extract_section(verify_text, "4.") or _extract_section(verify_text, "8.") or "None."
    verdict = _extract_section(verify_text, "5.") or _extract_section(verify_text, "10.") or "Passed."

    branch = _git_lines("rev-parse", "--abbrev-ref", "HEAD")
    cur_branch = branch[0] if branch else meta.get("Branch", "unknown")
    staged = sorted(set(_git_lines("diff", "--cached", "--name-only")))
    all_code, all_meta = _collect_git_changed_files()
    all_dirty = sorted(set(all_code + all_meta))
    excluded = [p for p in all_dirty if staged and p not in staged]

    baselines_lines = _collect_baselines_md_lines(iteration)
    commit_type = args.type or "feat"
    summary_text = args.summary or f"deliver {iteration.name}"
    planned_subject = f"sdd({iteration.name[:3]}): {commit_type} {summary_text}"

    lines = [
        "# Delivery Receipt",
        "",
        "<!-- sdd:auto-generated by sdd_stage.py deliver-prep (0 LLM tokens) -->",
        "",
        "## 1. Metadata",
        "",
        f"- Iteration: `{iteration.name}`",
        f"- Generated at: {_now_iso()}",
        f"- Branch: `{cur_branch}`",
        f"- Base branch / commit: `{meta.get('Base branch', '-')}` / `{meta.get('Base commit', '-')}`",
        f"- Planned commit subject: `{planned_subject}`",
        f"- Trace ledger: `{'evidence-ledger.jsonl' if (iteration / 'evidence-ledger.jsonl').is_file() else 'None'}`",
        "",
        "## 2. Verification & Snapshot",
        "",
        f"- Overall result: {vkv.get('Overall result', 'Passed')}",
        f"- Verification execution: {vkv.get('Verification execution', 'Complete')}",
        f"- Snapshot HEAD: `{current['Snapshot HEAD']}`",
        f"- Snapshot code SHA256: `{current['Snapshot code SHA256']}`",
        f"- Snapshot Plan SHA256: `{current['Snapshot Plan SHA256']}`",
        f"- Snapshot recheck: Matched (`--check{' --check-staged' if args.check_staged else ''}`)",
        "",
        "## 3. Verdict & Remaining Human/G2 Items",
        "",
        verdict,
        "",
        "### Unverified / Follow-Up Checks",
        "",
        unverified,
        "",
        "## 4. Baselines",
        "",
    ]
    if baselines_lines:
        lines.extend(f"- {ln}" for ln in baselines_lines)
    else:
        lines.append("- None (single delivery commit)")

    lines.extend(["", "## 5. Git Scope Snapshot", ""])
    if staged:
        lines.append(f"- Staged files ({len(staged)}):")
        lines.extend(f"  - `{p}`" for p in staged)
        if excluded:
            lines.append(f"- Unstaged / excluded working-tree files ({len(excluded)}):")
            lines.extend(f"  - `{p}`" for p in excluded[:30])
            if len(excluded) > 30:
                lines.append(f"  - (+{len(excluded) - 30} more)")
    else:
        lines.append(f"- Working-tree changed code/test/config files ({len(all_code)}):")
        lines.extend(f"  - `{p}`" for p in all_code[:40])
        if len(all_code) > 40:
            lines.append(f"  - (+{len(all_code) - 40} more)")

    delivery_path = iteration / "delivery.md"
    delivery_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    # If delivery.md is already staged and --check-staged was requested, re-stage
    # ONLY the auto-generated delivery.md so staged == working tree cleanly.
    rel_delivery = delivery_path.relative_to(ROOT).as_posix()
    if args.check_staged and rel_delivery in staged:
        _run(["git", "add", "--", rel_delivery])

    # Run explicit delivery gate
    if DELIVERY_GATE.is_file():
        gcmd = [sys.executable, str(DELIVERY_GATE), iteration.name]
        if args.check_staged:
            gcmd.append("--check-staged")
        gres = _run(gcmd)
        if gres.returncode != 0:
            print((gres.stderr or gres.stdout).strip(), file=sys.stderr)
            return gres.returncode

    print(f"deliver-prep OK: {delivery_path.relative_to(ROOT).as_posix()} (gate passed, branch={cur_branch})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    pi = sub.add_parser("plan-init", help="Allocate Iteration dir and bind feature branch")
    pi.add_argument("slug", help="Short kebab-case slug or explicit <NNN-short-title>")
    pi.add_argument("--branch", help="Optional custom non-protected branch name")
    pi.set_defaults(func=cmd_plan_init)

    pr = sub.add_parser("plan-render", help="Run repo check and render plan-view.html")
    pr.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    pr.add_argument("--theme", choices=("auto", "light", "dark"), default="auto")
    pr.add_argument("--embed-images", action="store_true")
    pr.add_argument("--open", action="store_true")
    pr.set_defaults(func=cmd_plan_render)

    vp = sub.add_parser("verify-prep", help="Compile trace, capture snapshot, and write verify.md machine blocks")
    vp.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    vp.add_argument("--executor", default="Main agent")
    vp.add_argument("--mode", default="Main agent (default)")
    vp.set_defaults(func=cmd_verify_prep)

    vf = sub.add_parser("verify-finalize", help="Recheck snapshot, stamp verdict in verify.md, refresh facts & HTML")
    vf.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    vf.add_argument("--result", required=True, choices=("Passed", "Failed", "Blocked"))
    vf.add_argument("--execution", required=True, choices=("Complete", "Incomplete"))
    vf.add_argument("--skip-render", action="store_true")
    vf.set_defaults(func=cmd_verify_finalize)

    dp = sub.add_parser("deliver-prep", help="Run delivery gates and auto-generate delivery.md (0 LLM tokens)")
    dp.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    dp.add_argument("--type", choices=("feat", "fix", "docs"), default="feat")
    dp.add_argument("--summary", default="")
    dp.add_argument("--check-staged", action="store_true")
    dp.set_defaults(func=cmd_deliver_prep)

    return p


def main() -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
