#!/usr/bin/env python3
"""Sync Gantry-SDD framework files from GitHub, a custom Git remote, or local checkout.

Preserves target repository runtime state (.memory/, .sdd/), non-SDD skills under
.agents/skills/, and customized AGENTS.md files unless --force-agents is passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REMOTE_URL = "https://github.com/isKEKE/Gantry-SDD.git"
DEFAULT_CONFIG_PATH = Path.home() / ".config" / "sdd-sync" / "config.json"
DEFAULT_REPOS_PATH = Path.home() / ".config" / "sdd-sync" / "repos.json"
DEFAULT_AGY_PLUGIN_DIR = Path.home() / ".gemini" / "config" / "plugins" / "gantry-sdd"
AGY_PLUGIN_FILES = (
    "plugin.json",
    "mcp_config.json",
    "hooks.json",
    "track_workspace.py",
    "server.py",
    "ui/panel.html",
)
LEGACY_WORKSPACE_PLUGIN_REL = ".agents/plugins/gantry-sdd"

VERSION_MANIFEST_REL = ".agents/.sdd-version.json"
FRAMEWORK_PREFIXES = (".agents/", ".codex/", ".pi/")
FRAMEWORK_EXACT = {"AGENTS.md", ".github/copilot-instructions.md"}
EXCLUDED_EXACT = {VERSION_MANIFEST_REL, ".gitignore", ".codex/.env"}
PRUNABLE_PREFIXES = (".agents/", ".codex/", ".pi/", ".github/copilot-instructions.md")

KNOWN_SDD_AGENTS_HEADINGS = {
    "## Atomic Trace Layer (V1) & Query CLI",
    "## Before planning",
    "## Default conversation",
    "## Direct-task shortcut",
    "## Hard rules",
    "## Harness adapters",
    "## Language contract",
    "## Optional Self-Improvement Integration",
    "## Required SDD flow",
    "## Self-Improvement Integration",
    "## Session bootstrap",
    "## Shared boundaries",
    "## Stage Output & Automation Contract",
    "## Stage execution defaults",
    "## Stage runtime configuration",
}


def _load_user_config() -> dict[str, str]:
    """Load optional per-user overrides from $SDD_SYNC_CONFIG or ~/.config/sdd-sync/config.json."""
    cfg_override = os.environ.get("SDD_SYNC_CONFIG")
    cfg_path = Path(cfg_override).expanduser() if cfg_override else DEFAULT_CONFIG_PATH
    if not cfg_path.is_file():
        return {}
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    result: dict[str, str] = {}
    for key in ("source", "fallback_url", "local_path"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            result[key] = val.strip()
    return result


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _normalize_bytes(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _sha256_normalized(data: bytes) -> str:
    return hashlib.sha256(_normalize_bytes(data)).hexdigest()


def _run(cmd: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _is_git_url(value: str) -> bool:
    return bool(
        re.match(r"^(https?://|ssh://|git://|file://|git@)", value, re.IGNORECASE)
    )


def is_framework_path(rel_posix: str) -> bool:
    rel = rel_posix.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    rel = rel.lstrip("/")
    if not rel or rel in EXCLUDED_EXACT:
        return False
    parts = Path(rel).parts
    if "__pycache__" in parts or rel.endswith((".pyc", ".pyo")):
        return False
    if rel in FRAMEWORK_EXACT:
        return True
    return any(rel.startswith(prefix) for prefix in FRAMEWORK_PREFIXES)


def _resolve_target_root(target_arg: str, *, allow_non_git: bool) -> Path:
    candidate = Path(target_arg).expanduser().resolve()
    if not candidate.exists():
        raise RuntimeError(f"Target path does not exist: {candidate}")
    if not candidate.is_dir():
        raise RuntimeError(f"Target path is not a directory: {candidate}")

    res = _run(["git", "rev-parse", "--show-toplevel"], cwd=candidate)
    if res.returncode == 0 and res.stdout.strip():
        return Path(res.stdout.strip()).resolve()
    if allow_non_git:
        return candidate
    raise RuntimeError(
        f"Target is not inside a Git repository: {candidate} "
        "(pass --allow-non-git to sync anyway)"
    )


def _is_upstream_starter_repo(repo_root: Path, source_root: Path | None = None) -> bool:
    if source_root is not None:
        try:
            if repo_root.resolve() == source_root.resolve():
                return True
        except OSError:
            pass

    if not ((repo_root / "tests/test_sdd_checks.py").is_file()
            and (repo_root / ".agents/skills/sdd-plan/SKILL.md").is_file()):
        return False

    res = _run(["git", "remote", "-v"], cwd=repo_root)
    if res.returncode == 0 and "gantry-sdd" in res.stdout.lower():
        return True
    return False


def _detect_local_source(user_cfg: dict[str, str] | None = None) -> Path:
    cfg = user_cfg if user_cfg is not None else _load_user_config()
    candidates: list[Path] = []
    for raw in (os.environ.get("SDD_SYNC_LOCAL_PATH"), cfg.get("local_path")):
        if raw and raw.strip():
            candidates.append(Path(raw.strip()).expanduser())
    # If running directly from a local Gantry-SDD checkout, allow that checkout as fallback
    script_repo = Path(__file__).resolve().parents[2]
    if (script_repo / "tests/test_sdd_checks.py").is_file():
        candidates.append(script_repo)

    for candidate in candidates:
        if (candidate / ".agents/skills/sdd-plan/SKILL.md").is_file():
            return candidate.resolve()
    raise RuntimeError(
        "Could not locate local Gantry-SDD checkout. "
        "Set $SDD_SYNC_LOCAL_PATH, configure ~/.config/sdd-sync/config.json (local_path), "
        "or pass --source <path> explicitly."
    )


def _clone_remote(url: str, dest: Path, ref: str | None) -> tuple[bool, str]:
    if ref:
        res = _run(["git", "clone", "--depth", "1", "--branch", ref, url, str(dest)])
        if res.returncode == 0:
            return True, ""
        # Fallback for raw commit SHA or non-branch ref
        _rmtree_force(dest)
        dest.mkdir(parents=True, exist_ok=True)
        steps = [
            ["git", "init", "-q"],
            ["git", "remote", "add", "origin", url],
            ["git", "fetch", "--depth", "1", "origin", ref],
            ["git", "checkout", "-q", "--detach", "FETCH_HEAD"],
        ]
        for step in steps:
            r = _run(step, cwd=dest)
            if r.returncode != 0:
                return False, (r.stderr or r.stdout).strip()
        return True, ""

    res = _run(["git", "clone", "--depth", "1", url, str(dest)])
    if res.returncode == 0:
        return True, ""
    return False, (res.stderr or res.stdout).strip()


def _extract_local_ref(local_repo: Path, dest: Path, ref: str) -> None:
    archive = subprocess.run(
        ["git", "archive", "--format=tar", ref],
        cwd=str(local_repo),
        capture_output=True,
    )
    if archive.returncode != 0:
        err = archive.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git archive failed for ref {ref!r}: {err}")
    import io
    import tarfile

    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tf:
        tf.extractall(dest)


def _read_git_meta(repo_dir: Path, ref: str | None = None) -> dict[str, str | None]:
    target_rev = ref or "HEAD"
    commit_res = _run(["git", "rev-parse", target_rev], cwd=repo_dir)
    commit = commit_res.stdout.strip() if commit_res.returncode == 0 else None

    tag: str | None = None
    if commit:
        tags_res = _run(["git", "tag", "--points-at", commit], cwd=repo_dir)
        if tags_res.returncode == 0:
            tags = [t.strip() for t in tags_res.stdout.splitlines() if t.strip()]
            if tags:
                tags.sort(reverse=True)
                tag = tags[0]
        if not tag:
            desc_res = _run(["git", "describe", "--tags", "--exact-match", commit], cwd=repo_dir)
            if desc_res.returncode == 0 and desc_res.stdout.strip():
                tag = desc_res.stdout.strip()

    return {
        "commit": commit,
        "short_commit": commit[:7] if commit else None,
        "tag": tag,
    }


def _list_upstream_files(source_dir: Path, *, is_git_checkout: bool) -> list[str]:
    if is_git_checkout:
        res = _run(["git", "ls-files"], cwd=source_dir)
        if res.returncode == 0:
            raw = [line.strip().replace("\\", "/") for line in res.stdout.splitlines() if line.strip()]
            return sorted(p for p in raw if is_framework_path(p) and (source_dir / p).is_file())

    found: list[str] = []
    for path in source_dir.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(source_dir).as_posix()
        if is_framework_path(rel):
            found.append(rel)
    return sorted(found)


def _extract_h2_headings(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.startswith("## ")}


def _is_sdd_managed_agents_md(
    target_bytes: bytes,
    upstream_bytes: bytes,
    prev_manifest: dict | None,
) -> tuple[bool, str]:
    target_sha = _sha256_normalized(target_bytes)
    if prev_manifest and prev_manifest.get("agents_sha256"):
        if target_sha == prev_manifest["agents_sha256"]:
            return True, "matches previous synced AGENTS.md hash"
        return False, "modified locally since last sdd-sync"

    text = _normalize_bytes(target_bytes).decode("utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or lines[0] != "# Agent Instructions":
        return False, "does not start with SDD '# Agent Instructions' header"
    if "Spec-Driven Development (SDD)" not in text:
        return False, "does not contain SDD starter signature"

    upstream_text = _normalize_bytes(upstream_bytes).decode("utf-8", errors="replace")
    allowed_headings = KNOWN_SDD_AGENTS_HEADINGS | _extract_h2_headings(upstream_text)
    extra_headings = sorted(_extract_h2_headings(text) - allowed_headings)
    if extra_headings:
        return False, f"contains custom sections ({', '.join(extra_headings[:3])})"
    return True, "matches SDD starter template structure"


def _rmtree_force(path: Path) -> None:
    if not path.exists():
        return

    def _on_error(func, target_path, _exc_info):
        try:
            os.chmod(target_path, stat.S_IWRITE | stat.S_IREAD)
            func(target_path)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_on_error)
    else:
        shutil.rmtree(path, onerror=_on_error)


def _merge_gitignore(target_path: Path, upstream_path: Path, *, dry_run: bool) -> tuple[str, list[str]]:
    if not upstream_path.is_file():
        return "unchanged", []
    upstream_rules = [
        line.strip()
        for line in upstream_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not upstream_rules:
        return "unchanged", []

    existed = target_path.is_file()
    existing_text = (
        target_path.read_text(encoding="utf-8", errors="replace") if existed else ""
    )
    existing_lines = {line.strip() for line in existing_text.splitlines()}
    missing = [rule for rule in upstream_rules if rule not in existing_lines]
    if not missing:
        return "unchanged", []

    if not dry_run:
        newline = "\r\n" if "\r\n" in existing_text else "\n"
        parts: list[str] = []
        if existing_text:
            parts.append(existing_text.rstrip("\r\n"))
            parts.append("")
        parts.append("# SDD Starter")
        parts.extend(missing)
        new_text = newline.join(parts) + newline
        target_path.write_text(new_text, encoding="utf-8", newline="")

    return ("updated" if existed else "created"), missing


def _remove_empty_parents(path: Path, stop_root: Path) -> None:
    cur = path.parent
    while cur != stop_root and stop_root in cur.parents:
        try:
            if any(cur.iterdir()):
                break
            cur.rmdir()
        except OSError:
            break
        cur = cur.parent


def _collect_stale_files(
    target_root: Path,
    new_files: set[str],
    prev_manifest: dict | None,
) -> list[str]:
    stale: set[str] = set()

    # 1. Anything previously managed by sdd-sync that disappeared upstream
    if prev_manifest:
        for rel in prev_manifest.get("managed_files", []):
            rel = str(rel).replace("\\", "/")
            if rel in new_files or rel in ("AGENTS.md", ".gitignore"):
                continue
            if not any(rel == p or rel.startswith(p) for p in PRUNABLE_PREFIXES):
                continue
            if (target_root / rel).is_file():
                stale.add(rel)

    # 2. Stale files inside upstream-owned .agents/skills/sdd-* directories
    upstream_sdd_skills = {
        Path(rel).parts[2]
        for rel in new_files
        if rel.startswith(".agents/skills/sdd-") and len(Path(rel).parts) >= 4
    }
    for skill_name in sorted(upstream_sdd_skills):
        skill_dir = target_root / ".agents" / "skills" / skill_name
        if not skill_dir.is_dir():
            continue
        for file_path in skill_dir.rglob("*"):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(target_root).as_posix()
            if "__pycache__" in Path(rel).parts or rel.endswith((".pyc", ".pyo")):
                continue
            if rel not in new_files:
                stale.add(rel)

    # 3. Always prune legacy workspace-scoped .agents/plugins/gantry-sdd/ files
    #    (migrated to global ~/.gemini/config/plugins/gantry-sdd/), while preserving
    #    any user/third-party plugins under .agents/plugins/<other>/.
    legacy_plugin_dir = target_root / LEGACY_WORKSPACE_PLUGIN_REL
    if legacy_plugin_dir.is_dir():
        for file_path in legacy_plugin_dir.rglob("*"):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(target_root).as_posix()
            if rel not in new_files:
                stale.add(rel)

    # 4. Stale files inside any remaining upstream-owned .agents/plugins/<name>/ directories
    upstream_plugins = {
        Path(rel).parts[2]
        for rel in new_files
        if rel.startswith(".agents/plugins/") and len(Path(rel).parts) >= 4
    }
    for plugin_name in sorted(upstream_plugins):
        plugin_dir = target_root / ".agents" / "plugins" / plugin_name
        if not plugin_dir.is_dir():
            continue
        for file_path in plugin_dir.rglob("*"):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(target_root).as_posix()
            if "__pycache__" in Path(rel).parts or rel.endswith((".pyc", ".pyo")):
                continue
            if rel not in new_files:
                stale.add(rel)

    return sorted(stale)


def _resolve_repos_path() -> Path:
    override = os.environ.get("SDD_SYNC_REPOS_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".config" / "sdd-sync" / "repos.json").resolve()


def _resolve_agy_plugin_dir() -> Path:
    override = os.environ.get("GANTRY_SDD_AGY_PLUGIN_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".gemini" / "config" / "plugins" / "gantry-sdd").resolve()


def _repo_key(path: Path | str) -> str:
    try:
        resolved = str(Path(path).expanduser().resolve())
    except OSError:
        resolved = str(path)
    norm = os.path.normcase(resolved).replace("\\", "/")
    if len(norm) > 1 and not (len(norm) == 3 and norm[1:3] == ":/"):
        norm = norm.rstrip("/")
    return norm


def _atomic_write_json(target: Path, payload: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.{os.getpid()}.{time.time_ns()}.tmp"
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, target)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


def _register_synced_repo(target_root: Path) -> Path:
    """Atomically register a synced repository in repos.json and drop missing paths."""
    repos_path = _resolve_repos_path()
    canonical = target_root.resolve()
    target_key = _repo_key(canonical)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    existing_entries: list[dict[str, str]] = []
    if repos_path.is_file():
        try:
            raw = json.loads(repos_path.read_text(encoding="utf-8"))
            items = raw.get("repos", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            for item in items:
                if isinstance(item, str) and item.strip():
                    existing_entries.append({"path": item.strip(), "name": Path(item.strip()).name, "last_synced_at": ""})
                elif isinstance(item, dict) and str(item.get("path") or "").strip():
                    p = str(item["path"]).strip()
                    existing_entries.append({
                        "path": p,
                        "name": str(item.get("name") or Path(p).name),
                        "last_synced_at": str(item.get("last_synced_at") or ""),
                    })
        except (OSError, json.JSONDecodeError):
            existing_entries = []

    merged: list[dict[str, str]] = [
        {"path": str(canonical), "name": canonical.name or str(canonical), "last_synced_at": now}
    ]
    seen = {target_key}
    for entry in existing_entries:
        p = Path(entry["path"]).expanduser()
        if not p.is_dir():
            continue
        k = _repo_key(p)
        if not k or k in seen:
            continue
        seen.add(k)
        merged.append({
            "path": str(p.resolve()),
            "name": entry["name"] or p.name,
            "last_synced_at": entry["last_synced_at"],
        })

    _atomic_write_json(repos_path, {"schema_version": 1, "repos": merged})
    return repos_path


def _install_agy_plugin(source_dir: Path, *, target_dir: Path | None = None) -> dict:
    """Install or update the global singleton AGY side-pane plugin from upstream source."""
    plugin_src = source_dir / "plugins" / "gantry-sdd"
    missing = [rel for rel in AGY_PLUGIN_FILES if not (plugin_src / rel).is_file()]
    if missing:
        raise RuntimeError(
            f"Global AGY plugin source incomplete under {plugin_src} (missing: {', '.join(missing)})"
        )

    dst_dir = (target_dir or _resolve_agy_plugin_dir()).resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)

    expected = set(AGY_PLUGIN_FILES)
    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    for rel in AGY_PLUGIN_FILES:
        src_file = plugin_src / rel
        dst_file = dst_dir / rel
        src_bytes = src_file.read_bytes()
        if dst_file.is_file():
            if _normalize_bytes(dst_file.read_bytes()) == _normalize_bytes(src_bytes):
                unchanged.append(rel)
                continue
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            dst_file.write_bytes(src_bytes)
            shutil.copymode(src_file, dst_file)
            updated.append(rel)
        else:
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            dst_file.write_bytes(src_bytes)
            shutil.copymode(src_file, dst_file)
            created.append(rel)

    pruned: list[str] = []
    for file_path in list(dst_dir.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(dst_dir).as_posix()
        if "__pycache__" in Path(rel).parts or rel.endswith((".pyc", ".pyo")):
            continue
        if rel not in expected:
            try:
                file_path.unlink()
                _remove_empty_parents(file_path, dst_dir)
                pruned.append(rel)
            except OSError:
                pass

    return {
        "installed": True,
        "target": str(dst_dir),
        "created": created,
        "updated": updated,
        "unchanged_count": len(unchanged),
        "pruned": sorted(pruned),
    }


def _sync_from_checkout(
    *,
    source_dir: Path,
    source_label: str,
    is_git_checkout: bool,
    meta: dict[str, str | None],
    target_root: Path,
    args: argparse.Namespace,
) -> dict:
    if _is_upstream_starter_repo(target_root, source_dir if not args._from_checkout else None):
        raise RuntimeError(
            f"Refusing to sync Gantry-SDD into the upstream starter repository: {target_root}"
        )

    upstream_files = _list_upstream_files(source_dir, is_git_checkout=is_git_checkout)
    if not upstream_files:
        raise RuntimeError(f"No SDD framework files found in source: {source_dir}")

    manifest_path = target_root / VERSION_MANIFEST_REL
    prev_manifest: dict | None = None
    if manifest_path.is_file():
        try:
            prev_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev_manifest = None

    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    skipped: list[str] = []
    conflicts: list[dict[str, str]] = []
    pruned: list[str] = []
    managed_files: list[str] = []
    agents_sha_for_manifest: str | None = prev_manifest.get("agents_sha256") if prev_manifest else None

    for rel in upstream_files:
        src = source_dir / rel
        dst = target_root / rel
        src_bytes = src.read_bytes()

        if rel == "AGENTS.md":
            if args.skip_agents:
                skipped.append(rel)
                continue
            if dst.is_file():
                dst_bytes = dst.read_bytes()
                if _normalize_bytes(dst_bytes) == _normalize_bytes(src_bytes):
                    unchanged.append(rel)
                    managed_files.append(rel)
                    agents_sha_for_manifest = _sha256_normalized(src_bytes)
                    continue
                if not args.force_agents:
                    ok, reason = _is_sdd_managed_agents_md(dst_bytes, src_bytes, prev_manifest)
                    if not ok:
                        conflicts.append({"path": rel, "reason": reason})
                        continue
                if not args.dry_run:
                    dst.write_bytes(src_bytes)
                updated.append(rel)
                managed_files.append(rel)
                agents_sha_for_manifest = _sha256_normalized(src_bytes)
                continue
            else:
                if not args.dry_run:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(src_bytes)
                created.append(rel)
                managed_files.append(rel)
                agents_sha_for_manifest = _sha256_normalized(src_bytes)
                continue

        managed_files.append(rel)
        if dst.is_file():
            if _normalize_bytes(dst.read_bytes()) == _normalize_bytes(src_bytes):
                unchanged.append(rel)
                continue
            if not args.dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src_bytes)
                shutil.copymode(src, dst)
            updated.append(rel)
        else:
            if not args.dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src_bytes)
                shutil.copymode(src, dst)
            created.append(rel)

    # Prune stale previously-managed SDD files
    if not args.no_prune:
        stale_list = _collect_stale_files(target_root, set(upstream_files), prev_manifest)
        for rel in stale_list:
            if not args.dry_run:
                p = target_root / rel
                if p.is_file():
                    p.unlink()
                    _remove_empty_parents(p, target_root)
            pruned.append(rel)

    # Idempotently append missing SDD .gitignore rules
    gi_status, gi_added = _merge_gitignore(
        target_root / ".gitignore",
        source_dir / ".gitignore",
        dry_run=args.dry_run,
    )

    # Write version manifest
    manifest_payload = {
        "source": source_label,
        "ref": args.ref or "HEAD",
        "tag": meta.get("tag"),
        "commit": meta.get("commit"),
        "short_commit": meta.get("short_commit"),
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "agents_sha256": agents_sha_for_manifest,
        "managed_files": sorted(managed_files),
    }
    if not args.dry_run:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    # Register synced repository in ~/.config/sdd-sync/repos.json for global AGY plugin switcher
    repos_registry: str | None = None
    if not args.dry_run:
        try:
            repos_registry = str(_register_synced_repo(target_root))
        except OSError:
            repos_registry = None

    # Optional self-update of global install copy (and already-installed global AGY plugin)
    self_updated = False
    agy_plugin_updated: dict | None = None
    if args.self_update and not args.dry_run:
        upstream_self = source_dir / ".agents/scripts/sdd_sync.py"
        if upstream_self.is_file():
            self_updated = _install_global_shims(upstream_self)
        plugin_dst = _resolve_agy_plugin_dir()
        if (plugin_dst / "plugin.json").is_file() and (source_dir / "plugins" / "gantry-sdd" / "plugin.json").is_file():
            agy_plugin_updated = _install_agy_plugin(source_dir, target_dir=plugin_dst)

    # Run post-sync repository check
    check_status = "skipped"
    check_output = ""
    checker = target_root / ".agents/scripts/check_repository.py"
    if not args.dry_run and not args.no_check and checker.is_file():
        chk = _run([sys.executable, str(checker)], cwd=target_root)
        check_output = (chk.stdout + chk.stderr).strip()
        check_status = "passed" if chk.returncode == 0 else f"failed (exit {chk.returncode})"

    return {
        "dry_run": args.dry_run,
        "target": str(target_root),
        "source": source_label,
        "tag": meta.get("tag"),
        "commit": meta.get("short_commit") or meta.get("commit"),
        "created": created,
        "updated": updated,
        "unchanged_count": len(unchanged),
        "pruned": pruned,
        "skipped": skipped,
        "conflicts": conflicts,
        "gitignore": {"status": gi_status, "added": gi_added},
        "repos_registry": repos_registry,
        "self_updated": self_updated,
        "agy_plugin_updated": agy_plugin_updated,
        "check": {"status": check_status, "output": check_output},
    }


def _install_global_shims(script_source: Path) -> bool:
    bin_override = os.environ.get("SDD_SYNC_BIN_DIR", "").strip()
    bin_dir = Path(bin_override).expanduser().resolve() if bin_override else (Path.home() / ".local" / "bin")
    bin_dir.mkdir(parents=True, exist_ok=True)
    src_bytes = script_source.read_bytes()

    if os.name == "nt":
        py_dst = bin_dir / "sdd_sync.py"
        cmd_dst = bin_dir / "sdd-sync.cmd"
        sh_dst = bin_dir / "sdd-sync"

        py_dst.write_bytes(src_bytes)

        cmd_content = (
            "@echo off\r\n"
            "setlocal\r\n"
            "if exist \"%~dp0python3.13.exe\" goto :use_local_py\r\n"
            "where python >nul 2>&1\r\n"
            "if %ERRORLEVEL%==0 goto :use_path_py\r\n"
            "py -3 \"%~dp0sdd_sync.py\" %*\r\n"
            "exit /b %ERRORLEVEL%\r\n"
            ":use_local_py\r\n"
            "\"%~dp0python3.13.exe\" \"%~dp0sdd_sync.py\" %*\r\n"
            "exit /b %ERRORLEVEL%\r\n"
            ":use_path_py\r\n"
            "python \"%~dp0sdd_sync.py\" %*\r\n"
            "exit /b %ERRORLEVEL%\r\n"
        )
        cmd_dst.write_text(cmd_content, encoding="utf-8", newline="")

        sh_content = (
            "#!/usr/bin/env sh\n"
            "DIR=\"$(CDPATH= cd -- \"$(dirname -- \"$0\")\" && pwd)\"\n"
            "if [ -x \"$DIR/python3.13.exe\" ]; then\n"
            "  exec \"$DIR/python3.13.exe\" \"$DIR/sdd_sync.py\" \"$@\"\n"
            "fi\n"
            "exec python3 \"$DIR/sdd_sync.py\" \"$@\"\n"
        )
        sh_dst.write_text(sh_content, encoding="utf-8", newline="\n")
        return True

    dst = bin_dir / "sdd-sync"
    dst.write_bytes(_normalize_bytes(src_bytes))
    mode = dst.stat().st_mode
    dst.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return True


def _print_summary(report: dict) -> None:
    tag = report.get("tag")
    commit = report.get("commit") or "unknown"
    ver = f"{tag} ({commit})" if tag else commit
    prefix = "[DRY-RUN] " if report["dry_run"] else ""
    print(f"{prefix}sdd-sync -> {report['target']}")
    print(f"  Source : {report['source']} @ {ver}")
    print(
        f"  Files  : +{len(report['created'])} created, "
        f"~{len(report['updated'])} updated, "
        f"-{len(report['pruned'])} pruned, "
        f"={report['unchanged_count']} unchanged"
    )
    for rel in report["created"]:
        print(f"    + {rel}")
    for rel in report["updated"]:
        print(f"    ~ {rel}")
    for rel in report["pruned"]:
        print(f"    - {rel}")
    gi = report["gitignore"]
    if gi["added"]:
        print(f"  .gitignore: {gi['status']} (+{len(gi['added'])} SDD rules)")
    if report["skipped"]:
        print(f"  Skipped: {', '.join(report['skipped'])}")
    for c in report["conflicts"]:
        print(
            f"  [CONFLICT] {c['path']} preserved ({c['reason']}). "
            "Pass --force-agents to overwrite."
        )
    if report["self_updated"]:
        print("  Global sdd-sync CLI updated in ~/.local/bin")
    if report.get("agy_plugin_updated"):
        print(f"  Global AGY plugin updated in {report['agy_plugin_updated']['target']}")
    chk = report["check"]
    if chk["status"] != "skipped":
        print(f"  Check  : {chk['status']}")
        if chk["output"]:
            for line in chk["output"].splitlines():
                print(f"    {line}")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sdd-sync",
        description="Install or upgrade Gantry-SDD framework files in a target repository.",
    )
    p.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target repository path (default: current Git repo root).",
    )
    p.add_argument(
        "--ref",
        default=None,
        help="Upstream Git branch, tag, or commit SHA (default: remote HEAD).",
    )
    p.add_argument(
        "--source",
        default=None,
        help=f"Upstream Git URL or local path (default: $SDD_SYNC_SOURCE, ~/.config/sdd-sync/config.json, or {DEFAULT_REMOTE_URL}).",
    )
    p.add_argument(
        "--local",
        action="store_true",
        help="Sync from local Gantry-SDD checkout ($SDD_SYNC_LOCAL_PATH or ~/.config/sdd-sync/config.json).",
    )
    p.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="Preview planned changes without writing any files.",
    )
    p.add_argument(
        "--force-agents",
        action="store_true",
        help="Overwrite AGENTS.md even if it contains custom project rules.",
    )
    p.add_argument(
        "--skip-agents",
        action="store_true",
        help="Do not create or modify AGENTS.md.",
    )
    p.add_argument(
        "--no-prune",
        action="store_true",
        help="Do not remove stale previously-managed SDD files.",
    )
    p.add_argument(
        "--no-check",
        action="store_true",
        help="Skip running .agents/scripts/check_repository.py after syncing.",
    )
    p.add_argument(
        "--allow-non-git",
        action="store_true",
        help="Allow syncing into a directory that is not a Git repository.",
    )
    p.add_argument(
        "--self-update",
        action="store_true",
        help="Also refresh the global sdd-sync install under ~/.local/bin and any installed global AGY plugin.",
    )
    p.add_argument(
        "--install-global",
        action="store_true",
        help="Install global `sdd-sync` in ~/.local/bin AND the global AGY side-pane plugin in ~/.gemini/config/plugins/gantry-sdd/, then exit.",
    )
    p.add_argument(
        "--install-agy-plugin",
        action="store_true",
        help="Install or update only the global AGY side-pane plugin in ~/.gemini/config/plugins/gantry-sdd/ and exit.",
    )
    p.add_argument(
        "--version-info",
        action="store_true",
        help="Print the target repository's installed SDD version manifest and exit.",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON summary.",
    )
    # Internal delegation flags when handing off to a freshly fetched upstream script
    p.add_argument("--_from-checkout", default=None, help=argparse.SUPPRESS)
    p.add_argument("--_source-label", default=None, help=argparse.SUPPRESS)
    p.add_argument("--_commit", default=None, help=argparse.SUPPRESS)
    p.add_argument("--_tag", default=None, help=argparse.SUPPRESS)
    return p


def _fetch_upstream_checkout(
    args: argparse.Namespace,
    tmp_root: Path,
    *,
    prefer_script_repo: bool = False,
) -> tuple[Path, str, bool, dict[str, str | None]]:
    """Resolve and materialize an upstream checkout (remote clone or local directory)."""
    user_cfg = _load_user_config()
    raw_source = args.source or os.environ.get("SDD_SYNC_SOURCE") or user_cfg.get("source")
    fallback_url = (
        None
        if args.source
        else (os.environ.get("SDD_SYNC_FALLBACK_URL") or user_cfg.get("fallback_url"))
    )

    if prefer_script_repo and not args.source and not args.ref:
        script_repo = Path(__file__).resolve().parents[2]
        if (script_repo / "plugins/gantry-sdd/plugin.json").is_file():
            is_git = (script_repo / ".git").exists()
            meta = _read_git_meta(script_repo) if is_git else {"commit": None, "short_commit": None, "tag": None}
            return script_repo, str(script_repo), is_git, meta

    if args.local:
        raw_source = str(_detect_local_source(user_cfg))
        fallback_url = None
    elif not raw_source:
        raw_source = DEFAULT_REMOTE_URL

    tmp_dir = tmp_root / "upstream"
    source_label = raw_source

    if _is_git_url(raw_source):
        ok, err = _clone_remote(raw_source, tmp_dir, args.ref)
        if not ok and fallback_url and fallback_url != raw_source:
            if not args.json:
                print(
                    f"sdd-sync notice: primary source failed, retrying fallback ({fallback_url})...",
                    file=sys.stderr,
                )
            _rmtree_force(tmp_dir)
            ok, err2 = _clone_remote(fallback_url, tmp_dir, args.ref)
            if ok:
                source_label = fallback_url
            else:
                raise RuntimeError(f"failed to clone upstream ({err}; fallback: {err2})")
        elif not ok:
            raise RuntimeError(f"failed to clone {raw_source}: {err}")
        return tmp_dir, source_label, True, _read_git_meta(tmp_dir)

    local_dir = Path(raw_source).expanduser().resolve()
    if not local_dir.is_dir():
        raise RuntimeError(f"local source not found: {local_dir}")
    source_label = str(local_dir)
    if args.ref:
        _extract_local_ref(local_dir, tmp_dir, args.ref)
        return tmp_dir, source_label, False, _read_git_meta(local_dir, args.ref)
    is_git = (local_dir / ".git").exists()
    meta = _read_git_meta(local_dir) if is_git else {"commit": None, "short_commit": None, "tag": None}
    return local_dir, source_label, is_git, meta


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.install_global or args.install_agy_plugin:
        tmp_root = Path(tempfile.mkdtemp(prefix="sdd-sync-global-"))
        try:
            checkout_dir, source_label, _, _ = _fetch_upstream_checkout(
                args, tmp_root, prefer_script_repo=True
            )
            bin_override = os.environ.get("SDD_SYNC_BIN_DIR", "").strip()
            bin_dir = Path(bin_override).expanduser().resolve() if bin_override else (Path.home() / ".local" / "bin")
            cli_installed = False
            if args.install_global:
                src_script = checkout_dir / ".agents/scripts/sdd_sync.py"
                if not src_script.is_file():
                    src_script = Path(__file__).resolve()
                _install_global_shims(src_script)
                cli_installed = True
            plugin_report = _install_agy_plugin(checkout_dir)
            payload = {
                "ok": True,
                "source": source_label,
                "cli_installed": cli_installed,
                "cli_bin_dir": str(bin_dir) if cli_installed else None,
                "agy_plugin": plugin_report,
            }
            if args.json:
                print(json.dumps(payload, indent=2, ensure_ascii=False))
            else:
                if cli_installed:
                    print(f"Installed global sdd-sync into {bin_dir}")
                print(
                    f"Installed global AGY plugin into {plugin_report['target']} "
                    f"(+{len(plugin_report['created'])} created, "
                    f"~{len(plugin_report['updated'])} updated, "
                    f"-{len(plugin_report['pruned'])} pruned, "
                    f"={plugin_report['unchanged_count']} unchanged)"
                )
            return 0
        except RuntimeError as exc:
            print(f"sdd-sync error: {exc}", file=sys.stderr)
            return 2
        finally:
            _rmtree_force(tmp_root)

    try:
        target_root = _resolve_target_root(args.target, allow_non_git=args.allow_non_git)
    except RuntimeError as exc:
        print(f"sdd-sync error: {exc}", file=sys.stderr)
        return 2

    if args.version_info:
        manifest = target_root / VERSION_MANIFEST_REL
        if not manifest.is_file():
            print(f"No SDD version manifest found at {manifest}", file=sys.stderr)
            return 1
        print(manifest.read_text(encoding="utf-8").strip())
        return 0

    # Internal fast path: already handed off to fetched upstream checkout
    if args._from_checkout:
        checkout_dir = Path(args._from_checkout).resolve()
        meta = {
            "commit": args._commit,
            "short_commit": args._commit[:7] if args._commit else None,
            "tag": args._tag,
        }
        try:
            report = _sync_from_checkout(
                source_dir=checkout_dir,
                source_label=args._source_label or str(checkout_dir),
                is_git_checkout=(checkout_dir / ".git").exists(),
                meta=meta,
                target_root=target_root,
                args=args,
            )
        except RuntimeError as exc:
            print(f"sdd-sync error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            _print_summary(report)
        return 0 if report["check"]["status"] in ("passed", "skipped") else 2

    # Resolve source (CLI --source > env > ~/.config/sdd-sync/config.json > default GitHub URL)
    tmp_root = Path(tempfile.mkdtemp(prefix="sdd-sync-"))
    try:
        try:
            checkout_dir, source_label, is_git_checkout, meta = _fetch_upstream_checkout(args, tmp_root)
        except RuntimeError as exc:
            print(f"sdd-sync error: {exc}", file=sys.stderr)
            return 2

        # Delegate to fetched upstream sdd_sync.py if present and different from current file,
        # so future SDD framework layout updates apply automatically without reinstalling the shim.
        upstream_script = checkout_dir / ".agents/scripts/sdd_sync.py"
        current_script = Path(__file__).resolve()
        if (
            upstream_script.is_file()
            and upstream_script.resolve() != current_script
            and _normalize_bytes(upstream_script.read_bytes()) != _normalize_bytes(current_script.read_bytes())
        ):
            forwarded = [
                sys.executable,
                str(upstream_script),
                str(target_root),
                "--_from-checkout",
                str(checkout_dir),
                "--_source-label",
                source_label,
            ]
            if args.ref:
                forwarded.extend(["--ref", args.ref])
            if meta.get("commit"):
                forwarded.extend(["--_commit", str(meta["commit"])])
            if meta.get("tag"):
                forwarded.extend(["--_tag", str(meta["tag"])])
            for flag, enabled in (
                ("--dry-run", args.dry_run),
                ("--force-agents", args.force_agents),
                ("--skip-agents", args.skip_agents),
                ("--no-prune", args.no_prune),
                ("--no-check", args.no_check),
                ("--allow-non-git", args.allow_non_git),
                ("--self-update", args.self_update),
                ("--json", args.json),
            ):
                if enabled:
                    forwarded.append(flag)
            delegated = subprocess.run(forwarded)
            return delegated.returncode

        try:
            report = _sync_from_checkout(
                source_dir=checkout_dir,
                source_label=source_label,
                is_git_checkout=is_git_checkout,
                meta=meta,
                target_root=target_root,
                args=args,
            )
        except RuntimeError as exc:
            print(f"sdd-sync error: {exc}", file=sys.stderr)
            return 2

        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            _print_summary(report)
        return 0 if report["check"]["status"] in ("passed", "skipped") else 2
    finally:
        _rmtree_force(tmp_root)


if __name__ == "__main__":
    raise SystemExit(main())
