#!/usr/bin/env python3
"""Unified deterministic stage engineering CLI for SDD workflows.

Automates repetitive SDD stage plumbing (Plan init/render, Verify snapshot +
machine-fact assembly/finalization, Delivery gate + zero-token delivery receipt)
so LLMs focus strictly on code, semantic judgment, and human-facing decisions.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import webbrowser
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
        current_branch,
        current_head,
        default_branch_name,
        is_protected_branch,
        next_baseline_id,
        parse_git_baselines,
        parse_index_branch_meta,
        short_sha,
        upstream_ref,
    )
else:
    check_branch_guard = None
    check_verify_passed = None
    current_branch = None
    current_head = None
    default_branch_name = None
    is_protected_branch = None
    next_baseline_id = None
    parse_git_baselines = None
    parse_index_branch_meta = None
    short_sha = None
    upstream_ref = None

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
    res = _run(["git", "-c", "core.quotepath=false", *args])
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
    branch_meta: dict[str, str] = {}
    if BASELINE_SCRIPT.is_file():
        bcmd = [sys.executable, str(BASELINE_SCRIPT), "branch", iter_name, "--create"]
        if args.branch:
            bcmd.extend(["--name", args.branch])
        res = _run(bcmd)
        if res.returncode != 0:
            msg = (res.stderr or res.stdout).strip()
            if getattr(args, "json", False):
                print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False, indent=2))
            else:
                print(msg, file=sys.stderr)
            return res.returncode
        branch_out = res.stdout.strip()
        branch_meta = _parse_header_kv(branch_out)

    created_at = _now_iso()
    if getattr(args, "json", False):
        payload = {
            "ok": True,
            "iteration": iter_name,
            "directory": f".sdd/{iter_name}",
            "created_at": created_at,
            "branch": branch_meta.get("Branch", ""),
            "base_branch": branch_meta.get("Base branch", ""),
            "base_commit": branch_meta.get("Base commit", ""),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"- Iteration: `{iter_name}`")
    print(f"- Directory: `.sdd/{iter_name}`")
    print(f"- Created at: {created_at}")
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

    # If delivery.md or evidence-ledger.jsonl is already staged and --check-staged
    # was requested, re-stage ONLY these auto-generated SDD artifacts so staged == working tree.
    rel_delivery = delivery_path.relative_to(ROOT).as_posix()
    rel_ledger = (iteration / "evidence-ledger.jsonl").relative_to(ROOT).as_posix()
    if args.check_staged:
        if rel_delivery in staged:
            _run(["git", "add", "--", rel_delivery])
        if rel_ledger in staged and (iteration / "evidence-ledger.jsonl").is_file():
            _run(["git", "add", "--", rel_ledger])

    # Run explicit delivery gate
    if DELIVERY_GATE.is_file():
        gcmd = [sys.executable, str(DELIVERY_GATE), iteration.name]
        if args.check_staged:
            gcmd.append("--check-staged")
        gres = _run(gcmd)
        if gres.returncode != 0:
            print((gres.stderr or gres.stdout).strip(), file=sys.stderr)
            return gres.returncode

    if not getattr(args, "quiet", False):
        print(f"deliver-prep OK: {delivery_path.relative_to(ROOT).as_posix()} (gate passed, branch={cur_branch})")
    return 0


# ---------------------------------------------------------------------------
# Deterministic Status State Machine & Mechanical Actions (P01)
# ---------------------------------------------------------------------------

ITER_DIR_RE = re.compile(r"^\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
TEMP_UNTRACKED_SUFFIXES = (".tmp", ".bak", ".orig", ".swp", ".swo", ".log", "~")


def _safe_current_branch() -> str:
    if current_branch is not None:
        return current_branch()
    res = _run(["git", "symbolic-ref", "--quiet", "--short", "HEAD"])
    return res.stdout.strip() if res.returncode == 0 else ""


def _safe_current_head() -> str:
    if current_head is not None:
        return current_head()
    res = _run(["git", "rev-parse", "--verify", "HEAD"])
    return res.stdout.strip() if res.returncode == 0 else "UNBORN"


def _safe_short_sha(ref: str) -> str:
    if short_sha is not None:
        return short_sha(ref)
    if ref == "UNBORN":
        return "UNBORN"
    res = _run(["git", "rev-parse", "--short", ref])
    return res.stdout.strip() if res.returncode == 0 else ref[:7]


def _safe_is_protected(branch: str) -> bool:
    if is_protected_branch is not None:
        return is_protected_branch(branch)
    if not branch:
        return True
    return branch in {"main", "master", "develop", "release", "production"} or branch.startswith("release/")


def _list_iteration_dirs() -> list[Path]:
    sdd_root = ROOT / ".sdd"
    if not sdd_root.is_dir():
        return []
    dirs = [p for p in sdd_root.iterdir() if p.is_dir() and ITER_DIR_RE.fullmatch(p.name)]
    return sorted(dirs, key=lambda p: p.name, reverse=True)


def _is_iteration_delivered(iteration: Path) -> bool:
    index_path = iteration / "plan-index.md"
    if index_path.is_file():
        kv = _parse_header_kv(index_path.read_text(encoding="utf-8", errors="replace"))
        if kv.get("Status", "").lower() == "delivered":
            return True
    delivery_path = iteration / "delivery.md"
    if not delivery_path.is_file():
        return False
    rel = delivery_path.relative_to(ROOT).as_posix()
    tracked = _run(["git", "ls-files", "--error-unmatch", "--", rel]).returncode == 0
    if not tracked:
        return False
    dirty = _git_lines("status", "--porcelain", "--", rel)
    return not dirty


def _detect_active_iteration(explicit_id: str | None = None) -> Path | None:
    """Resolve active Iteration: explicit ID > current feature branch > newest undelivered."""
    if explicit_id:
        return iteration_path(explicit_id)

    iters = _list_iteration_dirs()
    if not iters:
        return None

    branch = _safe_current_branch()
    undelivered: list[Path] = []
    for it in iters:
        delivered = _is_iteration_delivered(it)
        if not delivered:
            undelivered.append(it)
        meta = parse_index_branch_meta(it) if parse_index_branch_meta is not None else {}
        declared = meta.get("Branch", "")
        default_br = default_branch_name(it) if default_branch_name is not None else f"feat/sdd-{it.name}"
        if branch and not _safe_is_protected(branch) and branch in (declared, default_br):
            if not delivered:
                return it

    if undelivered:
        return undelivered[0]
    return None


def _parse_open_decisions(index_text: str) -> list[dict[str, Any]]:
    """Parse Open Decisions table from plan-index.md and detect blocking items."""
    m = re.search(
        r"^#{2,4}\s+Open Decisions\b[^\n]*\n(.*?)(?=^#{2,4}\s+|\Z)",
        index_text,
        re.M | re.S,
    )
    if not m:
        return []
    block = m.group(1)
    rows: list[list[str]] = []
    for line in block.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            rows.append(cells)
    if len(rows) < 2:
        return []

    header = [c.lower() for c in rows[0]]
    blocking_col = len(header) - 1
    rec_col = -1
    for i, col in enumerate(header):
        if "block" in col:
            blocking_col = i
        if "recommend" in col:
            rec_col = i

    decisions: list[dict[str, Any]] = []
    for row in rows[1:]:
        if all(re.fullmatch(r"[-:\s]+", c or "-") for c in row):
            continue
        if not row:
            continue
        did = row[0].strip().strip("`")
        if not did or did.lower() in {"none", "-", "n/a", "无"} or (did.startswith("<") and did.endswith(">")):
            continue
        question = row[1] if len(row) > 1 else ""
        rec = row[rec_col] if (0 <= rec_col < len(row)) else ""
        raw_block = row[blocking_col].strip().lower() if (0 <= blocking_col < len(row)) else "yes"
        if raw_block in {"no", "false", "否", "n", "0", "non-blocking", "-"}:
            blocking = False
        elif raw_block in {"yes", "true", "是", "y", "1", "blocking"} or raw_block.startswith(("yes", "blocking", "是")):
            blocking = True
        else:
            blocking = True
        decisions.append({
            "id": did,
            "question": question,
            "recommendation": rec,
            "blocking": blocking,
        })
    return decisions


def _extract_problem_summary(index_text: str) -> str:
    for pat in (
        r"^- \*\*Problem(?: & Goal)?\*\*:\s*(.+)$",
        r"^- \*\*Goal\*\*:\s*(.+)$",
    ):
        m = re.search(pat, index_text, re.M)
        if m:
            return m.group(1).strip()
    return ""


def _parse_plan_waves_and_tasks(iteration: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], set[str]]:
    """Parse wave statuses, tasks, expected files, and open decisions for an Iteration."""
    index_path = iteration / "plan-index.md"
    index_text = index_path.read_text(encoding="utf-8", errors="replace") if index_path.is_file() else ""
    open_decisions = _parse_open_decisions(index_text)

    # Catalog statuses from plan-index.md as fallback/cross-check
    catalog_status: dict[str, str] = {}
    for m in re.finditer(r"^\|\s*[^|]+\|\s*(P\d+)\s*\|[^|]+\|[^|]+\|\s*([^|]+?)\s*\|", index_text, re.M):
        catalog_status[m.group(1).strip()] = m.group(2).strip()

    waves: list[dict[str, Any]] = []
    expected_files: set[str] = set()
    plans_dir = iteration / "plans"
    plan_files = sorted(plans_dir.glob("*.md")) if plans_dir.is_dir() else []

    for idx, pfile in enumerate(plan_files, start=1):
        text = pfile.read_text(encoding="utf-8", errors="replace")
        meta_sec = _extract_section(text, "1.") or text[:800]
        kv = _parse_header_kv(meta_sec)
        plan_id = kv.get("Plan ID") or f"P{idx:02d}"
        status = kv.get("Status") or catalog_status.get(plan_id) or "Planned"
        wave_label = kv.get("Wave / Target Baseline") or f"Wave {idx}"
        depends_on = kv.get("Depends on") or "None"
        reqs = [r.strip() for r in kv.get("Requirement IDs", "").split(",") if r.strip()]

        title_m = re.search(r"^#\s+(.+)$", text, re.M)
        raw_title = title_m.group(1).strip() if title_m else pfile.stem
        clean_title = re.sub(r"^Plan\s+\d+\s*[—–-]\s*", "", raw_title)
        clean_title = re.sub(r"\s*\(Agent Execution Spec[^)]*\)\s*$", "", clean_title).strip()

        tasks: list[dict[str, Any]] = []
        lines = text.splitlines()
        cur_task: dict[str, Any] | None = None
        for line in lines:
            tm = re.match(r"^\s*-\s+\[([ xX])\]\s+(T\d+)\s*(?:[—–:-]\s*)?(.*)$", line)
            if tm:
                cur_task = {
                    "id": tm.group(2).strip(),
                    "title": tm.group(3).strip(),
                    "done": tm.group(1).lower() == "x",
                    "expected_files": [],
                }
                tasks.append(cur_task)
                continue
            if cur_task is not None:
                if line.startswith("## "):
                    cur_task = None
                elif "Expected files:" in line:
                    found = []
                    for raw_f in re.findall(r"`([^`]+)`", line):
                        cleaned = raw_f.strip()
                        while cleaned.startswith("./"):
                            cleaned = cleaned[2:]
                        if cleaned:
                            found.append(cleaned)
                    cur_task["expected_files"].extend(found)
                    expected_files.update(found)

        # Also collect files from §3.1 File & Symbol Map table
        for fm in re.finditer(r"^\|\s*(?:NEW|MOD|DEL)\s*\|\s*`([^`]+)`\s*\|", text, re.M):
            cleaned = fm.group(1).strip()
            while cleaned.startswith("./"):
                cleaned = cleaned[2:]
            if cleaned:
                expected_files.add(cleaned)

        done_cnt = sum(1 for t in tasks if t["done"])
        waves.append({
            "plan_id": plan_id,
            "file": pfile.relative_to(ROOT).as_posix(),
            "title": clean_title,
            "wave": wave_label,
            "status": status,
            "locked": status.lower().startswith("baselined"),
            "depends_on": depends_on,
            "requirements": reqs,
            "tasks": tasks,
            "tasks_done": done_cnt,
            "tasks_total": len(tasks),
        })

    return waves, open_decisions, expected_files


def _path_matches_expected(path: str, expected_files: set[str]) -> bool:
    if path in expected_files:
        return True
    for exp in expected_files:
        norm = exp.rstrip("/")
        if exp.endswith("/") and path.startswith(norm + "/"):
            return True
    return False


def _classify_working_tree_files(iteration: Path | None, expected_files: set[str]) -> list[dict[str, Any]]:
    """Enumerate Git working-tree changes and classify default selection for delivery."""
    results: list[dict[str, Any]] = []
    iter_prefix = f".sdd/{iteration.name}/" if iteration is not None else ""
    seen: set[str] = set()
    for line in _git_lines("status", "--porcelain", "-uall"):
        if len(line) < 4:
            continue
        xy = line[:2]
        raw_path = line[3:].strip()
        if " -> " in raw_path:
            raw_path = raw_path.split(" -> ", 1)[1].strip()
        path = raw_path.strip('"')
        if not path or path in seen:
            continue
        seen.add(path)

        tracked = xy != "??"
        in_expected = _path_matches_expected(path, expected_files)
        lower_name = Path(path).name.lower()
        is_temp = any(lower_name.endswith(suf) for suf in TEMP_UNTRACKED_SUFFIXES)

        if iter_prefix and path.startswith(iter_prefix):
            category = "sdd"
            default_selected = True
        elif path.startswith(".sdd/"):
            category = "other_sdd"
            default_selected = False
        elif path in (".memory/context.md", ".memory/project-map.md"):
            category = "memory"
            default_selected = True
        elif tracked:
            category = "code"
            default_selected = True
        else:
            if in_expected and not is_temp:
                category = "code"
                default_selected = True
            else:
                category = "untracked_extra"
                default_selected = False

        results.append({
            "path": path,
            "git_status": xy.strip() or "M",
            "tracked": tracked,
            "category": category,
            "in_expected": in_expected,
            "default_selected": default_selected,
        })
    return sorted(results, key=lambda item: (0 if item["default_selected"] else 1, item["path"]))


def _derive_view_state(
    *,
    iteration: Path | None,
    index_status: str,
    waves: list[dict[str, Any]],
    blocking_decisions: int,
    verify_info: dict[str, Any],
    tasks_done: int,
    tasks_total: int,
    delivered: bool,
) -> tuple[str, list[dict[str, str]], list[str]]:
    """Derive 5 canonical view states, 4-stage rail, and allowed actions."""
    if iteration is None:
        stages = [
            {"id": "plan", "label": "Plan", "state": "pending"},
            {"id": "implement", "label": "Implement", "state": "pending"},
            {"id": "verify", "label": "Verify", "state": "pending"},
            {"id": "delivery", "label": "Delivery", "state": "pending"},
        ]
        return "idle", stages, ["plan_init", "send_plan", "send_direct"]

    unlocked_waves = [w for w in waves if not w["locked"]]
    any_unapproved = any(w["status"].lower() not in {"approved"} for w in unlocked_waves)
    plan_approved = (
        blocking_decisions == 0
        and index_status.lower() in {"approved", "delivered"}
        and (not unlocked_waves or not any_unapproved)
    )

    if delivered:
        stages = [
            {"id": "plan", "label": "Plan", "state": "done"},
            {"id": "implement", "label": "Implement", "state": "done"},
            {"id": "verify", "label": "Verify", "state": "done"},
            {"id": "delivery", "label": "Delivery", "state": "done"},
        ]
        return "idle", stages, ["plan_init", "plan_open"]

    v_exists = verify_info["exists"]
    v_overall = verify_info["overall"]
    v_exec = verify_info["execution"]
    v_fresh = verify_info["snapshot_fresh"]

    if v_exists and v_overall in {"Failed", "Blocked"}:
        stages = [
            {"id": "plan", "label": "Plan", "state": "done"},
            {"id": "implement", "label": "Implement", "state": "done"},
            {"id": "verify", "label": "Verify", "state": "failed"},
            {"id": "delivery", "label": "Delivery", "state": "pending"},
        ]
        return "drift_or_failed", stages, ["send_fix_reverify", "baseline_rollback", "plan_open"]

    if v_exists and v_overall == "Passed" and v_exec == "Complete":
        if v_fresh:
            stages = [
                {"id": "plan", "label": "Plan", "state": "done"},
                {"id": "implement", "label": "Implement", "state": "done"},
                {"id": "verify", "label": "Verify", "state": "done"},
                {"id": "delivery", "label": "Delivery", "state": "active"},
            ]
            return "verified", stages, ["deliver_exec", "baseline_create", "plan_open"]
        stages = [
            {"id": "plan", "label": "Plan", "state": "done"},
            {"id": "implement", "label": "Implement", "state": "done"},
            {"id": "verify", "label": "Verify", "state": "drift"},
            {"id": "delivery", "label": "Delivery", "state": "pending"},
        ]
        return "drift_or_failed", stages, ["send_fix_reverify", "send_verify", "baseline_rollback", "plan_open"]

    if not plan_approved:
        stages = [
            {"id": "plan", "label": "Plan", "state": "active"},
            {"id": "implement", "label": "Implement", "state": "pending"},
            {"id": "verify", "label": "Verify", "state": "pending"},
            {"id": "delivery", "label": "Delivery", "state": "pending"},
        ]
        actions = ["plan_open", "send_plan_revise"]
        if blocking_decisions == 0:
            actions.insert(0, "plan_approve")
            actions.append("send_run")
        return "plan_review", stages, actions

    # Approved and in-flight (Implement or Verify Not run)
    impl_done = tasks_total > 0 and tasks_done >= tasks_total
    stages = [
        {"id": "plan", "label": "Plan", "state": "done"},
        {"id": "implement", "label": "Implement", "state": "done" if (impl_done or v_exists) else "active"},
        {"id": "verify", "label": "Verify", "state": "active" if (impl_done or v_exists) else "pending"},
        {"id": "delivery", "label": "Delivery", "state": "pending"},
    ]
    return "running", stages, ["plan_open", "send_run", "send_verify"]


def _build_history() -> dict[str, Any]:
    iterations_out: list[dict[str, Any]] = []
    for it in _list_iteration_dirs():
        index_path = it / "plan-index.md"
        index_text = index_path.read_text(encoding="utf-8", errors="replace") if index_path.is_file() else ""
        kv = _parse_header_kv(index_text)
        waves, _, _ = _parse_plan_waves_and_tasks(it)
        done = sum(w["tasks_done"] for w in waves)
        total = sum(w["tasks_total"] for w in waves)
        delivered = _is_iteration_delivered(it)
        verify_path = it / "verify.md"
        v_overall = ""
        if verify_path.is_file():
            v_overall = _parse_header_kv(verify_path.read_text(encoding="utf-8", errors="replace")).get("Overall result", "")
        iterations_out.append({
            "id": it.name,
            "num": it.name[:3],
            "title": it.name[4:],
            "status": "Delivered" if delivered else kv.get("Status", "Planned"),
            "branch": kv.get("Branch", ""),
            "verify_result": v_overall,
            "tasks_done": done,
            "tasks_total": total,
            "delivered": delivered,
            "has_plan_view": (it / "plan-view.html").is_file(),
        })

    direct_out: list[dict[str, Any]] = []
    direct_dir = ROOT / ".sdd/direct"
    if direct_dir.is_dir():
        for md in sorted(direct_dir.glob("*.md"), reverse=True)[:20]:
            text = md.read_text(encoding="utf-8", errors="replace")
            title_m = re.search(r"^#\s+(.+)$", text, re.M)
            date_m = re.match(r"^(\d{4}-\d{2}-\d{2})-(.+)$", md.stem)
            direct_out.append({
                "slug": md.stem,
                "file": md.relative_to(ROOT).as_posix(),
                "date": date_m.group(1) if date_m else "",
                "title": title_m.group(1).strip() if title_m else md.stem,
            })

    return {"iterations": iterations_out, "direct_records": direct_out}


def _parse_verify_g1_checklist(vtext: str) -> list[dict[str, Any]]:
    sec = _extract_section(vtext, "2.")
    if not sec:
        return []
    items: list[dict[str, Any]] = []
    for line in sec.splitlines():
        m = re.match(r"^\s*-\s+\[([ xX])\]\s+(.*)$", line)
        if not m:
            continue
        done = m.group(1).lower() == "x"
        rest = m.group(2).strip()
        # e.g. `R1` (`V1`): `Pass` — detail...
        id_m = re.match(r"^`?([A-Za-z0-9_-]+)`?(?:\s*\(`?([^)`]+)`?\))?\s*(?:[:—–-]\s*)?(.*)$", rest)
        req_id = id_m.group(1) if id_m else ""
        check_id = (id_m.group(2) or "") if id_m else ""
        tail = (id_m.group(3) or rest).strip() if id_m else rest
        status = "Pass" if done else "Pending"
        detail = tail
        st_m = re.match(r"^`?(Pass|Fail|Unverified|Pending|Blocked|Deferred|Not run)`?\s*(?:[—–:-]\s*)?(.*)$", tail, re.I)
        if st_m:
            status = st_m.group(1)
            detail = st_m.group(2).strip()
        items.append({
            "id": req_id,
            "check_id": check_id,
            "done": done,
            "status": status,
            "detail": detail[:280],
        })
    return items


def _parse_verify_bullets(section_text: str) -> list[str]:
    if not section_text or section_text.strip().rstrip(".").lower() == "none":
        return []
    out: list[str] = []
    for line in section_text.splitlines():
        s = line.strip()
        if s.startswith("- "):
            out.append(s[2:].strip()[:260])
    if not out and section_text.strip():
        out.append(section_text.strip()[:260])
    return out[:10]


def _collect_status_payload(explicit_iteration: str | None = None) -> dict[str, Any]:
    branch = _safe_current_branch()
    head = _safe_current_head()
    remotes = _git_lines("remote")
    up_ref = upstream_ref() if upstream_ref is not None else ""

    active = _detect_active_iteration(explicit_iteration)
    history = _build_history()

    active_obj: dict[str, Any] | None = None
    if active is not None:
        index_path = active / "plan-index.md"
        index_text = index_path.read_text(encoding="utf-8", errors="replace") if index_path.is_file() else ""
        kv = _parse_header_kv(index_text)
        branch_meta = parse_index_branch_meta(active) if parse_index_branch_meta is not None else {}

        guard_ok = True
        guard_err = ""
        if check_branch_guard is not None:
            try:
                check_branch_guard(active)
            except ValueError as err:
                guard_ok = False
                guard_err = str(err)
        elif _safe_is_protected(branch):
            guard_ok = False
            guard_err = f"Protected branch {branch!r}"

        waves, open_decisions, expected_files = _parse_plan_waves_and_tasks(active)
        blocking_cnt = sum(1 for d in open_decisions if d["blocking"])
        tasks_done = sum(w["tasks_done"] for w in waves)
        tasks_total = sum(w["tasks_total"] for w in waves)
        delivered = _is_iteration_delivered(active)

        verify_path = active / "verify.md"
        verify_info: dict[str, Any] = {
            "exists": verify_path.is_file(),
            "path": verify_path.relative_to(ROOT).as_posix() if verify_path.is_file() else "",
            "overall": "",
            "execution": "",
            "snapshot_fresh": False,
            "snapshot_error": "",
            "drift_files": [],
            "issues_summary": "",
            "unverified_summary": "",
            "unverified_items": [],
            "verdict_summary": "",
            "g1_checklist": [],
        }
        if verify_path.is_file():
            vtext = verify_path.read_text(encoding="utf-8", errors="replace")
            vkv = _parse_header_kv(vtext)
            verify_info["overall"] = vkv.get("Overall result", "")
            verify_info["execution"] = vkv.get("Verification execution", "")
            issues_sec = _extract_section(vtext, "3.") or "None."
            unver_sec = _extract_section(vtext, "4.") or "None."
            verify_info["issues_summary"] = issues_sec.splitlines()[0][:240]
            verify_info["unverified_summary"] = unver_sec.splitlines()[0][:240]
            verify_info["unverified_items"] = _parse_verify_bullets(unver_sec)
            verify_info["verdict_summary"] = (_extract_section(vtext, "5.") or "").strip()[:300]
            verify_info["g1_checklist"] = _parse_verify_g1_checklist(vtext)
            try:
                cur_snap = snapshot(active)
                check_snapshot(active, cur_snap)
                verify_info["snapshot_fresh"] = True
            except (OSError, ValueError, subprocess.CalledProcessError) as err:
                verify_info["snapshot_fresh"] = False
                verify_info["snapshot_error"] = str(err)

        files = _classify_working_tree_files(active, expected_files)
        if verify_info["exists"] and not verify_info["snapshot_fresh"]:
            verify_info["drift_files"] = [f["path"] for f in files if f["category"] == "code"][:20]

        baselines = parse_git_baselines(active) if parse_git_baselines is not None else []
        next_bl = next_baseline_id(active) if next_baseline_id is not None else "b1"

        ledger = _load_ledger_facts(active)
        last_failed = None
        for c in reversed(ledger["commands"]):
            if c.get("exit") not in (0, None):
                last_failed = c
                break

        view_state, stages, allowed_actions = _derive_view_state(
            iteration=active,
            index_status=kv.get("Status", "Planned"),
            waves=waves,
            blocking_decisions=blocking_cnt,
            verify_info=verify_info,
            tasks_done=tasks_done,
            tasks_total=tasks_total,
            delivered=delivered,
        )

        active_obj = {
            "id": active.name,
            "num": active.name[:3],
            "title": active.name[4:],
            "status": "Delivered" if delivered else kv.get("Status", "Planned"),
            "plan_mode": kv.get("Plan mode", "Full"),
            "branch": branch_meta.get("Branch", ""),
            "base_branch": branch_meta.get("Base branch", ""),
            "base_commit": branch_meta.get("Base commit", ""),
            "branch_guard_ok": guard_ok,
            "branch_guard_error": guard_err,
            "plan_view_exists": (active / "plan-view.html").is_file(),
            "plan_index_path": index_path.relative_to(ROOT).as_posix() if index_path.is_file() else "",
            "problem_summary": _extract_problem_summary(index_text),
            "stages": stages,
            "waves": waves,
            "tasks_summary": {"done": tasks_done, "total": tasks_total},
            "open_decisions": open_decisions,
            "blocking_decisions_count": blocking_cnt,
            "verify": verify_info,
            "baselines": baselines,
            "next_baseline_id": next_bl,
            "delivery": {
                "exists": (active / "delivery.md").is_file(),
                "delivered": delivered,
            },
            "trace": {
                "present": ledger["present"],
                "total_events": ledger["total_events"],
                "recent_commands": ledger["commands"][-6:],
                "last_failed_command": last_failed,
            },
            "files": files,
        }
    else:
        view_state, stages, allowed_actions = _derive_view_state(
            iteration=None,
            index_status="",
            waves=[],
            blocking_decisions=0,
            verify_info={"exists": False, "overall": "", "execution": "", "snapshot_fresh": False},
            tasks_done=0,
            tasks_total=0,
            delivered=False,
        )

    return {
        "schema_version": 1,
        "generated_at": _now_iso(),
        "repo": {
            "name": ROOT.name,
            "root": ROOT.as_posix(),
            "branch": branch,
            "head": _safe_short_sha(head),
            "is_protected_branch": _safe_is_protected(branch),
            "has_remote": bool(remotes),
            "upstream": up_ref or "",
        },
        "view_state": view_state,
        "stages": stages,
        "allowed_actions": allowed_actions,
        "active_iteration": active_obj,
        "history": history,
    }


def cmd_status(args: argparse.Namespace) -> int:
    try:
        payload = _collect_status_payload(args.iteration)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        if args.json:
            print(json.dumps({"ok": False, "error": str(err)}, ensure_ascii=False, indent=2))
        else:
            print(f"sdd_stage status failed: {err}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    repo = payload["repo"]
    active = payload["active_iteration"]
    print(f"Repo: {repo['name']} | Branch: {repo['branch'] or '(detached)'} @ {repo['head']} | State: {payload['view_state']}")
    if active:
        ts = active["tasks_summary"]
        print(
            f"Active: {active['id']} ({active['status']}) | Tasks: {ts['done']}/{ts['total']} | "
            f"Verify: {active['verify']['overall'] or 'Not run'} (fresh={active['verify']['snapshot_fresh']})"
        )
    else:
        print("Active: None")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: plan-approve
# ---------------------------------------------------------------------------

def _replace_section_status(text: str, heading_pattern: str, new_status: str, *, approver: str | None = None, date_str: str | None = None) -> str:
    m = re.search(heading_pattern, text, re.M)
    if not m:
        return text
    start = m.start()
    next_h = re.search(r"^##\s+", text[m.end():], re.M)
    end = (m.end() + next_h.start()) if next_h else len(text)
    section = text[start:end]
    section = re.sub(r"^(- Status:).*$", rf"\1 {new_status}", section, count=1, flags=re.M)
    if approver is not None:
        section = re.sub(r"^(- Approved by:).*$", rf"\1 {approver}", section, count=1, flags=re.M)
    if date_str is not None:
        section = re.sub(r"^(- Approval date:).*$", rf"\1 {date_str}", section, count=1, flags=re.M)
    return text[:start] + section + text[end:]


def cmd_plan_approve(args: argparse.Namespace) -> int:
    def fail(msg: str, extra: dict[str, Any] | None = None) -> int:
        if args.json:
            body = {"ok": False, "error": msg}
            if extra:
                body.update(extra)
            print(json.dumps(body, ensure_ascii=False, indent=2))
        else:
            print(f"sdd_stage plan-approve failed: {msg}", file=sys.stderr)
        return 2

    try:
        iteration = iteration_path(args.iteration)
    except ValueError as err:
        return fail(str(err))

    index_path = iteration / "plan-index.md"
    if not index_path.is_file():
        return fail("plan-index.md not found")

    index_text = index_path.read_text(encoding="utf-8")
    waves, open_decisions, _ = _parse_plan_waves_and_tasks(iteration)
    blocking = [d for d in open_decisions if d["blocking"]]
    if blocking:
        ids = ", ".join(d["id"] for d in blocking)
        return fail(
            f"Cannot approve while blocking Open Decisions remain unresolved: {ids}",
            {"blocking_decisions": blocking},
        )

    unlocked = [w for w in waves if not w["locked"]]
    locked_ids = [w["plan_id"] for w in waves if w["locked"]]

    if args.waves and not args.all:
        requested = [x.strip().upper() for x in args.waves.split(",") if x.strip()]
        by_id = {w["plan_id"].upper(): w for w in waves}
        selected: list[dict[str, Any]] = []
        for req_id in requested:
            if req_id not in by_id:
                return fail(f"Unknown Plan ID {req_id!r} for {iteration.name}")
            if by_id[req_id]["locked"]:
                return fail(f"Plan {req_id} is locked ({by_id[req_id]['status']}) and cannot be re-approved")
            selected.append(by_id[req_id])
    else:
        selected = unlocked

    if not selected:
        return fail("No unlocked Plans available to approve")

    approver = args.by or "User"
    date_str = datetime.now().astimezone().strftime("%Y-%m-%d")
    selected_ids = {w["plan_id"].upper() for w in selected}

    for w in selected:
        pfile = ROOT / w["file"]
        ptext = pfile.read_text(encoding="utf-8")
        ptext = _replace_section_status(ptext, r"^##\s+1\.\s+Metadata\b", "Approved")
        ptext = _replace_section_status(
            ptext,
            r"^##\s+(?:\d+\.\s+)?(?:Risks\s*&\s*)?Approval\b",
            "Approved",
            approver=approver,
            date_str=date_str,
        )
        # Handle ### Approval subsection inside ## 7. Risks & Approval
        ptext = re.sub(
            r"(^###\s+Approval\b.*?^- Status:).*$",
            r"\1 Approved",
            ptext,
            count=1,
            flags=re.M | re.S,
        )
        ptext = re.sub(
            r"(^###\s+Approval\b.*?^- Approved by:).*$",
            rf"\1 {approver}",
            ptext,
            count=1,
            flags=re.M | re.S,
        )
        ptext = re.sub(
            r"(^###\s+Approval\b.*?^- Approval date:).*$",
            rf"\1 {date_str}",
            ptext,
            count=1,
            flags=re.M | re.S,
        )
        pfile.write_text(ptext, encoding="utf-8")

    # Update plan-index.md metadata, Plan Catalog rows, and Approval section
    updated_index = _replace_section_status(index_text, r"^##\s+1\.\s+Metadata\b", "Approved")
    updated_index = _replace_section_status(
        updated_index,
        r"^##\s+\d+\.\s+Approval\b",
        "Approved",
        approver=approver,
        date_str=date_str,
    )

    def _update_catalog_row(match: re.Match[str]) -> str:
        pid = match.group(2).strip().upper()
        cur_st = match.group(4).strip()
        if pid in selected_ids and not cur_st.lower().startswith("baselined"):
            return f"{match.group(1)}{match.group(2)}{match.group(3)} Approved {match.group(5)}"
        return match.group(0)

    updated_index = re.sub(
        r"^(\|\s*[^|]+\|\s*)(P\d+)(\s*\|[^|]+\|[^|]+\|)\s*([^|]+?)\s*(\|.*)$",
        _update_catalog_row,
        updated_index,
        flags=re.M,
    )
    index_path.write_text(updated_index, encoding="utf-8")

    rendered_html = ""
    if not args.skip_render and RENDER_SCRIPT.is_file():
        res = _run([sys.executable, str(RENDER_SCRIPT), iteration.name])
        if res.returncode == 0:
            rendered_html = (iteration / "plan-view.html").relative_to(ROOT).as_posix()

    approved_ids = [w["plan_id"] for w in selected]
    if args.json:
        print(json.dumps({
            "ok": True,
            "iteration": iteration.name,
            "approved_plans": approved_ids,
            "locked_plans": locked_ids,
            "approved_by": approver,
            "approval_date": date_str,
            "rendered_html": rendered_html,
        }, ensure_ascii=False, indent=2))
        return 0

    print(f"plan-approve OK: {iteration.name} approved {', '.join(approved_ids)} ({date_str})")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: plan-open
# ---------------------------------------------------------------------------

def cmd_plan_open(args: argparse.Namespace) -> int:
    def fail(msg: str) -> int:
        if args.json:
            print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False, indent=2))
        else:
            print(f"sdd_stage plan-open failed: {msg}", file=sys.stderr)
        return 2

    try:
        iteration = iteration_path(args.iteration)
    except ValueError as err:
        return fail(str(err))

    html_path = iteration / "plan-view.html"
    if args.rerender or not html_path.is_file():
        if not RENDER_SCRIPT.is_file():
            return fail("render_plan_view.py not found")
        res = _run([sys.executable, str(RENDER_SCRIPT), iteration.name])
        if res.returncode != 0:
            return fail((res.stderr or res.stdout).strip())

    if not html_path.is_file():
        return fail("plan-view.html could not be generated")

    uri = html_path.resolve().as_uri()
    opened = False
    if not args.no_browser:
        opened = webbrowser.open(uri)
        if not opened and os.name == "nt" and hasattr(os, "startfile"):
            try:
                os.startfile(str(html_path.resolve()))
                opened = True
            except OSError:
                opened = False

    rel = html_path.relative_to(ROOT).as_posix()
    if args.json:
        print(json.dumps({
            "ok": True,
            "iteration": iteration.name,
            "path": rel,
            "uri": uri,
            "opened": opened,
        }, ensure_ascii=False, indent=2))
        return 0

    print(f"plan-open OK: {rel} ({'opened' if opened else 'ready'})")
    return 0


# ---------------------------------------------------------------------------
# Subcommand: deliver-exec
# ---------------------------------------------------------------------------

def _update_memory_context_entry(iteration_name: str, branch: str, summary: str) -> bool:
    """Update .memory/context.md per sdd-memory Delivery contract (bounded <= 8 entries)."""
    ctx_path = ROOT / ".memory/context.md"
    if not ctx_path.is_file():
        return False

    text = ctx_path.read_text(encoding="utf-8", errors="replace")
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    new_entry = (
        f"{today} — delivery: Delivered `{iteration_name}` on branch `{branch}` ({summary}); "
        f".sdd/{iteration_name}/delivery.md."
    )

    def replace_body(doc: str, heading: str, new_body: str) -> str:
        pat = re.compile(rf"(^##\s+{re.escape(heading)}\n)(.*?)(?=^##\s+|\Z)", re.M | re.S)
        if pat.search(doc):
            return pat.sub(lambda m: f"{m.group(1)}{new_body.strip()}\n\n", doc, count=1)
        return doc

    # Close Active Iteration if it references this iteration
    active_body = _extract_section(text, "Active Iteration")
    if iteration_name in active_body or iteration_name[:3] in active_body:
        text = replace_body(text, "Active Iteration", "None")

    next_body = _extract_section(text, "Next Action")
    if iteration_name in next_body or "deliver" in next_body.lower() or "baseline" in next_body.lower():
        text = replace_body(text, "Next Action", "None")

    # Prepend to Recent Activity and cap at 8 entries
    rec_body = _extract_section(text, "Recent Activity")
    existing_entries = [p.strip() for p in re.split(r"\n\s*\n", rec_body) if p.strip()]
    filtered = [e for e in existing_entries if f".sdd/{iteration_name}/delivery.md" not in e]
    combined = [new_entry, *filtered][:8]
    text = replace_body(text, "Recent Activity", "\n\n".join(combined))

    ctx_path.write_text(text.rstrip() + "\n", encoding="utf-8")
    return True


def _normalize_repo_rel_path(raw: str) -> str:
    p = raw.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    if not p or p.startswith("/") or ".." in Path(p).parts:
        raise ValueError(f"Invalid repository-relative path: {raw!r}")
    resolved = (ROOT / p).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as err:
        raise ValueError(f"Path escapes repository root: {raw!r}") from err
    return p


def cmd_deliver_exec(args: argparse.Namespace) -> int:
    def emit_err(msg: str, extra: dict[str, Any] | None = None, code: int = 2) -> int:
        if args.json:
            body: dict[str, Any] = {"ok": False, "error": msg}
            if extra:
                body.update(extra)
            print(json.dumps(body, ensure_ascii=False, indent=2))
        else:
            print(f"sdd_stage deliver-exec failed: {msg}", file=sys.stderr)
        return code

    if not args.files:
        return emit_err("Refusing empty --files list; pass explicit in-scope files to stage and commit")

    try:
        iteration = iteration_path(args.iteration)
        if check_branch_guard is not None:
            branch, _ = check_branch_guard(iteration)
        else:
            branch = _safe_current_branch()
            if _safe_is_protected(branch):
                raise ValueError(f"Protected branch {branch!r} cannot receive SDD delivery commits")
        if check_verify_passed is not None:
            current = check_verify_passed(iteration)
        else:
            current = snapshot(iteration)
            check_snapshot(iteration, current)
        explicit_files = [_normalize_repo_rel_path(f) for f in args.files]
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        return emit_err(str(err))

    # Build exact target file list (always include delivery.md; optionally include updated .memory/context.md)
    delivery_path = iteration / "delivery.md"
    ledger_path = iteration / "evidence-ledger.jsonl"
    rel_delivery = delivery_path.relative_to(ROOT).as_posix()
    rel_ledger = ledger_path.relative_to(ROOT).as_posix()
    target_files = list(dict.fromkeys(explicit_files))
    if rel_delivery not in target_files:
        target_files.append(rel_delivery)

    # Guard against unexpected pre-staged files outside explicit selection
    pre_staged = set(_git_lines("diff", "--cached", "--name-only"))
    allowed_pre = set(target_files) | ({".memory/context.md"} if not args.no_memory else set())
    unexpected_staged = sorted(pre_staged - allowed_pre)
    if unexpected_staged:
        return emit_err(
            "Unexpected pre-staged files exist outside --files selection; unstage them first: "
            + ", ".join(unexpected_staged),
            {"unexpected_staged": unexpected_staged},
        )

    # Verify all requested non-delivery files exist or are tracked deletions
    for rel in list(target_files):
        if rel == rel_delivery:
            continue
        abs_p = ROOT / rel
        if not abs_p.exists() and not abs_p.is_symlink():
            tracked = _run(["git", "ls-files", "--error-unmatch", "--", rel]).returncode == 0
            if not tracked:
                return emit_err(f"Selected file does not exist and is not tracked: {rel}")

    commit_type = args.type or "feat"
    summary_text = (args.summary or "").strip() or f"deliver {iteration.name}"

    ctx_path = ROOT / ".memory/context.md"
    orig_ctx_text = ctx_path.read_text(encoding="utf-8") if ctx_path.is_file() else None
    orig_delivery_text = delivery_path.read_text(encoding="utf-8") if delivery_path.is_file() else None
    newly_staged: list[str] = []

    def rollback_pre_commit() -> None:
        if newly_staged:
            _run(["git", "reset", "HEAD", "--", *sorted(set(newly_staged))])
        if orig_ctx_text is not None and ctx_path.is_file():
            ctx_path.write_text(orig_ctx_text, encoding="utf-8")
        if orig_delivery_text is not None:
            delivery_path.write_text(orig_delivery_text, encoding="utf-8")
        elif delivery_path.is_file():
            try:
                delivery_path.unlink()
            except OSError:
                pass

    def fail_atomic(msg: str, extra: dict[str, Any] | None = None, code: int = 2) -> int:
        rollback_pre_commit()
        return emit_err(msg, extra, code)

    # Update .memory/context.md per sdd-memory Delivery contract (excluded from code_snapshot digest)
    if not args.no_memory:
        if _update_memory_context_entry(iteration.name, branch, summary_text):
            if ".memory/context.md" not in target_files:
                target_files.append(".memory/context.md")

    # Stage explicit files (excluding delivery.md until generated)
    for rel in target_files:
        if rel == rel_delivery:
            continue
        abs_p = ROOT / rel
        if abs_p.exists() or abs_p.is_symlink():
            res = _run(["git", "add", "--", rel])
        else:
            res = _run(["git", "add", "-u", "--", rel])
        if res.returncode != 0:
            return fail_atomic(f"git add failed for {rel}: {(res.stderr or res.stdout).strip()}")
        if rel not in pre_staged:
            newly_staged.append(rel)

    # Generate delivery.md (and recompile evidence-ledger.jsonl) then stage both
    prep_ns = argparse.Namespace(
        iteration=iteration.name,
        type=commit_type,
        summary=summary_text,
        check_staged=False,
        quiet=True,
    )
    err_buf1 = io.StringIO()
    with contextlib.redirect_stderr(err_buf1):
        rc1 = cmd_deliver_prep(prep_ns)
    if rc1 != 0:
        detail = err_buf1.getvalue().strip() or "deliver-prep failed while generating delivery.md"
        return fail_atomic(detail)

    add_deliv = _run(["git", "add", "--", rel_delivery])
    if add_deliv.returncode != 0:
        return fail_atomic(f"git add failed for {rel_delivery}: {(add_deliv.stderr or add_deliv.stdout).strip()}")
    if rel_delivery not in pre_staged:
        newly_staged.append(rel_delivery)

    if rel_ledger in target_files and ledger_path.is_file():
        add_ledger = _run(["git", "add", "--", rel_ledger])
        if add_ledger.returncode != 0:
            return fail_atomic(f"git add failed for {rel_ledger}: {(add_ledger.stderr or add_ledger.stdout).strip()}")
        if rel_ledger not in pre_staged:
            newly_staged.append(rel_ledger)

    # Re-run deliver-prep with --check-staged so delivery.md Git Scope Snapshot accurately lists staged vs excluded
    prep_staged_ns = argparse.Namespace(
        iteration=iteration.name,
        type=commit_type,
        summary=summary_text,
        check_staged=True,
        quiet=True,
    )
    err_buf2 = io.StringIO()
    with contextlib.redirect_stderr(err_buf2):
        rc2 = cmd_deliver_prep(prep_staged_ns)
    if rc2 != 0:
        detail = err_buf2.getvalue().strip() or "deliver-prep --check-staged failed"
        return fail_atomic(detail)

    staged_final = sorted(set(_git_lines("diff", "--cached", "--name-only")))
    if not staged_final:
        return fail_atomic("No staged changes to commit after selecting --files")

    subject = f"sdd({iteration.name[:3]}): {commit_type} {summary_text}"
    body = "\n".join([
        f"Delivery commit for SDD Iteration {iteration.name}.",
        "",
        f"SDD-Iteration: {iteration.name}",
        f"SDD-Code-SHA256: {current['Snapshot code SHA256']}",
        f"SDD-Plan-SHA256: {current['Snapshot Plan SHA256']}",
    ])
    cres = _run(["git", "commit", "-m", subject, "-m", body])
    if cres.returncode != 0:
        return fail_atomic(f"git commit failed: {(cres.stderr or cres.stdout).strip()}")

    commit_sha = _safe_current_head()
    short_commit = _safe_short_sha(commit_sha)

    pushed = False
    push_output = ""
    push_error = ""
    should_push = bool(args.push and not args.commit_only)
    if should_push:
        pres = _run(["git", "push", "-u", "origin", branch])
        if pres.returncode == 0:
            pushed = True
            push_output = (pres.stdout or pres.stderr).strip()
        else:
            push_error = (pres.stderr or pres.stdout).strip()
            return emit_err(
                f"Committed {short_commit} locally, but git push failed: {push_error}",
                {
                    "committed": True,
                    "commit": commit_sha,
                    "short_commit": short_commit,
                    "subject": subject,
                    "branch": branch,
                    "staged_files": staged_final,
                    "pushed": False,
                    "push_error": push_error,
                },
                code=1,
            )

    payload = {
        "ok": True,
        "iteration": iteration.name,
        "branch": branch,
        "committed": True,
        "commit": commit_sha,
        "short_commit": short_commit,
        "subject": subject,
        "staged_files": staged_final,
        "pushed": pushed,
        "push_output": push_output,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    push_note = f", pushed to origin/{branch}" if pushed else ", local commit only"
    print(f"deliver-exec OK: {short_commit} ({subject}){push_note}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    st = sub.add_parser("status", help="Emit deterministic SDD status state machine snapshot")
    st.add_argument("--iteration", help="Optional exact Iteration name or unique 3-digit ID")
    st.add_argument("--json", action="store_true", help="Output structured JSON")
    st.set_defaults(func=cmd_status)

    pi = sub.add_parser("plan-init", help="Allocate Iteration dir and bind feature branch")
    pi.add_argument("slug", help="Short kebab-case slug or explicit <NNN-short-title>")
    pi.add_argument("--branch", help="Optional custom non-protected branch name")
    pi.add_argument("--json", action="store_true", help="Output structured JSON")
    pi.set_defaults(func=cmd_plan_init)

    pa = sub.add_parser("plan-approve", help="Deterministically approve unlocked wave(s) after blocking-decision check")
    pa.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    pa.add_argument("--waves", help="Comma-separated Plan IDs to approve (e.g. P01,P02)")
    pa.add_argument("--all", action="store_true", help="Approve all unlocked Plans (default when --waves is omitted)")
    pa.add_argument("--by", default="User", help="Approver label recorded in Plan files")
    pa.add_argument("--skip-render", action="store_true", help="Skip re-rendering plan-view.html")
    pa.add_argument("--json", action="store_true", help="Output structured JSON")
    pa.set_defaults(func=cmd_plan_approve)

    po = sub.add_parser("plan-open", help="Render if missing and open plan-view.html in default browser")
    po.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    po.add_argument("--rerender", action="store_true", help="Force re-render before opening")
    po.add_argument("--no-browser", action="store_true", help="Prepare HTML and print path/URI without launching browser")
    po.add_argument("--json", action="store_true", help="Output structured JSON")
    po.set_defaults(func=cmd_plan_open)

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

    de = sub.add_parser("deliver-exec", help="Stage explicit files, run delivery gate, commit, and optionally push")
    de.add_argument("iteration", help="Exact Iteration name or unique 3-digit ID")
    de.add_argument("--files", nargs="+", required=True, help="Explicit repo-relative files to stage and commit")
    de.add_argument("--type", choices=("feat", "fix", "docs"), default="feat")
    de.add_argument("--summary", default="")
    de.add_argument("--commit-only", action="store_true", help="Commit locally without pushing")
    de.add_argument("--push", action="store_true", help="Push branch to origin after local commit (no force)")
    de.add_argument("--no-memory", action="store_true", help="Skip automatic .memory/context.md delivery entry update")
    de.add_argument("--json", action="store_true", help="Output structured JSON")
    de.set_defaults(func=cmd_deliver_exec)

    return p


def main() -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
