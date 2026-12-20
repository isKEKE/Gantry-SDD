#!/usr/bin/env python3
"""Repo-local V1 SDD Atomic Trace harvester, compiler, and bounded query CLI.

Captures objective execution facts across Antigravity (AGY), Codex, and Pi on
SessionStart and Stop/agent_settled without adding per-tool latency:
- Local gitignored shards: .sdd/.trace/sessions/<session_id>.jsonl
- Working-tree watermark for deterministic external/manual edit detection
- Compiled tracked manifest: .sdd/<Iteration>/evidence-ledger.jsonl
- Token-bounded read CLI: summary, blame, timeline, query, show
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SDD_DIR = ROOT / ".sdd"
TRACE_DIR = SDD_DIR / ".trace"
SESSIONS_DIR = TRACE_DIR / "sessions"
CURSORS_FILE = TRACE_DIR / "cursors.json"
WATERMARK_FILE = TRACE_DIR / "watermark.json"
ITERATION_RE = re.compile(r"^\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
BRANCH_ITER_RE = re.compile(r"(\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*)")
MEMORY_FILES = {".memory/context.md", ".memory/project-map.md"}

# Credential-only redaction patterns (preserve real workspace/file paths intact).
SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?i)\b(Authorization\s*:\s*(?:Bearer|token|Basic)\s+)([^\s'\"\\,;]+)"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(?i)\b(x-(?:api-key|antigravity-csrf-token|auth-token)\s*:\s*)([^\s'\"\\,;]+)"),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|ACCESS_KEY|PRIVATE_KEY|AUTH_KEY))"
            r"(\s*[=:]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s;&|\"']+)"
        ),
        r"\1\2[REDACTED]",
    ),
    (
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"\b(?:github_pat|glpat|sk-proj|sk-ant|sk-live|sk-test|xox[baprs])-[A-Za-z0-9_-]{12,}\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"(https?://[^/\s:@]+:)([^/\s@]+)(@)"),
        r"\1[REDACTED]\3",
    ),
]

TEST_CMD_HINTS = (
    "pytest", "unittest", "vitest", "jest", "mocha", "ruff", "flake8", "mypy",
    "pyright", "tsc", "eslint", "cargo test", "cargo check", "cargo clippy",
    "cargo build", "npm test", "npm run", "pnpm ", "yarn ", "go test", "go vet",
    "code_snapshot.py", "baseline.py", "check_iteration_delivery.py",
    "check_repository.py", "render_plan_view.py", "calibrate_gate", "build.mjs",
    "vite build", "git commit", "git push", "git tag",
)

EDIT_TOOLS = {"write_file", "edit_file", "replace_file_content", "multi_replace_file_content", "apply_patch", "write", "edit"}
CMD_TOOLS = {"run_command", "bash", "shell", "exec_command", "shell_command"}
SUBAGENT_TOOLS = {"invoke_subagent", "swarm", "spawn_agent"}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    out = text
    for pattern, repl in SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def truncate_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    if max_chars < 40:
        return text[:max_chars]
    head = int(max_chars * 0.65)
    tail = max_chars - head - 20
    return f"{text[:head]}\n... [truncated] ...\n{text[-tail:]}" if tail > 0 else text[:max_chars]


def safe_slug(raw: str, max_len: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip())
    return (cleaned[:max_len] or "unknown").strip("._") or "unknown"


def unquote_arg(val: Any) -> str:
    if val is None:
        return ""
    if not isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            decoded = json.loads(s)
            if isinstance(decoded, str):
                return decoded
        except json.JSONDecodeError:
            pass
    return s


def normalize_repo_path(root: Path, raw_path: str) -> str:
    """Return repo-relative POSIX path, or '' if the path is outside the repository."""
    if not raw_path:
        return ""
    p_str = raw_path.strip().replace("\\", "/")
    root_res = root.resolve()
    root_posix = root_res.as_posix()
    if p_str.lower().startswith(root_posix.lower() + "/"):
        return p_str[len(root_posix) + 1 :]
    try:
        candidate = Path(raw_path)
        if candidate.is_absolute():
            resolved = candidate.resolve()
            if resolved.is_relative_to(root_res):
                return resolved.relative_to(root_res).as_posix()
            return ""
    except OSError:
        return ""
    return p_str.lstrip("./")


def git_run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def git_run_bytes(root: Path, *args: str) -> bytes | None:
    res = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    return res.stdout if res.returncode == 0 else None


def get_git_branch_and_head(root: Path) -> tuple[str, str]:
    br = git_run(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = br.stdout.strip() if br.returncode == 0 else ""
    hd = git_run(root, "rev-parse", "--verify", "HEAD")
    head = hd.stdout.strip() if hd.returncode == 0 else "UNBORN"
    return branch, head


def list_code_files(root: Path) -> list[str]:
    raw = git_run_bytes(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if raw is None:
        return []
    names = [os.fsdecode(part) for part in raw.split(b"\0") if part]
    return sorted(
        set(
            name
            for name in names
            if not name.startswith(".sdd/") and name not in MEMORY_FILES
        )
    )


def hash_file(path: Path) -> tuple[str, str]:
    """Return (mode, sha256_hex) matching code_snapshot.py semantics."""
    if path.is_symlink():
        data = os.fsencode(os.readlink(path))
        return "symlink", hashlib.sha256(data).hexdigest()
    if path.is_file():
        mode = "executable" if (path.stat().st_mode & 0o111) else "file"
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return mode, h.hexdigest()
    if not path.exists():
        return "missing", ""
    return "other", ""


def compute_code_state(root: Path) -> tuple[str, dict[str, str]]:
    """Compute exact code_snapshot.py-compatible code SHA256 plus per-file hashes."""
    names = list_code_files(root)
    overall = hashlib.sha256()
    per_file: dict[str, str] = {}
    for name in names:
        path = root / name
        if path.is_symlink():
            mode_b, content = b"symlink", os.fsencode(os.readlink(path))
            per_file[name] = hashlib.sha256(content).hexdigest()[:16]
        elif path.is_file():
            mode_b = b"executable" if path.stat().st_mode & 0o111 else b"file"
            content = path.read_bytes()
            per_file[name] = hashlib.sha256(content).hexdigest()[:16]
        elif not path.exists():
            mode_b, content = b"missing", b""
            per_file[name] = "missing"
        else:
            continue
        for part in (os.fsencode(name), mode_b, content):
            overall.update(len(part).to_bytes(8, "big"))
            overall.update(part)
    return overall.hexdigest(), per_file


def list_iterations(root: Path) -> list[Path]:
    sdd = root / ".sdd"
    if not sdd.is_dir():
        return []
    return sorted(p for p in sdd.iterdir() if p.is_dir() and ITERATION_RE.fullmatch(p.name))


def resolve_iteration(root: Path, identity: str) -> Path:
    matches = [
        p for p in list_iterations(root)
        if p.name == identity or p.name[:3] == identity
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one Iteration for {identity!r}; found {len(matches)}")
    return matches[0]


def detect_active_iteration(root: Path, branch: str = "", touched_paths: list[str] | None = None) -> str:
    iterations = {p.name for p in list_iterations(root)}
    # 1. Explicit paths edited under .sdd/<NNN-short-title>/
    for rel in touched_paths or []:
        m = re.match(r"^\.sdd/(\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*)/", rel)
        if m and m.group(1) in iterations:
            return m.group(1)
        if rel.startswith(".sdd/direct/"):
            return "direct"
    # 2. Bound feature branch name (e.g. feat/sdd-005-copilot-...)
    if branch:
        m = BRANCH_ITER_RE.search(branch)
        if m and m.group(1) in iterations:
            return m.group(1)
        m3 = re.search(r"sdd-(\d{3})\b", branch)
        if m3:
            cands = [name for name in iterations if name.startswith(m3.group(1) + "-")]
            if len(cands) == 1:
                return cands[0]
    # 3. Active Iteration heading in .memory/context.md
    ctx_path = root / ".memory/context.md"
    if ctx_path.is_file():
        txt = ctx_path.read_text(encoding="utf-8", errors="replace")
        sec = re.search(r"^## Active Iteration\s*\r?\n(.+?)(?:\r?\n## |\Z)", txt, re.M | re.S)
        if sec:
            body = sec.group(1).strip()
            if body.lower() != "none":
                for name in sorted(iterations):
                    if name in body:
                        return name
    return "unassigned"


def load_json_file(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    if not records:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(rec, ensure_ascii=False) + "\n" for rec in records)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, payload.encode("utf-8"))
    finally:
        os.close(fd)


def short_diffstat(root: Path, paths: list[str]) -> str:
    if not paths:
        return ""
    res = git_run(root, "diff", "--stat", "--", *paths[:20])
    if res.returncode == 0 and res.stdout.strip():
        lines = [line.strip() for line in res.stdout.strip().splitlines()]
        return lines[-1][:200]
    return f"{len(paths)} file(s) changed"


def reconcile_watermark(
    root: Path,
    *,
    reason: str,
    branch: str,
    head: str,
    iteration: str,
    known_agent_paths: set[str] | None = None,
    session_id: str = "_external",
) -> dict[str, Any] | None:
    """Compare working tree against last watermark. Emit external_edit or fs_delta if needed."""
    trace_dir = root / ".sdd/.trace"
    wm_path = trace_dir / "watermark.json"
    code_sha, cur_files = compute_code_state(root)
    prev = load_json_file(wm_path, None)
    event: dict[str, Any] | None = None

    if isinstance(prev, dict) and isinstance(prev.get("files"), dict):
        prev_files: dict[str, str] = prev["files"]
        added = sorted(set(cur_files) - set(prev_files))
        deleted = sorted(set(prev_files) - set(cur_files))
        modified = sorted(
            p for p in (set(cur_files) & set(prev_files))
            if cur_files[p] != prev_files[p]
        )
        changed_all = added + modified + deleted
        known = known_agent_paths or set()
        unexplained = [p for p in changed_all if p not in known]

        if unexplained and reason == "session_start":
            event = {
                "ts": utc_now(),
                "window_start": prev.get("updated_at", ""),
                "host": "watermark",
                "session_id": "_external",
                "branch": branch,
                "head": head[:12] if head != "UNBORN" else "UNBORN",
                "iteration": iteration,
                "op": "external_edit",
                "files": unexplained[:50],
                "added": [p for p in added if p in unexplained][:20],
                "modified": [p for p in modified if p in unexplained][:20],
                "deleted": [p for p in deleted if p in unexplained][:20],
                "diffstat": short_diffstat(root, unexplained),
                "code_sha256": code_sha,
                "summary": (
                    f"External/manual workspace delta ({len(unexplained)} file(s): "
                    f"{', '.join(unexplained[:5])}{'...' if len(unexplained) > 5 else ''})"
                ),
            }
            append_jsonl(trace_dir / "sessions/_external.jsonl", [event])
        elif unexplained and reason == "stop":
            # Shell command or build step mutated files during an agent turn.
            event = {
                "ts": utc_now(),
                "host": "watermark",
                "session_id": session_id,
                "branch": branch,
                "head": head[:12] if head != "UNBORN" else "UNBORN",
                "iteration": iteration,
                "op": "fs_delta",
                "files": unexplained[:50],
                "diffstat": short_diffstat(root, unexplained),
                "code_sha256": code_sha,
                "summary": (
                    f"Turn filesystem delta ({len(unexplained)} file(s): "
                    f"{', '.join(unexplained[:5])}{'...' if len(unexplained) > 5 else ''})"
                ),
            }
            shard = trace_dir / "sessions" / f"{safe_slug(session_id)}.jsonl"
            append_jsonl(shard, [event])

    save_json_atomic(
        wm_path,
        {
            "updated_at": utc_now(),
            "branch": branch,
            "head": head,
            "code_sha256": code_sha,
            "files": cur_files,
        },
    )
    return event


def extract_exit_code(output_text: str) -> int | None:
    if not output_text:
        return None
    for pat in (
        r"Command exited with code (-?\d+)",
        r"exit(?:ed with)? (?:status|code)\s*[:=]?\s*(-?\d+)",
        r'"exit_code"\s*:\s*(-?\d+)',
    ):
        m = re.search(pat, output_text, re.I)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
    return None


def summarize_cmd_output(output_text: str, max_chars: int = 200) -> str:
    if not output_text:
        return ""
    cleaned = redact_secrets(output_text)
    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    # Skip boilerplate command status headers when choosing summary lines.
    filtered = [
        ln for ln in lines
        if not ln.startswith(("Command exited with code", "Command output:", "Tool is running", "Created At:", "Completed At:", "Duration:"))
    ]
    chosen = filtered if filtered else lines
    if not chosen:
        return ""
    if len(chosen) <= 3:
        joined = " | ".join(chosen)
    else:
        joined = f"{chosen[0]} | ... | {chosen[-2]} | {chosen[-1]}"
    return truncate_text(joined, max_chars)


def is_self_trace_command(cmd: str) -> bool:
    """Return True if a command only invokes sdd_trace.py plumbing without real repo checks."""
    low = cmd.lower()
    if "sdd_trace.py" not in low:
        return False
    return not any(hint in low for hint in TEST_CMD_HINTS)


def compact_command_display(cmd: str, max_chars: int = 240) -> str:
    """Keep real commands readable while collapsing multi-line inline probe scripts."""
    redacted = redact_secrets(cmd).strip()
    if not redacted:
        return ""
    if "\n" in redacted or "\r" in redacted:
        lines = [ln.strip() for ln in redacted.splitlines() if ln.strip()]
        if len(lines) > 1:
            first = lines[0]
            if first in ("@'", '@"', "python - <<'EOF'", "python - <<EOF") and len(lines) > 1:
                first = f"{first} {lines[1]}"
            # Keep trailing interpreter hint if present (e.g. "'@ | python -")
            tail_hint = lines[-1] if len(lines[-1]) <= 40 and ("python" in lines[-1].lower() or "node" in lines[-1].lower()) else ""
            suffix = f" ... [{len(lines)} lines{', ' + tail_hint if tail_hint else ''}]"
            return truncate_text(first, max(60, max_chars - len(suffix))) + suffix
    return truncate_text(redacted, max_chars)


def is_interesting_command(cmd: str) -> bool:
    if is_self_trace_command(cmd):
        return False
    low = cmd.lower()
    return any(hint in low for hint in TEST_CMD_HINTS)


def _trim_inflight_trailing_turn(raw_bytes: bytes) -> bytes:
    """Trim an unfinished trailing PLANNER_RESPONSE (mid-turn live harvest safety)."""
    lines_with_pos: list[tuple[int, int, bytes]] = []
    pos = 0
    for part in raw_bytes.splitlines(keepends=True):
        end = pos + len(part)
        if part.strip():
            lines_with_pos.append((pos, end, part))
        pos = end
    if not lines_with_pos:
        return raw_bytes

    # Find the last PLANNER_RESPONSE in the chunk and check whether its sync tool calls finished.
    last_pr_idx = -1
    for idx in range(len(lines_with_pos) - 1, -1, -1):
        try:
            obj = json.loads(lines_with_pos[idx][2].decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("type") == "PLANNER_RESPONSE":
            last_pr_idx = idx
            break
    if last_pr_idx == -1:
        return raw_bytes

    try:
        pr_obj = json.loads(lines_with_pos[last_pr_idx][2].decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return raw_bytes
    tcs = pr_obj.get("tool_calls") or []
    expected_results = sum(
        1 for tc in tcs
        if isinstance(tc, dict) and str(tc.get("name") or "").lower() not in ("update_focus", "update_steps")
    )
    if expected_results <= 0:
        return raw_bytes
    generic_after = 0
    for idx in range(last_pr_idx + 1, len(lines_with_pos)):
        try:
            obj = json.loads(lines_with_pos[idx][2].decode("utf-8", errors="replace"))
            if isinstance(obj, dict) and obj.get("type") == "GENERIC":
                generic_after += 1
        except json.JSONDecodeError:
            continue
    if generic_after < expected_results:
        return raw_bytes[: lines_with_pos[last_pr_idx][0]]
    return raw_bytes


def parse_transcript_delta(
    root: Path,
    *,
    host: str,
    session_id: str,
    transcript_path: Path,
    offset: int,
    branch: str,
    head: str,
    code_sha: str,
    default_iteration: str,
    session_links: dict[str, str],
    bg_tasks: dict[str, dict[str, Any]] | None = None,
    skip_trailing_inflight: bool = False,
) -> tuple[int, list[dict[str, Any]], set[str]]:
    """Incrementally parse AGY or Codex JSONL transcript from byte offset."""
    if not transcript_path.is_file():
        return offset, [], set()
    file_size = transcript_path.stat().st_size
    if file_size < offset:
        offset = 0
    if file_size == offset:
        return offset, [], set()

    with transcript_path.open("rb") as fh:
        fh.seek(offset)
        raw_bytes = fh.read()

    # Only advance cursor through complete newline-terminated lines.
    last_nl = raw_bytes.rfind(b"\n")
    if last_nl == -1:
        return offset, [], set()
    slice_bytes = raw_bytes[: last_nl + 1]
    if skip_trailing_inflight:
        slice_bytes = _trim_inflight_trailing_turn(slice_bytes)
        if not slice_bytes:
            return offset, [], set()
    new_offset = offset + len(slice_bytes)
    chunk_text = slice_bytes.decode("utf-8", errors="replace")

    records: list[dict[str, Any]] = []
    touched_paths: set[str] = set()
    pending_cmds: list[dict[str, Any]] = []
    pending_spawns: list[dict[str, Any]] = []
    in_chunk_bg: dict[str, dict[str, Any]] = {}
    persisted_bg = bg_tasks if bg_tasks is not None else {}

    llm_calls = 0
    tool_calls_total = 0
    in_tok = cache_tok = out_tok = 0
    model_seen = ""

    for raw_line in chunk_text.splitlines():
        if not raw_line.strip():
            continue
        try:
            obj = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue

        step_type = str(obj.get("type") or obj.get("event") or "")
        ts = str(obj.get("created_at") or obj.get("timestamp") or utc_now())
        step_idx = obj.get("step_index")

        # --- Antigravity transcript format ---
        if step_type == "CHECKPOINT":
            pending_cmds.clear()
            pending_spawns.clear()
            records.append({
                "ts": ts,
                "host": host,
                "session_id": session_id,
                "step_idx": step_idx,
                "branch": branch,
                "head": head[:12] if head != "UNBORN" else "UNBORN",
                "iteration": default_iteration,
                "op": "checkpoint",
                "summary": f"Context compaction checkpoint at step {step_idx}",
            })
            continue

        if step_type == "SYSTEM_MESSAGE":
            content = str(obj.get("content") or "")
            bg_m = re.search(r'Task id\s+"([^"]+)"\s+finished with result:', content)
            if bg_m:
                tid = bg_m.group(1)
                ec = extract_exit_code(content)
                out_sum = summarize_cmd_output(content)
                if tid in in_chunk_bg:
                    rec = in_chunk_bg[tid]
                    rec["exit_code"] = ec
                    rec["output_summary"] = out_sum
                    status_tag = f"exit={ec}" if ec is not None else "done"
                    rec["summary"] = f"[{status_tag}] {truncate_text(rec['command'], 110)}"
                    persisted_bg.pop(tid, None)
                elif tid in persisted_bg:
                    meta = persisted_bg.pop(tid)
                    status_tag = f"exit={ec}" if ec is not None else "done"
                    cmd_str = str(meta.get("command") or "")
                    records.append({
                        "ts": str(meta.get("ts") or ts),
                        "host": host,
                        "session_id": session_id,
                        "step_idx": meta.get("step_idx"),
                        "branch": str(meta.get("branch") or branch),
                        "head": str(meta.get("head") or (head[:12] if head != "UNBORN" else "UNBORN")),
                        "iteration": str(meta.get("iteration") or default_iteration),
                        "op": "cmd",
                        "tool": str(meta.get("tool") or "run_command"),
                        "command": cmd_str,
                        "important": bool(meta.get("important")),
                        "exit_code": ec,
                        "output_summary": out_sum,
                        "code_sha256": str(meta.get("code_sha256") or code_sha),
                        "dedup_key": str(meta.get("dedup_key") or ""),
                        "summary": f"[{status_tag}] {truncate_text(cmd_str, 110)}",
                    })
            continue

        if step_type == "PLANNER_RESPONSE":
            # All synchronous tool responses from the prior PLANNER_RESPONSE precede the next one;
            # clearing queues prevents any unmatched/background tool from shifting subsequent turns.
            pending_cmds.clear()
            pending_spawns.clear()
            llm_calls += 1
            in_tok += int(obj.get("input_tokens") or 0)
            cache_tok += int(obj.get("cache_read_tokens") or 0)
            out_tok += int(obj.get("output_tokens") or 0)
            if obj.get("model"):
                model_seen = str(obj["model"])
            tcs = obj.get("tool_calls") or []
            tool_calls_total += len(tcs)
            for tc in tcs:
                if not isinstance(tc, dict):
                    continue
                nm = str(tc.get("name") or "").lower()
                args = tc.get("args") or tc.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"raw": args}
                if not isinstance(args, dict):
                    args = {}

                if nm in EDIT_TOOLS:
                    raw_p = unquote_arg(args.get("Path") or args.get("path") or args.get("TargetFile") or "")
                    rel = normalize_repo_path(root, raw_p)
                    if not rel:
                        continue
                    touched_paths.add(rel)
                    f_sha = ""
                    target_path = root / rel
                    if target_path.is_file():
                        _, f_sha = hash_file(target_path)
                    iter_tag = detect_active_iteration(root, branch, [rel])
                    if iter_tag == "unassigned":
                        iter_tag = default_iteration
                    records.append({
                        "ts": ts,
                        "host": host,
                        "session_id": session_id,
                        "step_idx": step_idx,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": iter_tag,
                        "op": "file_mut",
                        "tool": nm,
                        "path": rel,
                        "file_sha256": f_sha[:16] if f_sha else "",
                        "summary": f"{nm} {rel}",
                    })
                elif nm in CMD_TOOLS:
                    raw_cmd = unquote_arg(
                        args.get("CommandLine") or args.get("command") or args.get("cmd") or ""
                    )
                    redacted_cmd = redact_secrets(raw_cmd).strip()
                    if not redacted_cmd:
                        continue
                    compact_cmd = compact_command_display(redacted_cmd, max_chars=240)
                    cmd_rec = {
                        "ts": ts,
                        "host": host,
                        "session_id": session_id,
                        "step_idx": step_idx,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": default_iteration,
                        "op": "cmd",
                        "tool": nm,
                        "command": compact_cmd,
                        "important": is_interesting_command(redacted_cmd),
                        "self_trace": is_self_trace_command(redacted_cmd),
                        "exit_code": None,
                        "output_summary": "",
                        "code_sha256": code_sha,
                        "summary": truncate_text(compact_cmd, 120),
                    }
                    pending_cmds.append(cmd_rec)
                    if not cmd_rec["self_trace"]:
                        records.append(cmd_rec)
                elif nm in SUBAGENT_TOOLS:
                    role = unquote_arg(args.get("Role") or args.get("name") or args.get("TypeName") or "subagent")
                    spawn_rec = {
                        "ts": ts,
                        "host": host,
                        "session_id": session_id,
                        "step_idx": step_idx,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": default_iteration,
                        "op": "subagent_spawn",
                        "role": role[:80],
                        "child_session_id": "",
                        "summary": f"spawn {role[:60]}",
                    }
                    pending_spawns.append(spawn_rec)
                    records.append(spawn_rec)
            continue

        if step_type == "GENERIC":
            content = str(obj.get("content") or "")
            if pending_cmds and "Tool is running as a background task" in content:
                rec = pending_cmds.pop(0)
                m_tid = re.search(r"task id:\s*([^\s\r\n\"']+)", content, re.I)
                tid = m_tid.group(1) if m_tid else ""
                rec["summary"] = f"[bg] {truncate_text(rec['command'], 110)}"
                if tid:
                    rec["background_task_id"] = tid
                    in_chunk_bg[tid] = rec
                    if not rec.get("self_trace"):
                        persisted_bg[tid] = {
                            "ts": rec["ts"],
                            "step_idx": rec.get("step_idx"),
                            "branch": rec["branch"],
                            "head": rec["head"],
                            "iteration": rec["iteration"],
                            "tool": rec["tool"],
                            "command": rec["command"],
                            "important": rec["important"],
                            "code_sha256": rec["code_sha256"],
                            "dedup_key": event_dedup_key(rec),
                        }
            elif pending_cmds and ("Command exited with code" in content or "Command output:" in content):
                rec = pending_cmds.pop(0)
                ec = extract_exit_code(content)
                rec["exit_code"] = ec
                rec["output_summary"] = summarize_cmd_output(content)
                status_tag = f"exit={ec}" if ec is not None else "done"
                rec["summary"] = f"[{status_tag}] {truncate_text(rec['command'], 110)}"
            elif pending_spawns:
                m_cid = re.search(
                    r"(?:conversationId|conversation_id|session_id)[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9_-]{6,64})",
                    content,
                    re.I,
                )
                if m_cid:
                    child_id = m_cid.group(1)
                    srec = pending_spawns.pop(0)
                    srec["child_session_id"] = child_id
                    srec["summary"] = f"spawn {srec['role']} -> {child_id[:8]}"
                    session_links[child_id] = session_id
            continue

        # --- Codex / generic JSONL transcript format ---
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else obj
        ptype = str(payload.get("type") or "")
        if ptype in ("function_call", "tool_use"):
            nm = str(payload.get("name") or "").lower()
            raw_args = payload.get("arguments") or payload.get("input") or {}
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    raw_args = {"command": raw_args}
            if not isinstance(raw_args, dict):
                raw_args = {}
            tool_calls_total += 1
            if nm in EDIT_TOOLS:
                raw_p = unquote_arg(raw_args.get("path") or raw_args.get("file_path") or "")
                rel = normalize_repo_path(root, raw_p)
                if rel:
                    touched_paths.add(rel)
                    records.append({
                        "ts": ts,
                        "host": host,
                        "session_id": session_id,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": detect_active_iteration(root, branch, [rel]) or default_iteration,
                        "op": "file_mut",
                        "tool": nm,
                        "path": rel,
                        "summary": f"{nm} {rel}",
                    })
            elif nm in CMD_TOOLS:
                raw_cmd = unquote_arg(raw_args.get("command") or raw_args.get("cmd") or "")
                redacted = redact_secrets(raw_cmd).strip()
                if redacted:
                    compact_cmd = compact_command_display(redacted, max_chars=240)
                    cmd_rec = {
                        "ts": ts,
                        "host": host,
                        "session_id": session_id,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": default_iteration,
                        "op": "cmd",
                        "tool": nm,
                        "command": compact_cmd,
                        "important": is_interesting_command(redacted),
                        "self_trace": is_self_trace_command(redacted),
                        "exit_code": None,
                        "output_summary": "",
                        "code_sha256": code_sha,
                        "summary": truncate_text(compact_cmd, 120),
                    }
                    pending_cmds.append(cmd_rec)
                    if not cmd_rec["self_trace"]:
                        records.append(cmd_rec)
        elif ptype in ("function_call_output", "tool_result") and pending_cmds:
            out_txt = str(payload.get("output") or payload.get("content") or "")
            rec = pending_cmds.pop(0)
            ec = extract_exit_code(out_txt)
            rec["exit_code"] = ec
            rec["output_summary"] = summarize_cmd_output(out_txt)
            status_tag = f"exit={ec}" if ec is not None else "done"
            rec["summary"] = f"[{status_tag}] {truncate_text(rec['command'], 110)}"
        elif ptype == "token_count":
            info = payload.get("info") if isinstance(payload.get("info"), dict) else payload
            usage = info.get("last_token_usage") if isinstance(info.get("last_token_usage"), dict) else info
            if isinstance(usage, dict):
                llm_calls += 1
                in_tok += int(usage.get("input_tokens") or 0)
                cache_tok += int(usage.get("cached_input_tokens") or usage.get("cache_read_tokens") or 0)
                out_tok += int(usage.get("output_tokens") or 0)

    if llm_calls or tool_calls_total or in_tok or out_tok:
        records.append({
            "ts": utc_now(),
            "host": host,
            "session_id": session_id,
            "branch": branch,
            "head": head[:12] if head != "UNBORN" else "UNBORN",
            "iteration": default_iteration,
            "op": "turn_usage",
            "model": model_seen,
            "llm_calls": llm_calls,
            "tool_calls": tool_calls_total,
            "input_tokens": in_tok,
            "cache_read_tokens": cache_tok,
            "output_tokens": out_tok,
            "summary": f"turn usage: {llm_calls} calls, {in_tok} in, {cache_tok} cache, {out_tok} out",
        })

    return new_offset, records, touched_paths


def sweep_unharvested_sessions(
    root: Path,
    cursors: dict[str, Any],
    branch: str,
    head: str,
    code_sha: str,
    *,
    skip_trailing_inflight: bool = False,
) -> int:
    """Crash recovery / mid-turn live sweep: harvest unconsumed tails from registered transcripts."""
    sessions_meta: dict[str, Any] = cursors.setdefault("sessions", {})
    session_links: dict[str, str] = cursors.setdefault("links", {})
    bg_tasks: dict[str, dict[str, Any]] = cursors.setdefault("bg_tasks", {})
    total_new = 0
    for sid, meta in list(sessions_meta.items()):
        if not isinstance(meta, dict):
            continue
        tpath_str = meta.get("transcript_path")
        if not tpath_str:
            continue
        tpath = Path(tpath_str)
        if not tpath.is_file():
            continue
        off = int(meta.get("offset") or 0)
        if tpath.stat().st_size <= off:
            continue
        host = str(meta.get("host") or "unknown")
        iter_name = detect_active_iteration(root, branch)
        new_off, recs, _ = parse_transcript_delta(
            root,
            host=host,
            session_id=sid,
            transcript_path=tpath,
            offset=off,
            branch=branch,
            head=head,
            code_sha=code_sha,
            default_iteration=iter_name,
            session_links=session_links,
            bg_tasks=bg_tasks,
            skip_trailing_inflight=skip_trailing_inflight,
        )
        if recs:
            append_jsonl(root / ".sdd/.trace/sessions" / f"{safe_slug(sid)}.jsonl", recs)
            total_new += len(recs)
        meta["offset"] = new_off
        meta["updated_at"] = utc_now()
    return total_new


def live_harvest_active_sessions(root: Path) -> int:
    """Mid-turn live harvest so compile/summary/query immediately see just-finished commands."""
    cursors_path = root / ".sdd/.trace/cursors.json"
    cursors_existed = cursors_path.is_file()
    cursors = load_json_file(cursors_path, {"sessions": {}, "links": {}, "bg_tasks": {}})
    sessions_meta: dict[str, Any] = cursors.setdefault("sessions", {})

    active_cid = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    active_proj = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    override_tp = os.environ.get("SDD_TRACE_TRANSCRIPT", "").strip()
    repo_proj = str(cursors.get("project_id") or "").strip()

    # Auto-register only via explicit override OR strict AGY project_id match (prevents cross-repo bleed).
    if override_tp and Path(override_tp).is_file():
        sid = active_cid or "agy-live"
        sessions_meta.setdefault(sid, {"host": "agy", "transcript_path": override_tp, "offset": 0})
        sessions_meta[sid]["transcript_path"] = override_tp
    elif active_cid and active_cid not in sessions_meta and active_proj and repo_proj and active_proj == repo_proj:
        app_dir = Path(os.environ.get("ANTIGRAVITY_APP_DATA_DIR") or (Path.home() / ".gemini/antigravity"))
        brain_logs = app_dir / "brain" / active_cid / ".system_generated/logs"
        for fname in ("transcript_full.jsonl", "transcript.jsonl"):
            cand = brain_logs / fname
            if cand.is_file():
                sessions_meta[active_cid] = {
                    "host": "agy",
                    "transcript_path": str(cand),
                    "offset": 0,
                    "updated_at": utc_now(),
                }
                break

    if not sessions_meta:
        return 0
    branch, head = get_git_branch_and_head(root)
    code_sha, _ = compute_code_state(root)
    swept = sweep_unharvested_sessions(
        root, cursors, branch, head, code_sha, skip_trailing_inflight=True
    )
    if swept > 0 or cursors_existed:
        save_json_atomic(cursors_path, cursors)
    return swept


def harvest_event(root: Path, *, host: str, phase: str, event: dict[str, Any]) -> dict[str, Any]:
    """Handle SessionStart or Stop harvest for AGY, Codex, or Pi."""
    trace_dir = root / ".sdd/.trace"
    cursors_path = trace_dir / "cursors.json"
    cursors = load_json_file(cursors_path, {"sessions": {}, "links": {}, "bg_tasks": {}})
    sessions_meta: dict[str, Any] = cursors.setdefault("sessions", {})
    session_links: dict[str, str] = cursors.setdefault("links", {})
    bg_tasks: dict[str, dict[str, Any]] = cursors.setdefault("bg_tasks", {})
    if host == "agy":
        env_proj = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
        if env_proj and event.get("workspacePaths"):
            # Bind project_id strictly when AGY confirms this repo is an active workspace for the hook.
            root_norm = root.resolve().as_posix().lower()
            ws_list = [Path(str(w)).resolve().as_posix().lower() for w in (event.get("workspacePaths") or []) if w]
            if any(root_norm == w or root_norm.startswith(w + "/") for w in ws_list):
                cursors["project_id"] = env_proj

    branch, head = get_git_branch_and_head(root)
    code_sha, _ = compute_code_state(root)

    sid = str(
        event.get("conversationId")
        or event.get("session_id")
        or event.get("sessionId")
        or f"{host}-anon"
    )
    tpath_str = str(event.get("transcriptPath") or event.get("transcript_path") or "").strip()
    active_iter = detect_active_iteration(root, branch)

    if phase == "session_start":
        swept = sweep_unharvested_sessions(root, cursors, branch, head, code_sha)
        ext_ev = reconcile_watermark(
            root,
            reason="session_start",
            branch=branch,
            head=head,
            iteration=active_iter,
        )
        if tpath_str:
            sessions_meta.setdefault(sid, {"host": host, "transcript_path": tpath_str, "offset": 0})
            sessions_meta[sid]["transcript_path"] = tpath_str
            sessions_meta[sid]["host"] = host
            sessions_meta[sid]["updated_at"] = utc_now()
        save_json_atomic(cursors_path, cursors)
        return {
            "swept_events": swept,
            "external_edit": ext_ev,
            "branch": branch,
            "head": head,
            "code_sha": code_sha,
            "active_iter": active_iter,
        }

    # phase == "stop"
    touched_paths: set[str] = set()
    new_records: list[dict[str, Any]] = []

    # Pi in-process tool buffer (optional direct records passed on stdin)
    pi_events = event.get("events")
    if isinstance(pi_events, list):
        for raw_ev in pi_events:
            if not isinstance(raw_ev, dict):
                continue
            op = str(raw_ev.get("op") or "")
            if op == "file_mut":
                rel = normalize_repo_path(root, str(raw_ev.get("path") or ""))
                if rel:
                    touched_paths.add(rel)
                    f_sha = ""
                    if (root / rel).is_file():
                        _, f_sha = hash_file(root / rel)
                    new_records.append({
                        "ts": str(raw_ev.get("ts") or utc_now()),
                        "host": host,
                        "session_id": sid,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": detect_active_iteration(root, branch, [rel]) or active_iter,
                        "op": "file_mut",
                        "tool": str(raw_ev.get("tool") or "edit"),
                        "path": rel,
                        "file_sha256": f_sha[:16] if f_sha else "",
                        "summary": f"{raw_ev.get('tool', 'edit')} {rel}",
                    })
            elif op == "cmd":
                cmd = redact_secrets(str(raw_ev.get("command") or "")).strip()
                if cmd and not is_self_trace_command(cmd):
                    compact_cmd = compact_command_display(cmd, max_chars=240)
                    ec = raw_ev.get("exit_code")
                    out_sum = summarize_cmd_output(str(raw_ev.get("output") or ""))
                    new_records.append({
                        "ts": str(raw_ev.get("ts") or utc_now()),
                        "host": host,
                        "session_id": sid,
                        "branch": branch,
                        "head": head[:12] if head != "UNBORN" else "UNBORN",
                        "iteration": active_iter,
                        "op": "cmd",
                        "tool": str(raw_ev.get("tool") or "bash"),
                        "command": compact_cmd,
                        "important": is_interesting_command(cmd),
                        "exit_code": ec,
                        "output_summary": out_sum,
                        "code_sha256": code_sha,
                        "summary": f"[exit={ec}] {truncate_text(compact_cmd, 110)}" if ec is not None else truncate_text(compact_cmd, 120),
                    })

    if tpath_str:
        meta = sessions_meta.setdefault(sid, {"host": host, "transcript_path": tpath_str, "offset": 0})
        off = int(meta.get("offset") or 0)
        new_off, parsed_recs, parsed_paths = parse_transcript_delta(
            root,
            host=host,
            session_id=sid,
            transcript_path=Path(tpath_str),
            offset=off,
            branch=branch,
            head=head,
            code_sha=code_sha,
            default_iteration=active_iter,
            session_links=session_links,
            bg_tasks=bg_tasks,
        )
        new_records.extend(parsed_recs)
        touched_paths.update(parsed_paths)
        meta["offset"] = new_off
        meta["transcript_path"] = tpath_str
        meta["host"] = host
        meta["updated_at"] = utc_now()

    if new_records:
        append_jsonl(trace_dir / "sessions" / f"{safe_slug(sid)}.jsonl", new_records)

    delta_ev = reconcile_watermark(
        root,
        reason="stop",
        branch=branch,
        head=head,
        iteration=detect_active_iteration(root, branch, sorted(touched_paths)) if touched_paths else active_iter,
        known_agent_paths=touched_paths,
        session_id=sid,
    )
    save_json_atomic(cursors_path, cursors)
    return {
        "harvested_events": len(new_records),
        "fs_delta": delta_ev,
        "branch": branch,
        "head": head,
        "code_sha": code_sha,
        "active_iter": active_iter,
    }


# ---------------------------------------------------------------------------
# Event loading, ledger compilation, and bounded read-path queries
# ---------------------------------------------------------------------------

def load_jsonl_safe(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except json.JSONDecodeError:
            continue
    return out


def event_dedup_key(ev: dict[str, Any]) -> str:
    core = {
        "ts": ev.get("ts", ""),
        "session_id": ev.get("session_id", ""),
        "step_idx": ev.get("step_idx"),
        "op": ev.get("op", ""),
        "path": ev.get("path", ""),
        "command": ev.get("command", ""),
        "files": ev.get("files", []),
    }
    return hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def load_all_events(root: Path, iteration_filter: str | None = None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Load merged events from compiled ledger(s) + local raw trace shards."""
    cursors = load_json_file(root / ".sdd/.trace/cursors.json", {"sessions": {}, "links": {}, "bg_tasks": {}})
    links: dict[str, str] = cursors.get("links", {}) if isinstance(cursors, dict) else {}

    by_key: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def canonical_key(ev: dict[str, Any]) -> str:
        if ev.get("op") == "file_mut" and ev.get("path"):
            return file_mut_group_key(str(ev.get("session_id") or "unknown"), str(ev["path"]))
        return str(ev.get("dedup_key") or event_dedup_key(ev))

    # 1. Load compiled evidence-ledger.jsonl first (preserves stable ev:<NNN>#NNN IDs).
    iter_dirs = [resolve_iteration(root, iteration_filter)] if iteration_filter else list_iterations(root)
    target_names = {p.name for p in iter_dirs}
    for idir in iter_dirs:
        ledger = idir / "evidence-ledger.jsonl"
        for ev in load_jsonl_safe(ledger):
            key = canonical_key(ev)
            if key not in by_key:
                by_key[key] = ev
                order.append(key)

    # 2. Merge live uncompiled shards from .sdd/.trace/sessions/*.jsonl
    sdir = root / ".sdd/.trace/sessions"
    if sdir.is_dir():
        for shard in sorted(sdir.glob("*.jsonl")):
            for ev in load_jsonl_safe(shard):
                ev_iter = str(ev.get("iteration") or "unassigned")
                if iteration_filter and ev_iter not in target_names:
                    continue
                if ev.get("op") == "cmd" and (ev.get("self_trace") or is_self_trace_command(str(ev.get("command") or ""))):
                    continue
                if ev.get("session_id") in links and not ev.get("parent_session_id"):
                    ev = dict(ev)
                    ev["parent_session_id"] = links[ev["session_id"]]
                key = canonical_key(ev)
                if key not in by_key:
                    ev = dict(ev)
                    ev.setdefault("ev_id", f"raw:{key[:8]}")
                    ev["dedup_key"] = key
                    by_key[key] = ev
                    order.append(key)
                else:
                    existing_rec = by_key[key]
                    if ev.get("op") == "cmd" and existing_rec.get("exit_code") is None and ev.get("exit_code") is not None:
                        existing_rec = dict(existing_rec)
                        existing_rec["exit_code"] = ev["exit_code"]
                        if ev.get("output_summary"):
                            existing_rec["output_summary"] = ev["output_summary"]
                        existing_rec["summary"] = ev.get("summary") or existing_rec.get("summary", "")
                        by_key[key] = existing_rec

    merged = [by_key[k] for k in order]
    merged.sort(key=lambda e: (str(e.get("ts") or ""), str(e.get("ev_id") or "")))
    return merged, links


def file_mut_group_key(session_id: str, path: str) -> str:
    raw = json.dumps({"op": "file_mut", "session_id": session_id, "path": path}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def compile_iteration_ledger(root: Path, identity: str) -> dict[str, Any]:
    """Deterministically compile local shards into tracked .sdd/<NNN>/evidence-ledger.jsonl."""
    # Mid-turn live harvest so commands/edits finished seconds ago in the active session are included.
    live_harvest_active_sessions(root)

    idir = resolve_iteration(root, identity)
    iter_name = idir.name
    iter_num = iter_name[:3]
    ledger_path = idir / "evidence-ledger.jsonl"

    cursors = load_json_file(root / ".sdd/.trace/cursors.json", {"sessions": {}, "links": {}, "bg_tasks": {}})
    links: dict[str, str] = cursors.get("links", {}) if isinstance(cursors, dict) else {}
    code_sha, _ = compute_code_state(root)

    # Preserve existing ev_id assignments by dedup_key (and per-(session,path) file_mut key) across recompiles.
    existing = load_jsonl_safe(ledger_path)
    id_by_key: dict[str, str] = {}
    max_seq = 0
    for ev in existing:
        ev_id = str(ev.get("ev_id") or "")
        m = re.fullmatch(rf"ev:{re.escape(iter_num)}#(\d+)", ev_id)
        if m:
            max_seq = max(max_seq, int(m.group(1)))
        k = ev.get("dedup_key") or event_dedup_key(ev)
        if ev_id:
            id_by_key[k] = ev_id
            if ev.get("op") == "file_mut" and ev.get("path"):
                gk = file_mut_group_key(str(ev.get("session_id") or "unknown"), str(ev["path"]))
                id_by_key.setdefault(gk, ev_id)

    raw_events: list[dict[str, Any]] = []
    prior_summaries: dict[str, dict[str, Any]] = {}
    # Retain previously compiled events & summaries so cloned repos remain idempotent.
    for ev in existing:
        if ev.get("op") == "session_summary" and ev.get("session_id"):
            prior_summaries[str(ev["session_id"])] = ev
        else:
            raw_events.append(ev)

    sdir = root / ".sdd/.trace/sessions"
    if sdir.is_dir():
        for shard in sorted(sdir.glob("*.jsonl")):
            for ev in load_jsonl_safe(shard):
                if ev.get("iteration") == iter_name:
                    raw_events.append(ev)

    # Aggregate session usage & collect auditable events (skip self-trace & trivial commands; collapse file_mut).
    session_stats: dict[str, dict[str, Any]] = {}
    sessions_with_live_usage: set[str] = set()
    compiled_by_key: dict[str, dict[str, Any]] = {}
    compiled_order: list[str] = []
    file_mut_raw_seen: set[str] = set()

    def ensure_session(sid: str, ev: dict[str, Any]) -> dict[str, Any]:
        st = session_stats.setdefault(
            sid,
            {
                "session_id": sid,
                "parent_session_id": ev.get("parent_session_id") or links.get(sid, ""),
                "host": ev.get("host", "unknown"),
                "model": "",
                "llm_calls": 0,
                "tool_calls": 0,
                "input_tokens": 0,
                "cache_read_tokens": 0,
                "output_tokens": 0,
                "compactions": 0,
                "first_ts": ev.get("ts", ""),
                "last_ts": ev.get("ts", ""),
            },
        )
        if ev.get("model"):
            st["model"] = ev["model"]
        if ev.get("ts"):
            if not st["first_ts"] or ev["ts"] < st["first_ts"]:
                st["first_ts"] = ev["ts"]
            if ev["ts"] > st["last_ts"]:
                st["last_ts"] = ev["ts"]
        return st

    raw_events.sort(key=lambda e: str(e.get("ts") or ""))
    for ev in raw_events:
        op = str(ev.get("op") or "")
        sid = str(ev.get("session_id") or "unknown")
        st = ensure_session(sid, ev)

        if op == "turn_usage":
            sessions_with_live_usage.add(sid)
            st["llm_calls"] += int(ev.get("llm_calls") or 0)
            st["tool_calls"] += int(ev.get("tool_calls") or 0)
            st["input_tokens"] += int(ev.get("input_tokens") or 0)
            st["cache_read_tokens"] += int(ev.get("cache_read_tokens") or 0)
            st["output_tokens"] += int(ev.get("output_tokens") or 0)
            continue

        if op == "checkpoint":
            st["compactions"] += 1

        # Filter out self-trace plumbing & low-signal shell commands.
        if op == "cmd":
            raw_cmd_str = str(ev.get("command") or "")
            if ev.get("self_trace") or is_self_trace_command(raw_cmd_str):
                continue
            ec = ev.get("exit_code")
            already_compiled = str(ev.get("ev_id") or "").startswith("ev:")
            interesting = bool(ev.get("important")) or is_interesting_command(raw_cmd_str)
            if not (already_compiled or interesting) and ec in (None, 0):
                continue

        # Collapse repeated file_mut on the same (session_id, path) into one stable record with edit count.
        if op == "file_mut" and ev.get("path"):
            fpath = str(ev["path"])
            raw_k = event_dedup_key(ev)
            gk = file_mut_group_key(sid, fpath)
            if gk in compiled_by_key:
                if raw_k in file_mut_raw_seen:
                    continue
                file_mut_raw_seen.add(raw_k)
                target = compiled_by_key[gk]
                if not str(ev.get("ev_id") or "").startswith("ev:"):
                    target["edits"] = int(target.get("edits") or 1) + 1
                else:
                    target["edits"] = max(int(target.get("edits") or 1), int(ev.get("edits") or 1))
                if ev.get("ts") and ev["ts"] > target.get("ts", ""):
                    target["ts"] = ev["ts"]
                if ev.get("file_sha256"):
                    target["file_sha256"] = ev["file_sha256"]
                tool_nm = target.get("tool") or ev.get("tool") or "edit_file"
                cnt = int(target.get("edits") or 1)
                target["summary"] = f"{tool_nm} {fpath}" + (f" ({cnt}x)" if cnt > 1 else "")
                continue
            file_mut_raw_seen.add(raw_k)
            key = gk
        else:
            key = ev.get("dedup_key") or event_dedup_key(ev)
            if key in compiled_by_key:
                # Upgrade an earlier background [bg] cmd record (exit_code=None) with its finished exit_code.
                existing_rec = compiled_by_key[key]
                if op == "cmd" and existing_rec.get("exit_code") is None and ev.get("exit_code") is not None:
                    existing_rec["exit_code"] = ev["exit_code"]
                    if ev.get("output_summary"):
                        existing_rec["output_summary"] = redact_secrets(str(ev["output_summary"]))
                    existing_rec["summary"] = f"[exit={ev['exit_code']}] {truncate_text(str(existing_rec.get('command') or ''), 110)}"
                continue

        if key in id_by_key:
            ev_id = id_by_key[key]
        else:
            max_seq += 1
            ev_id = f"ev:{iter_num}#{max_seq:03d}"
            id_by_key[key] = ev_id

        clean: dict[str, Any] = {
            "ev_id": ev_id,
            "dedup_key": key,
            "ts": ev.get("ts", ""),
            "host": ev.get("host", ""),
            "session_id": sid,
            "iteration": iter_name,
            "branch": ev.get("branch", ""),
            "head": ev.get("head", ""),
            "op": op,
            "summary": redact_secrets(str(ev.get("summary") or "")),
        }
        parent_id = ev.get("parent_session_id") or links.get(sid, "")
        if parent_id:
            clean["parent_session_id"] = parent_id
        for extra in (
            "tool", "path", "file_sha256", "edits", "command", "exit_code", "output_summary",
            "code_sha256", "files", "diffstat", "role", "child_session_id", "window_start",
        ):
            if ev.get(extra) not in (None, "", []):
                val = ev[extra]
                if extra == "command" and isinstance(val, str):
                    val = compact_command_display(val, max_chars=240)
                elif extra == "output_summary" and isinstance(val, str):
                    val = truncate_text(redact_secrets(val), 200)
                elif isinstance(val, str):
                    val = redact_secrets(val)
                clean[extra] = val
        if op == "cmd":
            ec_val = clean.get("exit_code")
            cmd_disp = str(clean.get("command") or "")
            if ec_val is not None:
                clean["summary"] = f"[exit={ec_val}] {truncate_text(cmd_disp, 110)}"
            else:
                clean["summary"] = truncate_text(cmd_disp, 120)
            if clean.get("code_sha256"):
                clean["matches_compiled_code"] = (clean["code_sha256"] == code_sha)
        elif op == "file_mut" and clean.get("path"):
            cnt = int(clean.get("edits") or 1)
            if cnt > 1:
                clean["edits"] = cnt
                clean["summary"] = f"{clean.get('tool', 'edit_file')} {clean['path']} ({cnt}x)"
        compiled_by_key[key] = clean
        compiled_order.append(key)

    compiled_body = [compiled_by_key[k] for k in compiled_order]

    # Preserve previously compiled session token counts when local shards are absent (e.g. fresh clone).
    for sid, old in prior_summaries.items():
        if sid not in sessions_with_live_usage:
            st = session_stats.setdefault(sid, {})
            for fld in (
                "session_id", "parent_session_id", "host", "model", "llm_calls", "tool_calls",
                "input_tokens", "cache_read_tokens", "output_tokens", "compactions", "first_ts", "last_ts",
            ):
                if fld in old and (not st.get(fld)):
                    st[fld] = old[fld]

    # Prepend compact session_summary lines (stable IDs ev:<NNN>#S01..).
    summary_lines: list[dict[str, Any]] = []
    for idx, (sid, st) in enumerate(sorted(session_stats.items(), key=lambda kv: kv[1].get("first_ts", "")), start=1):
        summary_lines.append({
            "ev_id": f"ev:{iter_num}#S{idx:02d}",
            "ts": st["last_ts"] or utc_now(),
            "iteration": iter_name,
            "op": "session_summary",
            **st,
            "summary": (
                f"session {sid[:12]} ({st['host']})"
                + (f" child_of={st['parent_session_id'][:8]}" if st["parent_session_id"] else "")
                + f": {st['llm_calls']} calls, {st['output_tokens']} out"
            ),
        })

    final_records = summary_lines + compiled_body
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ledger_path.with_suffix(".jsonl.tmp")
    tmp.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in final_records),
        encoding="utf-8",
    )
    os.replace(tmp, ledger_path)

    return {
        "iteration": iter_name,
        "ledger": ledger_path.relative_to(root).as_posix(),
        "sessions": len(summary_lines),
        "events": len(compiled_body),
        "code_sha256": code_sha,
    }


def build_iteration_summary(root: Path, identity: str | None, *, live_harvest: bool = False) -> dict[str, Any]:
    if live_harvest:
        live_harvest_active_sessions(root)
    branch, head = get_git_branch_and_head(root)
    code_sha, _ = compute_code_state(root)
    iter_name = resolve_iteration(root, identity).name if identity else detect_active_iteration(root, branch)
    use_filter = iter_name if iter_name not in ("unassigned", "direct") else None
    events, links = load_all_events(root, use_filter)

    sessions: dict[str, dict[str, Any]] = {}
    files_touched: dict[str, dict[str, Any]] = {}
    commands: list[dict[str, Any]] = []
    external_edits: list[dict[str, Any]] = []
    checkpoints = 0

    for ev in events:
        op = ev.get("op", "")
        sid = str(ev.get("session_id") or "")
        if op == "session_summary":
            sessions[sid] = {
                "session_id": sid,
                "parent_session_id": ev.get("parent_session_id", ""),
                "host": ev.get("host", ""),
                "model": ev.get("model", ""),
                "llm_calls": int(ev.get("llm_calls") or 0),
                "input_tokens": int(ev.get("input_tokens") or 0),
                "cache_read_tokens": int(ev.get("cache_read_tokens") or 0),
                "output_tokens": int(ev.get("output_tokens") or 0),
                "compactions": int(ev.get("compactions") or 0),
            }
            continue
        if sid and sid != "_external" and sid not in sessions:
            sessions[sid] = {
                "session_id": sid,
                "parent_session_id": ev.get("parent_session_id") or links.get(sid, ""),
                "host": ev.get("host", ""),
                "model": ev.get("model", ""),
                "llm_calls": 0,
                "input_tokens": 0,
                "cache_read_tokens": 0,
                "output_tokens": 0,
                "compactions": 0,
            }
        if op == "turn_usage" and sid in sessions:
            sessions[sid]["llm_calls"] += int(ev.get("llm_calls") or 0)
            sessions[sid]["input_tokens"] += int(ev.get("input_tokens") or 0)
            sessions[sid]["cache_read_tokens"] += int(ev.get("cache_read_tokens") or 0)
            sessions[sid]["output_tokens"] += int(ev.get("output_tokens") or 0)
            if ev.get("model"):
                sessions[sid]["model"] = ev["model"]
        elif op == "file_mut":
            p = str(ev.get("path") or "")
            if p:
                rec = files_touched.setdefault(p, {"path": p, "edits": 0, "sessions": [], "last_ev": "", "last_sha": ""})
                rec["edits"] += int(ev.get("edits") or 1)
                if sid and sid not in rec["sessions"]:
                    rec["sessions"].append(sid)
                rec["last_ev"] = ev.get("ev_id", "")
                if ev.get("file_sha256"):
                    rec["last_sha"] = ev["file_sha256"]
        elif op == "cmd":
            commands.append({
                "ev_id": ev.get("ev_id", ""),
                "ts": ev.get("ts", ""),
                "command": ev.get("command", ""),
                "exit_code": ev.get("exit_code"),
                "output_summary": ev.get("output_summary", ""),
                "fresh": (ev.get("code_sha256") == code_sha) if ev.get("code_sha256") else False,
            })
        elif op == "external_edit":
            external_edits.append({
                "ev_id": ev.get("ev_id", ""),
                "ts": ev.get("ts", ""),
                "files": ev.get("files", []),
                "diffstat": ev.get("diffstat", ""),
                "summary": ev.get("summary", ""),
            })
        elif op == "checkpoint":
            checkpoints += 1

    # Current git dirty files
    st = git_run(root, "status", "--porcelain")
    dirty_files = [ln[3:].strip() for ln in st.stdout.splitlines() if ln.strip()] if st.returncode == 0 else []

    ledger_exists = bool(use_filter and (root / ".sdd" / use_filter / "evidence-ledger.jsonl").is_file())
    tot_in = sum(s["input_tokens"] for s in sessions.values())
    tot_cache = sum(s["cache_read_tokens"] for s in sessions.values())
    tot_out = sum(s["output_tokens"] for s in sessions.values())
    tot_calls = sum(s["llm_calls"] for s in sessions.values())
    child_sessions = sum(1 for s in sessions.values() if s.get("parent_session_id"))

    return {
        "iteration": iter_name,
        "branch": branch,
        "head": head[:12] if head != "UNBORN" else "UNBORN",
        "code_sha256": code_sha,
        "ledger_present": ledger_exists,
        "events_count": sum(1 for e in events if e.get("op") not in ("session_summary", "turn_usage")),
        "sessions_total": len(sessions),
        "child_sessions": child_sessions,
        "sessions": list(sessions.values()),
        "tokens": {
            "llm_calls": tot_calls,
            "input_tokens": tot_in,
            "cache_read_tokens": tot_cache,
            "output_tokens": tot_out,
        },
        "files_touched": sorted(files_touched.values(), key=lambda x: x["path"]),
        "commands": commands[-20:],
        "commands_total": len(commands),
        "commands_passed": sum(1 for c in commands if c.get("exit_code") == 0),
        "commands_failed": sum(1 for c in commands if c.get("exit_code") not in (None, 0)),
        "external_edits": external_edits[-10:],
        "checkpoints": checkpoints,
        "dirty_files_count": len(dirty_files),
        "dirty_files_preview": dirty_files[:10],
    }


def format_summary_text(summary: dict[str, Any], *, max_chars: int = 1800) -> str:
    tok = summary["tokens"]
    lines = [
        f"SDD Trace Summary | Iteration: {summary['iteration']} | Branch: {summary['branch'] or '(detached)'} @ {summary['head']}",
        f"Code SHA256: {summary['code_sha256'][:16]} | Ledger: {'compiled' if summary['ledger_present'] else 'live-only'} | Events: {summary['events_count']}",
        (
            f"Sessions: {summary['sessions_total']} (children: {summary['child_sessions']}) | "
            f"Calls: {tok['llm_calls']} | Tokens: {tok['input_tokens']} in / {tok['cache_read_tokens']} cache / {tok['output_tokens']} out"
        ),
        (
            f"Files touched: {len(summary['files_touched'])} | Working dirty: {summary['dirty_files_count']} | "
            f"Commands: {summary['commands_passed']} pass / {summary['commands_failed']} fail (of {summary['commands_total']})"
        ),
    ]
    if summary["files_touched"]:
        preview = ", ".join(f"{f['path']}({f['edits']}x)" for f in summary["files_touched"][:8])
        more = f" +{len(summary['files_touched']) - 8} more" if len(summary["files_touched"]) > 8 else ""
        lines.append(f"Touched: {preview}{more}")
    if summary["commands"]:
        lines.append("Recent checks/commands:")
        for c in summary["commands"][-5:]:
            fresh = "fresh" if c["fresh"] else "stale"
            lines.append(f"  - {c['ev_id']} [exit={c['exit_code']},{fresh}] {truncate_text(c['command'], 95)}")
    if summary["external_edits"]:
        lines.append(f"External/manual edits detected: {len(summary['external_edits'])}")
        for ex in summary["external_edits"][-3:]:
            lines.append(f"  - {ex['ev_id']} ({ex['ts']}): {ex['summary']}")
    lines.append("Query CLI: python .agents/scripts/sdd_trace.py summary|blame|timeline|query [iter] [--op/--kind ...] | show <ev_id> (never read .sdd/.trace/ directly)")
    return truncate_text("\n".join(lines), max_chars)


def build_session_start_card(root: Path, info: dict[str, Any]) -> str:
    """Build a compact <=300-token SessionStart live state card (empty when repo has no SDD activity)."""
    summary = build_iteration_summary(root, None)
    has_sdd = (root / ".sdd").is_dir() and (bool(list_iterations(root)) or (root / ".sdd/direct").is_dir())
    if not has_sdd and summary["events_count"] == 0 and not info.get("external_edit"):
        return ""
    lines = [
        f"[SDD Live Trace] Branch: {summary['branch'] or '(detached)'} @ {summary['head']} | Active: {summary['iteration']} | CodeSHA: {summary['code_sha256'][:12]}",
        f"Worktree dirty: {summary['dirty_files_count']} | Tracked events: {summary['events_count']} | Checks: {summary['commands_passed']} pass / {summary['commands_failed']} fail",
    ]
    if info.get("external_edit"):
        ex = info["external_edit"]
        lines.append(f"ALERT external_edit since last agent turn: {ex['summary']}")
    if summary["commands"]:
        last_cmd = summary["commands"][-1]
        fresh = "matches current code" if last_cmd["fresh"] else "stale vs current code"
        lines.append(f"Last cmd: {last_cmd['ev_id']} [exit={last_cmd['exit_code']}, {fresh}] {truncate_text(last_cmd['command'], 80)}")
    lines.append("Use `python .agents/scripts/sdd_trace.py summary|blame|timeline|query|show` for atomic history; never read `.sdd/.trace/` directly.")
    return truncate_text("\n".join(lines), 1000)


def extract_plan_notes_for_file(root: Path, target_rel: str, matched_ev_ids: set[str] | None = None) -> list[dict[str, str]]:
    """Cross-reference Plan Task Notes referencing target_rel or any matching ev:<NNN>#... pointer."""
    hits: list[dict[str, str]] = []
    ev_ids = matched_ev_ids or set()
    for idir in list_iterations(root):
        pdir = idir / "plans"
        if not pdir.is_dir():
            continue
        for pfile in sorted(pdir.glob("*.md")):
            txt = pfile.read_text(encoding="utf-8", errors="replace")
            if target_rel not in txt and not any(eid in txt for eid in ev_ids):
                continue
            for m in re.finditer(r"^- \[[ xX]\] (T\d+)\s*(?:—|--|-)\s*(.+?)$(.*?)(?=^- \[[ xX]\] T\d+|\n## |\Z)", txt, re.M | re.S):
                tid, title, body = m.group(1), m.group(2).strip(), m.group(3)
                if target_rel in body or any(eid in body for eid in ev_ids):
                    nm = re.search(r"Notes:\s*(.+)", body)
                    ev_m = re.search(r"Evidence:\s*(.+)", body)
                    hits.append({
                        "iteration": idir.name,
                        "plan": pfile.name,
                        "task": tid,
                        "title": title[:100],
                        "notes": nm.group(1).strip()[:220] if nm else "",
                        "evidence": ev_m.group(1).strip()[:120] if ev_m else "",
                    })
    return hits


def cmd_blame(root: Path, target: str, iteration: str | None, limit: int, as_json: bool) -> int:
    live_harvest_active_sessions(root)
    rel = normalize_repo_path(root, target)
    events, _ = load_all_events(root, iteration)
    matched: list[dict[str, Any]] = []
    for ev in events:
        op = ev.get("op", "")
        if op == "file_mut" and ev.get("path") == rel:
            matched.append(ev)
        elif op in ("external_edit", "fs_delta") and rel in (ev.get("files") or []):
            matched.append(ev)
    matched_ids = {str(ev.get("ev_id")) for ev in matched if ev.get("ev_id")}
    plan_refs = extract_plan_notes_for_file(root, rel, matched_ids)
    result = {"path": rel, "events": matched[-limit:], "total_events": len(matched), "plan_refs": plan_refs}
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    lines = [f"Blame for `{rel}` ({len(matched)} atomic event(s), {len(plan_refs)} Plan Task link(s)):"]
    for ref in plan_refs:
        lines.append(
            f"  [Plan] {ref['iteration']} / {ref['plan']} {ref['task']} — {ref['title']}"
            + (f" | Notes: {ref['notes']}" if ref["notes"] else "")
            + (f" | {ref['evidence']}" if ref["evidence"] else "")
        )
    for ev in matched[-limit:]:
        parent = f" parent={ev['parent_session_id'][:8]}" if ev.get("parent_session_id") else ""
        lines.append(
            f"  {ev.get('ev_id', '-')} | {ev.get('ts', '')} | {ev.get('iteration', '')} | "
            f"{str(ev.get('session_id', ''))[:10]}{parent} | {ev.get('op')} | {ev.get('summary', '')}"
        )
    print(truncate_text("\n".join(lines), 3200))
    return 0


def cmd_timeline(root: Path, identity: str, ops: str | None, session: str | None, limit: int, as_json: bool) -> int:
    live_harvest_active_sessions(root)
    events, _ = load_all_events(root, identity)
    allowed = {o.strip() for o in ops.split(",") if o.strip()} if ops else None
    filtered = [
        ev for ev in events
        if ev.get("op") not in ("session_summary", "turn_usage")
        and (allowed is None or ev.get("op") in allowed)
        and (not session or str(ev.get("session_id", "")).startswith(session))
    ]
    shown = filtered[-limit:]
    if as_json:
        print(json.dumps({"iteration": identity, "total": len(filtered), "events": shown}, ensure_ascii=False, indent=2))
        return 0
    lines = [f"Timeline for `{identity}` (showing {len(shown)}/{len(filtered)} events):"]
    for ev in shown:
        sid = str(ev.get("session_id", ""))[:10]
        par = f"<-{str(ev['parent_session_id'])[:8]}" if ev.get("parent_session_id") else ""
        lines.append(f"  {ev.get('ev_id', '-'):10s} | {ev.get('ts', '')} | {sid}{par} | {ev.get('op', ''):13s} | {ev.get('summary', '')}")
    print(truncate_text("\n".join(lines), 3500))
    return 0


def cmd_query(
    root: Path,
    *,
    iteration: str | None,
    ops: str | None,
    failed_only: bool,
    grep: str | None,
    limit: int,
    max_chars: int,
    as_json: bool,
) -> int:
    live_harvest_active_sessions(root)
    events, _ = load_all_events(root, iteration)
    allowed = {o.strip() for o in ops.split(",") if o.strip()} if ops else None
    rx = re.compile(grep, re.I) if grep else None
    hits: list[dict[str, Any]] = []
    for ev in events:
        op = str(ev.get("op") or "")
        if allowed is not None and op not in allowed:
            continue
        if failed_only and not (op == "cmd" and ev.get("exit_code") not in (None, 0)):
            continue
        if rx is not None:
            blob = json.dumps(ev, ensure_ascii=False)
            if not rx.search(blob):
                continue
        hits.append(ev)
    shown = hits[-limit:]
    if as_json:
        print(json.dumps({"total": len(hits), "events": shown}, ensure_ascii=False, indent=2))
        return 0
    lines = [f"Query matched {len(hits)} event(s) (showing {len(shown)}):"]
    for ev in shown:
        lines.append(
            f"  {ev.get('ev_id', '-'):10s} | {ev.get('ts', '')} | {ev.get('iteration', ''):14s} | "
            f"{ev.get('op', ''):13s} | {ev.get('summary', '')}"
        )
    print(truncate_text("\n".join(lines), max_chars))
    return 0


def cmd_show(root: Path, ev_id: str, max_chars: int, as_json: bool) -> int:
    live_harvest_active_sessions(root)
    events, _ = load_all_events(root, None)
    matches = [ev for ev in events if ev.get("ev_id") == ev_id]
    if not matches:
        print(f"SDD trace event not found: {ev_id}", file=sys.stderr)
        return 2
    ev = matches[0]
    code_sha, _ = compute_code_state(root)
    if ev.get("code_sha256"):
        ev = dict(ev)
        ev["matches_current_code"] = (ev["code_sha256"] == code_sha)
    if as_json:
        print(json.dumps(ev, ensure_ascii=False, indent=2))
        return 0
    lines = [f"Event `{ev.get('ev_id')}` ({ev.get('op')})"]
    for k in (
        "ts", "iteration", "host", "session_id", "parent_session_id", "branch", "head",
        "tool", "path", "file_sha256", "command", "exit_code", "output_summary",
        "code_sha256", "matches_current_code", "files", "diffstat", "summary",
    ):
        if ev.get(k) not in (None, "", []):
            lines.append(f"- {k}: {ev[k]}")
    print(truncate_text("\n".join(lines), max_chars))
    return 0


def _read_stdin_json() -> dict[str, Any]:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def main() -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="Optional repository root override")
    parser.add_argument("--session-id", help="Optional session/conversation ID fallback when stdin omits it")
    parser.add_argument("--transcript-path", help="Optional transcript JSONL path fallback when stdin omits it")

    # Host lifecycle hook flags (mutually exclusive with CLI subcommands)
    hook_grp = parser.add_mutually_exclusive_group()
    hook_grp.add_argument("--agy-session-start", action="store_true")
    hook_grp.add_argument("--agy-stop", action="store_true")
    hook_grp.add_argument("--codex-session-start", action="store_true")
    hook_grp.add_argument("--codex-stop", action="store_true")
    hook_grp.add_argument("--pi-session-start", action="store_true")
    hook_grp.add_argument("--pi-stop", action="store_true")

    sub = parser.add_subparsers(dest="subcommand")

    p_comp = sub.add_parser("compile", help="Compile local trace shards into .sdd/<NNN>/evidence-ledger.jsonl")
    p_comp.add_argument("iteration", help="Iteration name or unique 3-digit ID")
    p_comp.add_argument("--json", action="store_true")

    p_sum = sub.add_parser("summary", help="Show bounded Iteration trace summary")
    p_sum.add_argument("iteration", nargs="?", help="Optional Iteration name or 3-digit ID")
    p_sum.add_argument("--max-chars", type=int, default=1800)
    p_sum.add_argument("--json", action="store_true")

    p_bl = sub.add_parser("blame", help="Reverse-trace file changes across Iterations, sessions, and Plan Tasks")
    p_bl.add_argument("path", help="Repository file path")
    p_bl.add_argument("--iter", dest="iteration", help="Optional Iteration filter")
    p_bl.add_argument("--limit", type=int, default=20)
    p_bl.add_argument("--json", action="store_true")

    p_tl = sub.add_parser("timeline", help="Show chronological event timeline for one Iteration")
    p_tl.add_argument("iteration", help="Iteration name or unique 3-digit ID")
    p_tl.add_argument("--op", "--kind", "--type", dest="op", help="Comma-separated op filter (file_mut,cmd,external_edit,fs_delta,checkpoint,subagent_spawn)")
    p_tl.add_argument("--session", help="Session ID prefix filter")
    p_tl.add_argument("--limit", type=int, default=40)
    p_tl.add_argument("--json", action="store_true")

    p_q = sub.add_parser("query", help="Filtered bounded query over atomic trace events")
    p_q.add_argument("iteration_pos", nargs="?", help="Optional positional Iteration name or unique 3-digit ID")
    p_q.add_argument("--iter", dest="iteration_opt", help="Optional Iteration filter")
    p_q.add_argument("--op", "--kind", "--type", dest="op", help="Comma-separated op/kind filter (file_mut,cmd,external_edit,fs_delta,checkpoint,subagent_spawn)")
    p_q.add_argument("--failed", action="store_true", help="Only non-zero exit commands")
    p_q.add_argument("--grep", help="Case-insensitive regex over event JSON")
    p_q.add_argument("--limit", type=int, default=25)
    p_q.add_argument("--max-chars", type=int, default=3000)
    p_q.add_argument("--json", action="store_true")

    p_sh = sub.add_parser("show", help="Show details for a single event ID")
    p_sh.add_argument("ev_id", help="Event ID, e.g. ev:001#004")
    p_sh.add_argument("--max-chars", type=int, default=2500)
    p_sh.add_argument("--json", action="store_true")

    args = parser.parse_args()
    root = Path(args.repo).resolve() if args.repo else ROOT

    # Hook modes: always fail-open with valid host protocol JSON on stdout.
    if args.agy_session_start or args.agy_stop or args.codex_session_start or args.codex_stop or args.pi_session_start or args.pi_stop:
        try:
            event = _read_stdin_json()
            if args.session_id and not (event.get("conversationId") or event.get("session_id") or event.get("sessionId")):
                event["session_id"] = args.session_id
            if args.transcript_path and not (event.get("transcriptPath") or event.get("transcript_path")):
                event["transcript_path"] = args.transcript_path
            if args.agy_session_start:
                info = harvest_event(root, host="agy", phase="session_start", event=event)
                card = build_session_start_card(root, info)
                payload = {"injectSteps": [{"systemMessage": {"systemMessage": card}}]} if card else {}
                print(json.dumps(payload, ensure_ascii=False))
                return 0
            if args.agy_stop:
                harvest_event(root, host="agy", phase="stop", event=event)
                print("{}")
                return 0
            if args.codex_session_start:
                info = harvest_event(root, host="codex", phase="session_start", event=event)
                card = build_session_start_card(root, info)
                payload = {"hookSpecificOutput": {"additionalContext": card}} if card else {}
                print(json.dumps(payload, ensure_ascii=False))
                return 0
            if args.codex_stop:
                harvest_event(root, host="codex", phase="stop", event=event)
                print("{}")
                return 0
            if args.pi_session_start:
                info = harvest_event(root, host="pi", phase="session_start", event=event)
                card = build_session_start_card(root, info)
                if card:
                    print(card)
                return 0
            if args.pi_stop:
                harvest_event(root, host="pi", phase="stop", event=event)
                return 0
        except Exception:
            # Hooks must never block or break the agent loop.
            if not (args.pi_session_start or args.pi_stop):
                print("{}")
            return 0

    try:
        if args.subcommand == "compile":
            res = compile_iteration_ledger(root, args.iteration)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(
                    f"Compiled SDD evidence ledger `{res['ledger']}`: "
                    f"{res['events']} events across {res['sessions']} session(s) (code {res['code_sha256'][:12]})."
                )
            return 0
        if args.subcommand == "summary":
            res = build_iteration_summary(root, args.iteration, live_harvest=True)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(format_summary_text(res, max_chars=args.max_chars))
            return 0
        if args.subcommand == "blame":
            return cmd_blame(root, args.path, args.iteration, args.limit, args.json)
        if args.subcommand == "timeline":
            return cmd_timeline(root, args.iteration, args.op, args.session, args.limit, args.json)
        if args.subcommand == "query":
            iter_arg = args.iteration_opt or args.iteration_pos
            return cmd_query(
                root,
                iteration=iter_arg,
                ops=args.op,
                failed_only=args.failed,
                grep=args.grep,
                limit=args.limit,
                max_chars=args.max_chars,
                as_json=args.json,
            )
        if args.subcommand == "show":
            return cmd_show(root, args.ev_id, args.max_chars, args.json)
    except (OSError, ValueError) as error:
        print(f"SDD trace command failed: {error}", file=sys.stderr)
        return 2

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
