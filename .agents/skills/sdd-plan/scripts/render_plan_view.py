#!/usr/bin/env python3
"""Render an SDD Iteration's Markdown Plans, Git Baselines, and visual evidence into a two-level offline HTML review workbench."""
from __future__ import annotations

import argparse
import base64
import fnmatch
import html
import json
import mimetypes
import os
import re
import subprocess
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "plan-view-template.html"
VALID_THEMES = ("auto", "light", "dark")
BASELINE_SUBJECT_RE = re.compile(r"^sdd\((\d{3})\)\[b(\d+)\]:\s*(.+)$")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}


def resolve_iteration_path(root: Path, identity: str) -> Path:
    matches = [
        path for path in (root / ".sdd").glob("*")
        if path.is_dir() and re.fullmatch(r"\d{3}-[a-z][a-z0-9]*(?:-[a-z0-9]+)*", path.name)
        and (path.name == identity or path.name[:3] == identity)
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected one Iteration for {identity!r} under {root / '.sdd'}; found {len(matches)}")
    return matches[0]


def git_run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def inspect_git_baselines(root: Path, iteration: Path) -> tuple[str, str, list[dict[str, str]]]:
    br = git_run(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = br.stdout.strip() if br.returncode == 0 else ""
    hd = git_run(root, "rev-parse", "--verify", "HEAD")
    if hd.returncode != 0:
        return branch, "UNBORN", []
    head = hd.stdout.strip()
    sep, rec = "\x1f", "\x1e"
    res = git_run(root, "log", f"--format=%H{sep}%h{sep}%aI{sep}%s{sep}%b{rec}", "HEAD")
    if res.returncode != 0:
        return branch, head, []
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
                "kind": "baseline",
            })
        elif trailers.get("SDD-Iteration") == iteration.name and "SDD-Rollback-To" in trailers:
            entries.append({
                "id": f"rollback->{trailers['SDD-Rollback-To']}",
                "commit": full_sha,
                "short_commit": short,
                "date": date_iso,
                "subject": subject,
                "plans": "",
                "kind": "rollback",
                "target": trailers["SDD-Rollback-To"],
            })
        else:
            sm = BASELINE_SUBJECT_RE.match(subject)
            if sm and sm.group(1) == iter_num:
                entries.append({
                    "id": f"b{sm.group(2)}",
                    "commit": full_sha,
                    "short_commit": short,
                    "date": date_iso,
                    "subject": subject,
                    "plans": trailers.get("SDD-Plans", ""),
                    "kind": "baseline",
                })
    entries.reverse()
    return branch, head, entries


# ---------------------------------------------------------------------------
# Evidence image discovery & matching (exact paths, brace globs, wildcards)
# ---------------------------------------------------------------------------

def expand_brace_pattern(token: str) -> list[str]:
    m = re.search(r"\{([^{}]+)\}", token)
    if not m:
        return [token]
    prefix, suffix = token[: m.start()], token[m.end() :]
    out: list[str] = []
    for alt in m.group(1).split(","):
        out.extend(expand_brace_pattern(prefix + alt.strip() + suffix))
    return out


def match_evidence_names(text: str, available_names: list[str]) -> list[str]:
    if not text or not available_names:
        return []
    matched: list[str] = []
    seen: set[str] = set()
    # Find tokens ending in image extensions (including brace globs & wildcards)
    tokens = re.findall(r"[A-Za-z0-9_./{},*?-]+\.(?:png|jpg|jpeg|webp|gif|svg)", text, re.I)
    for raw_tok in tokens:
        for expanded in expand_brace_pattern(raw_tok):
            base = Path(expanded).name
            if "*" in base or "?" in base:
                for cand in available_names:
                    if fnmatch.fnmatch(cand.lower(), base.lower()) and cand not in seen:
                        seen.add(cand)
                        matched.append(cand)
            else:
                for cand in available_names:
                    if cand.lower() == base.lower() and cand not in seen:
                        seen.add(cand)
                        matched.append(cand)
    return matched


def build_image_src(img_path: Path, out_dir: Path, *, embed: bool) -> str:
    if embed:
        mime, _ = mimetypes.guess_type(img_path.name)
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        return f"data:{mime or 'image/png'};base64,{b64}"
    try:
        rel = os.path.relpath(img_path.resolve(), out_dir.resolve())
        return Path(rel).as_posix()
    except ValueError:
        return img_path.resolve().as_uri()


# ---------------------------------------------------------------------------
# Markdown & Symbol extraction (supports both v2 and legacy multi-Plan docs)
# ---------------------------------------------------------------------------

def extract_kv(text: str, keys: tuple[str, ...]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key in keys:
        m = re.search(rf"^- {re.escape(key)}:\s*(.+?)\s*$", text, re.M)
        if m:
            out[key] = m.group(1).strip().strip("`")
    return out


def split_sections(text: str, level: int = 2) -> dict[str, str]:
    prefix = "#" * level
    pattern = re.compile(rf"^{prefix}\s+(.+?)\s*$", re.M)
    matches = list(pattern.finditer(text))
    sections: dict[str, str] = {}
    for idx, match in enumerate(matches):
        title = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sections[title] = text[start:end].strip()
    return sections


def find_section(sections: dict[str, str], *needles: str) -> str:
    for title, body in sections.items():
        low = title.lower()
        if any(n.lower() in low for n in needles):
            return body
    return ""


def parse_markdown_tables(text: str) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines) - 1:
        if "|" in lines[i] and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]*$", lines[i + 1]):
            headers = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            rows: list[dict[str, str]] = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                while len(cells) < len(headers):
                    cells.append("")
                rows.append(dict(zip(headers, cells[: len(headers)])))
                j += 1
            tables.append({"headers": headers, "rows": rows})
            i = j
        else:
            i += 1
    return tables


def parse_code_blocks(text: str) -> list[tuple[str, str]]:
    return [
        (m.group(1).strip().lower(), m.group(2).strip())
        for m in re.finditer(r"```([a-zA-Z0-9_-]*)\s*\r?\n(.*?)```", text, re.S)
    ]


def infer_symbol_kind(name: str, file_path: str) -> tuple[str, str]:
    explicit = re.match(r"^(class|fn|func|method|var|const|prop|ui|component|route|api|cfg|type|struct)\s+(.+)$", name.strip(), re.I)
    if explicit:
        k = explicit.group(1).lower()
        norm = {"func": "fn", "method": "fn", "const": "var", "prop": "var", "component": "ui", "api": "route", "struct": "class", "type": "class"}.get(k, k)
        return norm, explicit.group(2).strip()
    clean = name.strip().strip("`")
    low_f = file_path.lower()
    if ":root" in clean or "css" in clean.lower() or low_f.endswith(".css"):
        return "var", clean
    if low_f.endswith(".tsx") and re.match(r"^[A-Z][A-Za-z0-9]+$", clean):
        return "ui", clean
    if "/routers/" in low_f or clean.startswith("/api/"):
        return "route", clean
    if re.match(r"^[A-Z][A-Za-z0-9_]+$", clean):
        return "class", clean
    if clean.isupper():
        return "var", clean
    return "fn", clean


def parse_symbol_entries(raw_lines: list[str], file_path: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for raw in raw_lines:
        line = raw.strip()
        if not line or line.startswith(("File:", "Module:", "Symbols:")):
            continue
        parts = re.split(r"\s+(?:—|--|-)\s+", line, maxsplit=1)
        if len(parts) == 2:
            kind, name = infer_symbol_kind(parts[0], file_path)
            items.append({"kind": kind, "name": name, "desc": parts[1].strip()})
        elif "/" in line and len(line) < 160:
            for tok in [t.strip().strip("`") for t in line.split("/") if t.strip()]:
                kind, name = infer_symbol_kind(tok, file_path)
                items.append({"kind": kind, "name": name, "desc": ""})
        else:
            kind, name = infer_symbol_kind(line, file_path)
            items.append({"kind": kind, "name": name, "desc": ""})
    return items


def infer_subgraph_kind(label: str, has_parent: bool) -> str:
    if has_parent:
        return "layer"
    low = label.lower()
    if any(k in low for k in ("外部", "上游", "数据源", "第三方", "external", "upstream", "source")):
        return "external"
    if any(k in low for k in ("客户端", "消费端", "桌面端", "前端", "终端", "client", "frontend", "desktop", "browser")):
        return "client"
    return "system"


def parse_mermaid_flow(src: str, title: str = "End-to-End Flow") -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    subgraphs: list[dict[str, Any]] = []
    sg_stack: list[dict[str, Any]] = []
    node_maps: dict[str, list[str]] = {}
    node_plans: dict[str, str] = {}
    direction = "LR"
    dir_m = re.search(r"^(?:flowchart|graph)\s+(LR|RL|TD|TB|BT)", src, re.M)
    if dir_m:
        direction = dir_m.group(1)

    def normalize_label(raw_lbl: str) -> str:
        lbl = re.sub(r"<br\s*/?>", "\n", raw_lbl.strip(), flags=re.I)
        return lbl.strip()

    def register_node(token: str) -> str:
        token = token.strip()
        shape = "rect"
        nid = ""
        label: str | None = None
        patterns: list[tuple[str, str]] = [
            ("cylinder", r'^([A-Za-z0-9_-]+)\s*\[\("([^"]+)"\)\]$'),
            ("cylinder", r'^([A-Za-z0-9_-]+)\s*\[\(([^)]+)\)\]$'),
            ("stadium", r'^([A-Za-z0-9_-]+)\s*\(\["([^"]+)"\]\)$'),
            ("stadium", r'^([A-Za-z0-9_-]+)\s*\(\[([^\]]+)\]\)$'),
            ("diamond", r'^([A-Za-z0-9_-]+)\s*\{\{"([^"]+)"\}\}$'),
            ("diamond", r'^([A-Za-z0-9_-]+)\s*\{"([^"]+)"\}$'),
            ("diamond", r'^([A-Za-z0-9_-]+)\s*\{([^}]+)\}$'),
            ("rect", r'^([A-Za-z0-9_-]+)\s*\["([^"]+)"\]$'),
            ("rect", r'^([A-Za-z0-9_-]+)\s*\[([^\]]+)\]$'),
            ("rect", r'^([A-Za-z0-9_-]+)\s*\("([^"]+)"\)$'),
            ("rect", r'^([A-Za-z0-9_-]+)\s*\(([^)]+)\)$'),
            ("rect", r'^([A-Za-z0-9_-]+)$'),
        ]
        for cand_shape, pat in patterns:
            m = re.match(pat, token)
            if m:
                nid = m.group(1)
                shape = cand_shape
                label = m.group(2) if m.lastindex and m.lastindex >= 2 else None
                break
        if not nid:
            nid = re.sub(r"[^A-Za-z0-9_-]", "_", token)[:24] or "node"
            label = token

        if nid not in nodes:
            nodes[nid] = {"id": nid, "label": normalize_label(label) if label else nid, "shape": shape}
        else:
            if label:
                nodes[nid]["label"] = normalize_label(label)
            if shape != "rect":
                nodes[nid]["shape"] = shape
        if sg_stack:
            cur_sg = sg_stack[-1]
            if nid not in cur_sg["nodes"]:
                cur_sg["nodes"].append(nid)
        return nid

    arrow_re = re.compile(
        r"\s*(-->\|[^|]*\||-\.->\|[^|]*\||==>\|[^|]*\||--\s+[^-\n]+?\s+-->|-\.\s+[^.\n]+?\s+\.->|-->|-\.->|==>)\s*"
    )

    for raw_line in src.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("%%"):
            map_m = re.match(r"^%%\s*map\s*:\s*([A-Za-z0-9_-]+)\s*(?:->|:)\s*(.+)$", line, re.I)
            if map_m:
                nid = map_m.group(1)
                fpaths = [p.strip().strip("`") for p in re.split(r"[,;，；]", map_m.group(2)) if p.strip()]
                if fpaths:
                    node_maps.setdefault(nid, []).extend(fpaths)
            plan_m = re.match(r"^%%\s*plan\s*:\s*([A-Za-z0-9_-]+)\s*(?:->|:)\s*(P\d+)\b", line, re.I)
            if plan_m:
                node_plans[plan_m.group(1)] = plan_m.group(2).upper()
            continue
        if re.match(r"^(flowchart|graph|style|classDef|class|linkStyle|click|direction)\b", line):
            continue
        sg_m = re.match(r'^subgraph\s+(?:([A-Za-z0-9_-]+)\s*\[(?:"([^"]+)"|([^\]]+))\]|"([^"]+)"|(.+))$', line)
        if sg_m:
            sg_id = sg_m.group(1) or f"sg_{len(subgraphs) + 1}"
            sg_label = next((g for g in sg_m.groups()[1:] if g), sg_id).strip().strip('"')
            parent_id = sg_stack[-1]["id"] if sg_stack else ""
            sg_entry: dict[str, Any] = {
                "id": sg_id,
                "label": sg_label,
                "kind": infer_subgraph_kind(sg_label, bool(parent_id)),
                "nodes": [],
            }
            if parent_id:
                sg_entry["parent"] = parent_id
            subgraphs.append(sg_entry)
            sg_stack.append(sg_entry)
            continue
        if line == "end":
            if sg_stack:
                sg_stack.pop()
            continue

        parts = arrow_re.split(line)
        if len(parts) >= 3:
            idx = 0
            while idx + 2 < len(parts):
                left_id = register_node(parts[idx])
                arrow = parts[idx + 1]
                right_id = register_node(parts[idx + 2])
                lbl = ""
                lbl_pipe = re.search(r"\|([^|]+)\|", arrow)
                if lbl_pipe:
                    lbl = lbl_pipe.group(1).strip()
                else:
                    lbl_mid = re.match(r"^(?:--|\-\.)\s+(.+?)\s+(?:-->|\.->)$", arrow.strip())
                    if lbl_mid:
                        lbl = lbl_mid.group(1).strip()
                edges.append({
                    "from": left_id,
                    "to": right_id,
                    "label": lbl,
                    "dashed": "-." in arrow,
                })
                idx += 2
        elif re.match(r"^[A-Za-z0-9_-]+\s*[\[\(\{]", line):
            register_node(line)

    for nid, fpaths in node_maps.items():
        if nid in nodes:
            nodes[nid]["files"] = list(dict.fromkeys(fpaths))
    for nid, pid in node_plans.items():
        if nid in nodes:
            nodes[nid]["plan_id"] = pid

    # Keep any subgraph that owns nodes directly OR via descendant subgraphs
    children_by_parent: dict[str, list[dict[str, Any]]] = {}
    for sg in subgraphs:
        if sg.get("parent"):
            children_by_parent.setdefault(sg["parent"], []).append(sg)

    def has_any_nodes(sg: dict[str, Any]) -> bool:
        if sg["nodes"]:
            return True
        return any(has_any_nodes(ch) for ch in children_by_parent.get(sg["id"], []))

    out: dict[str, Any] = {
        "title": title,
        "direction": direction,
        "nodes": list(nodes.values()),
        "edges": edges,
        "raw": src,
    }
    kept_sgs = [sg for sg in subgraphs if has_any_nodes(sg)]
    if kept_sgs:
        out["subgraphs"] = kept_sgs
    return out


def enrich_flow_with_changes(flow: dict[str, Any], files: list[dict[str, Any]]) -> dict[str, Any]:
    """Attach matched changed files, op (NEW/MOD/DEL), and symbols onto architecture diagram nodes."""
    if not flow or not files:
        return flow
    op_rank = {"NEW": 3, "DEL": 2, "MOD": 1}

    def resolve_file_entry(spec: str) -> dict[str, Any] | None:
        spec_l = spec.strip().lower().replace("\\", "/")
        for f in files:
            fp = str(f.get("path", "")).lower().replace("\\", "/")
            if fp == spec_l or fp.endswith("/" + spec_l):
                return f
        return None

    for node in flow.get("nodes", []):
        explicit_specs: list[str] = []
        if isinstance(node.get("files"), list) and node["files"]:
            explicit_specs = [str(x) for x in node["files"] if x]
        elif node.get("file"):
            explicit_specs = [str(node["file"])]

        if explicit_specs:
            matched_objs: list[dict[str, Any]] = []
            resolved_paths: list[str] = []
            for spec in explicit_specs:
                fobj = resolve_file_entry(spec)
                if fobj:
                    matched_objs.append(fobj)
                    resolved_paths.append(str(fobj["path"]))
                else:
                    resolved_paths.append(spec)
            node["files"] = list(dict.fromkeys(resolved_paths))
            node["file"] = node["files"][0]
            if matched_objs:
                best_op = max((str(f.get("op", "MOD")) for f in matched_objs), key=lambda o: op_rank.get(o, 0))
                node.setdefault("change_op", best_op)
                if not node.get("file_role") and matched_objs[0].get("role"):
                    node["file_role"] = matched_objs[0]["role"]
                if not node.get("symbols"):
                    agg_syms: list[dict[str, Any]] = []
                    seen_s: set[str] = set()
                    for f in matched_objs:
                        for sym in f.get("symbols", []):
                            key = f"{sym.get('kind','')}:{sym.get('name','')}"
                            if key not in seen_s:
                                seen_s.add(key)
                                agg_syms.append(sym)
                    if agg_syms:
                        node["symbols"] = agg_syms[:6]
            continue

        if node.get("plan_id"):
            continue
        label_l = str(node.get("label", "")).lower()
        tokens = set(re.findall(r"[a-z0-9_./-]{3,}", label_l))
        best_score = 0
        best_file: dict[str, Any] | None = None
        for f in files:
            fpath = str(f.get("path", ""))
            fpath_l = fpath.lower()
            fname = Path(fpath).name.lower()
            stem = Path(fpath).stem.lower()
            score = 0
            parts = fpath_l.split("/")
            for k in range(min(3, len(parts)), 0, -1):
                suffix = "/".join(parts[-k:])
                if len(suffix) >= 5 and suffix in label_l:
                    score = max(score, 90 + k * 5)
            if fname and len(fname) >= 5 and fname in label_l:
                score = max(score, 85)
            for sym in f.get("symbols", []):
                sname = str(sym.get("name", "")).strip().lower()
                if len(sname) >= 4 and re.search(rf"(?<![a-z0-9_]){re.escape(sname)}(?![a-z0-9_])", label_l):
                    score = max(score, 80)
            if len(stem) >= 4 and stem not in ("main", "index", "init", "test", "utils", "types", "styles"):
                if re.search(rf"(?<![a-z0-9_]){re.escape(stem)}(?![a-z0-9_])", label_l):
                    score = max(score, 65)
                elif stem in tokens:
                    score = max(score, 60)
            if score > best_score:
                best_score = score
                best_file = f
        if best_file and best_score >= 60:
            node["change_op"] = best_file.get("op", "MOD")
            node["file"] = best_file.get("path", "")
            node["files"] = [best_file.get("path", "")]
            if best_file.get("role"):
                node["file_role"] = best_file["role"]
            syms = best_file.get("symbols", [])
            if syms:
                node["symbols"] = syms[:6]
    return flow


def parse_change_tree_block(tree_text: str, default_plan: str = "", default_op: str = "NEW") -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    dir_stack: list[tuple[int, str]] = []
    first_nonempty = next((l.strip() for l in tree_text.splitlines() if l.strip()), "")
    if re.match(r"^(File|Module|Symbols|Meaning|Impact|Pros|Cons|Notes|Expected|Actual):", first_nonempty):
        return []
    for raw in tree_text.splitlines():
        if not raw.strip():
            continue
        m = re.match(r"^([│├└─\s]*)(.*)$", raw)
        if not m:
            continue
        prefix, rest = m.group(1), m.group(2).strip()
        if not rest or rest.startswith("#"):
            continue
        depth = len(prefix)
        op_m = re.match(r"^\[(NEW|MOD|DEL|ADD|UPDATE|REMOVE)\]\s+(.+)$", rest, re.I)
        op = default_op
        if op_m:
            raw_op = op_m.group(1).upper()
            op = {"ADD": "NEW", "UPDATE": "MOD", "REMOVE": "DEL"}.get(raw_op, raw_op)
            rest = op_m.group(2).strip()
        desc_parts = re.split(r"\s+(?:—|--|-)\s+", rest, maxsplit=1)
        item_name = desc_parts[0].strip().strip("`")
        desc = desc_parts[1].strip() if len(desc_parts) > 1 else ""
        if not item_name or item_name.startswith("<") or (" " in item_name and "/" not in item_name):
            continue
        if item_name.endswith("/"):
            while dir_stack and dir_stack[-1][0] >= depth:
                dir_stack.pop()
            dir_stack.append((depth, item_name.rstrip("/")))
            continue
        while dir_stack and dir_stack[-1][0] >= depth:
            dir_stack.pop()
        if "/" in item_name:
            full_path = item_name
            if dir_stack and not item_name.startswith(dir_stack[0][1] + "/"):
                full_path = "/".join([d for _, d in dir_stack] + [item_name])
        else:
            full_path = "/".join([d for _, d in dir_stack] + [item_name]) if dir_stack else item_name
        if "." not in Path(full_path).name and Path(full_path).name not in ("Dockerfile", "Makefile", "LICENSE"):
            continue
        files.append({
            "path": full_path,
            "op": op,
            "role": desc,
            "symbols": [],
            "plan": default_plan,
        })
    return files


def infer_check_modality(check_text: str, evidence: str) -> str:
    txt = (check_text + " " + evidence).lower()
    if any(k in txt for k in ("pytest", "单元测试", "unit test")):
        return "后端单测"
    if any(k in txt for k in ("cargo", "rust")):
        return "Rust / 编译"
    if any(k in txt for k in ("端到端", "联调", "sse", "e2e")):
        return "E2E 联调"
    if any(k in txt for k in ("视觉", "设计稿", "ui-final")):
        return "UI 视觉对照"
    if any(k in txt for k in ("实机", "win+d", "鼠标穿透", "托盘", "重启")):
        return "桌面实机"
    if any(k in txt for k in ("vite", "tsc", "typescript", "构建", "build")):
        return "前端构建"
    if any(k in txt for k in ("cli", "remind.py")):
        return "CLI 冒烟"
    return "集成验证"


def parse_tasks(text: str, available_evidence: list[str]) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^\s*-\s+\[([ xX])\]\s+(T\d+)\s*(?:—|-|:)?\s*(.+?)\s*$", lines[i])
        if m:
            done = m.group(1).lower() == "x"
            tid = m.group(2)
            title = m.group(3).strip()
            block_lines: list[str] = []
            j = i + 1
            while j < len(lines):
                if re.match(r"^\s*-\s+\[[ xX]\]\s+T\d+", lines[j]) or re.match(r"^##\s+", lines[j]):
                    break
                block_lines.append(lines[j])
                j += 1
            block = "\n".join(block_lines)
            obj_m = re.search(r"Objective:\s*(.+)", block)
            notes_m = re.search(r"Notes:\s*(.+?)(?=\n\s*(?:Evidence|Changed files|Actual):|\n\s*```|\Z)", block, re.S)
            notes = re.sub(r"\s+", " ", notes_m.group(1)).strip() if notes_m else ""
            ev_ref_m = re.search(r"Evidence:\s*(.+?)(?=\n\s*(?:Changed files|Actual):|\n\s*```|\Z)", block, re.S)
            ev_ref = re.sub(r"\s+", " ", ev_ref_m.group(1)).strip() if ev_ref_m else ""
            images = match_evidence_names(block, available_evidence)
            tasks.append({
                "id": tid,
                "title": title,
                "done": done,
                "objective": obj_m.group(1).strip() if obj_m else "",
                "notes": notes,
                "evidence_ref": ev_ref,
                "images": images,
                "checks": [],
            })
            i = j
        else:
            i += 1
    return tasks


def extract_bullets(md: str, heading_needle: str | None = None) -> list[str]:
    if not md:
        return []
    lines = md.splitlines()
    inside = heading_needle is None
    out: list[str] = []
    for line in lines:
        if re.match(r"^#{2,4}\s+", line):
            if heading_needle is not None:
                inside = heading_needle.lower() in line.lower()
            continue
        if inside and re.match(r"^\s*[-*]\s+", line):
            item = re.sub(r"^\s*[-*]\s+", "", line).strip()
            if item and not item.lower().startswith("none"):
                out.append(item)
    return out


def parse_plan_file(path: Path, available_evidence: list[str]) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    title_m = re.search(r"^#\s+(.+?)\s*$", text, re.M)
    raw_title = title_m.group(1).strip() if title_m else path.stem
    short_title = re.sub(r"^Plan\s+\d+\s*[—-]\s*", "", raw_title)
    short_title = re.sub(r"\s*\(Agent Execution Spec.*\)$", "", short_title).strip()
    meta = extract_kv(
        text,
        ("Plan ID", "Iteration", "Plan mode", "Wave / Target Baseline", "Status", "Depends on", "Requirement IDs", "Baseline commit"),
    )
    plan_id = meta.get("Plan ID") or path.stem
    sections = split_sections(text, level=2)
    goal_body = find_section(sections, "goal")
    scope_body = find_section(sections, "scope") or goal_body
    impact_body = find_section(sections, "impact")
    decision_body = find_section(sections, "decision")
    task_body = find_section(sections, "task")
    val_body = find_section(sections, "validation")
    risk_body = find_section(sections, "risk")
    approval_body = find_section(sections, "approval") or risk_body
    approval_kv = extract_kv(approval_body or text, ("Status", "Approved by", "Approval date", "Baseline commit", "Notes"))

    goal_prose = re.split(r"^###\s+(?:Requirement Mapping|Scope Boundary)", goal_body, flags=re.M)[0].strip()
    in_scope = extract_bullets(scope_body, "in scope")
    out_scope = extract_bullets(scope_body, "out of scope")

    impact_map: dict[str, dict[str, Any]] = {}

    def merge_file(entry: dict[str, Any]) -> None:
        key = entry["path"]
        if key in impact_map:
            ex = impact_map[key]
            if entry.get("role") and not ex.get("role"):
                ex["role"] = entry["role"]
            if entry.get("symbols"):
                seen = {(s["name"], s["desc"]) for s in ex["symbols"]}
                for sym in entry["symbols"]:
                    if (sym["name"], sym["desc"]) not in seen:
                        ex["symbols"].append(sym)
                        seen.add((sym["name"], sym["desc"]))
            if entry.get("op") in ("NEW", "DEL") and ex.get("op") == "MOD":
                ex["op"] = entry["op"]
        else:
            impact_map[key] = dict(entry)

    for tbl in parse_markdown_tables(impact_body):
        hdrs = [h.lower() for h in tbl["headers"]]
        if any("file" in h for h in hdrs):
            for row in tbl["rows"]:
                file_col = next((v for k, v in row.items() if "file" in k.lower()), "").strip("` ")
                if not file_col or file_col.lower() in ("tbd", "path/to/file"):
                    continue
                op_col = next((v for k, v in row.items() if k.lower() in ("op", "change type", "action")), "MOD").upper()
                if op_col not in ("NEW", "MOD", "DEL"):
                    op_col = "MOD"
                role_col = next((v for k, v in row.items() if "module" in k.lower() or "role" in k.lower() or "change" in k.lower()), "")
                sym_col = next((v for k, v in row.items() if "symbol" in k.lower()), "") or next(
                    (v for k, v in row.items() if "section" in k.lower() and "module" not in k.lower()), ""
                )
                syms = parse_symbol_entries(re.split(r"[；;]", sym_col), file_col) if sym_col else []
                merge_file({
                    "path": file_col,
                    "op": op_col,
                    "role": role_col,
                    "symbols": syms,
                    "plan": plan_id,
                })

    for lang, code in parse_code_blocks(impact_body):
        if lang not in ("", "text", "tree"):
            continue
        fm = re.search(r"^File:\s*(.+)$", code, re.M)
        if fm:
            fpath = fm.group(1).strip().strip("`")
            if fpath and fpath != "path/to/file":
                mod_m = re.search(r"^Module:\s*(.+)$", code, re.M)
                sym_block = code.split("Symbols:", 1)[1].splitlines() if "Symbols:" in code else []
                syms = parse_symbol_entries(sym_block, fpath)
                merge_file({
                    "path": fpath,
                    "op": "NEW",
                    "role": mod_m.group(1).strip() if mod_m else "",
                    "symbols": syms,
                    "plan": plan_id,
                })
        else:
            for item in parse_change_tree_block(code, default_plan=plan_id, default_op="NEW"):
                merge_file(item)

    plan_files = sorted(impact_map.values(), key=lambda x: x["path"])
    flows = [
        enrich_flow_with_changes(
            parse_mermaid_flow(code, title=f"{plan_id} · {short_title}"),
            plan_files,
        )
        for lang, code in parse_code_blocks(text)
        if lang == "mermaid"
    ]

    checks: list[dict[str, str]] = []
    for tbl in parse_markdown_tables(val_body):
        hdrs = [h.lower() for h in tbl["headers"]]
        if any("check id" in h for h in hdrs):
            for row in tbl["rows"]:
                cid = next((v for k, v in row.items() if "check id" in k.lower()), "")
                if not cid or cid.lower() == "tbd":
                    continue
                tier_raw = next((v for k, v in row.items() if "tier" in k.lower()), "G1")
                tier_m = re.search(r"\b(G[123])\b", tier_raw)
                chk_txt = next((v for k, v in row.items() if k.lower() in ("check", "check / command")), "")
                ev_txt = next((v for k, v in row.items() if "evidence" in k.lower()), "")
                checks.append({
                    "check_id": cid,
                    "req_id": next((v for k, v in row.items() if "requirement" in k.lower()), ""),
                    "task_id": next((v for k, v in row.items() if "task" in k.lower()), ""),
                    "check": chk_txt,
                    "tier": tier_m.group(1) if tier_m else "G1",
                    "modality": infer_check_modality(chk_txt, ev_txt),
                    "evidence": ev_txt,
                    "impact": next((v for k, v in row.items() if "impact" in k.lower() or "escalation" in k.lower()), ""),
                    "plan": plan_id,
                })

    commands = [
        line.strip("- ").strip()
        for line in (find_section(split_sections(val_body, 3), "command") or "").splitlines()
        if line.strip().startswith("-")
    ]
    tasks = parse_tasks(task_body, available_evidence)
    task_map = {t["id"]: t for t in tasks}
    for chk in checks:
        for tid in re.findall(r"T\d+", chk.get("task_id", "")):
            if tid in task_map:
                task_map[tid]["checks"].append(chk)

    # Plan-level evidence images referenced in Validation / Implementation evidence
    plan_images = match_evidence_names(val_body + "\n" + task_body, available_evidence)
    # Also associate Check-specific images logged in Implementation evidence (e.g. `V2 ... evidence/foo.png`) onto matching Tasks
    impl_ev_sec = find_section(split_sections(val_body, 3), "implementation evidence") or ""
    if impl_ev_sec and available_evidence:
        # Split into Check-scoped chunks by `V1` / `V2` / `V3` / `V4`
        v_chunks = re.split(r"(?=\bV\d+\b)", impl_ev_sec)
        for chunk in v_chunks:
            vm = re.match(r"^(V\d+)\b", chunk.strip())
            if not vm:
                continue
            cid = vm.group(1)
            c_imgs = match_evidence_names(chunk, available_evidence)
            if not c_imgs:
                continue
            for chk in checks:
                if chk["check_id"] == cid:
                    for tid in re.findall(r"T\d+", chk.get("task_id", "")):
                        if tid in task_map:
                            for img in c_imgs:
                                if img not in task_map[tid]["images"]:
                                    task_map[tid]["images"].append(img)

    open_decisions: list[dict[str, str]] = []
    confirmed_decisions: list[dict[str, str]] = []
    for m in re.finditer(r"^####\s+(OD-\d+)\s*(?:—|-)?\s*(.+?)\s*$", decision_body, re.M):
        od_id, od_title = m.group(1), m.group(2).strip()
        start = m.end()
        nxt = re.search(r"^#{2,4}\s+", decision_body[start:], re.M)
        chunk = decision_body[start : start + nxt.start()] if nxt else decision_body[start:]
        q = re.search(r"- Decision question:\s*(.+)", chunk)
        rec = re.search(r"- Recommendation:\s*(.+)", chunk)
        st = re.search(r"- Status:\s*(.+)", chunk)
        res_m = re.search(r"- Resolution:\s*(.+)", chunk)
        opts = re.findall(r"- (Option [A-Z]\s*(?:—|-)\s*.+)", chunk)
        status_str = st.group(1).strip() if st else "Open"
        if any(tok in status_str.lower() for tok in ("resolved", "closed", "confirmed")):
            confirmed_decisions.append({
                "id": od_id,
                "choice": od_title,
                "source": f"{plan_id} · {status_str}",
                "reason": res_m.group(1).strip() if res_m else (rec.group(1).strip() if rec else status_str),
            })
        else:
            open_decisions.append({
                "id": od_id,
                "question": q.group(1).strip() if q else od_title,
                "options": "；".join(o.strip() for o in opts),
                "recommendation": rec.group(1).strip() if rec else "",
                "blocking": "Yes",
                "plan": plan_id,
            })

    for m in re.finditer(r"^####\s+Confirmed Decision Record\s*(?:—|-)\s*(.+?)\s*$", decision_body, re.M):
        start = m.end()
        nxt = re.search(r"^#{2,4}\s+", decision_body[start:], re.M)
        chunk = decision_body[start : start + nxt.start()] if nxt else decision_body[start:]
        ckv = extract_kv(chunk, ("Decision ID", "Confirmed choice", "Source", "Date", "Reason"))
        cid = ckv.get("Decision ID") or m.group(1).strip()
        if cid and cid.lower() != "none yet":
            confirmed_decisions.append({
                "id": cid,
                "choice": ckv.get("Confirmed choice", ""),
                "source": " · ".join(filter(None, [ckv.get("Source", ""), ckv.get("Date", "")])),
                "reason": ckv.get("Reason", ""),
            })

    return {
        "file": path.name,
        "id": plan_id,
        "title": raw_title,
        "short_title": short_title,
        "wave": meta.get("Wave / Target Baseline", ""),
        "status": meta.get("Status", "Planned"),
        "depends_on": meta.get("Depends on", "None"),
        "requirements": meta.get("Requirement IDs", ""),
        "approval_notes": approval_kv.get("Notes", ""),
        "goal_prose": goal_prose,
        "in_scope": in_scope,
        "out_scope": out_scope,
        "files": sorted(impact_map.values(), key=lambda x: x["path"]),
        "flows": flows,
        "open_decisions": open_decisions,
        "confirmed_decisions": confirmed_decisions,
        "risks": extract_bullets(risk_body),
        "tasks": tasks,
        "checks": checks,
        "commands": commands,
        "images": plan_images,
        "raw_markdown": text,
    }


def extract_inline_scope(md: str, label_pattern: str) -> list[str]:
    if not md:
        return []
    m = re.search(rf"^\s*[-*]\s+\*\*(?:{label_pattern})[^*]*\*\*[：:]\s*(.+)$", md, re.M | re.I)
    if not m:
        return []
    raw = m.group(1).strip()
    if not raw or raw.lower().startswith("none") or raw.startswith("<"):
        return []
    return [part.strip() for part in re.split(r"[；;]", raw) if part.strip()]


def extract_narrative_pillars(why_text: str, requirements: list[dict[str, str]], plans: list[dict[str, Any]]) -> dict[str, Any]:
    prob_m = re.search(r"-\s+\*\*(?:Problem|问题)[^*]*\*\*[：:]\s*(.+)", why_text, re.I)
    sol_m = re.search(r"-\s+\*\*(?:Solution|Overall solution|Core approach|整体解决思路|核心思路)[^*]*\*\*[：:]\s*(.+)", why_text, re.I)
    if prob_m or sol_m:
        problem = prob_m.group(1).strip() if prob_m else ""
        solution = sol_m.group(1).strip() if sol_m else ""
    else:
        goal_para = why_text.split("\n\n")[0].strip() if why_text else ""
        sents = [s.strip() for s in re.split(r"(?<=。)", goal_para) if s.strip()]
        problem = sents[0] if sents else goal_para
        solution = " ".join(sents[1:]) if len(sents) > 1 else "；".join(f"{p['id']} {p['short_title']}" for p in plans)
    return {"problem": problem, "solution": solution}


def collect_iteration_data(root: Path, iteration: Path, out_dir: Path, *, embed_images: bool = False) -> dict[str, Any]:
    index_path = iteration / "plan-index.md"
    if not index_path.is_file():
        raise ValueError(f"plan-index.md not found in {iteration}")
    index_text = index_path.read_text(encoding="utf-8")
    sections = split_sections(index_text, level=2)

    meta = extract_kv(
        index_text,
        ("Iteration", "Plan mode", "Created at", "Status", "Owner", "Branch", "Base branch", "Base commit", "Active wave"),
    )
    approval_sec = find_section(sections, "approval")
    approval = extract_kv(approval_sec or index_text, ("Current wave", "Status", "Approved by", "Approval date", "Locked baselines", "Notes"))

    brief_sec = find_section(sections, "human review brief")
    brief_subs = split_sections(brief_sec, level=3) if brief_sec else {}

    if brief_sec:
        why_text = find_section(brief_subs, "problem", "问题", "why") or brief_sec
        scope_src = why_text + "\n" + find_section(sections, "scope")
    else:
        goal_part = re.split(r"^###\s+Requirement Baseline", find_section(sections, "goal"), flags=re.M)[0].strip()
        scope_src = find_section(sections, "scope")
        why_text = goal_part

    in_scope = (
        extract_bullets(scope_src, "in scope")
        or extract_bullets(scope_src, "包含")
        or extract_inline_scope(scope_src, r"in scope|包含")
    )
    out_scope = (
        extract_bullets(scope_src, "out of scope")
        or extract_bullets(scope_src, "不做")
        or extract_inline_scope(scope_src, r"out of scope|明确不做|不做")
    )
    dec_text = find_section(brief_subs, "拍板", "decision") or find_section(sections, "decision")
    val_text = find_section(brief_subs, "验收路书", "verify") or find_section(sections, "validation")

    index_flows = [
        parse_mermaid_flow(code, title="整体方案流")
        for lang, code in parse_code_blocks(index_text)
        if lang == "mermaid"
    ]

    # Collect evidence images under .sdd/<iteration>/evidence/
    evidence_dir = iteration / "evidence"
    evidence_map: dict[str, dict[str, str]] = {}
    if evidence_dir.is_dir():
        for p in sorted(evidence_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                evidence_map[p.name] = {
                    "name": p.name,
                    "src": build_image_src(p, out_dir, embed=embed_images),
                }
    available_evidence = list(evidence_map.keys())

    plan_catalog: list[dict[str, str]] = []
    requirements: list[dict[str, str]] = []
    index_open_decisions: list[dict[str, str]] = []
    confirmed_decisions: list[dict[str, str]] = []

    for tbl in parse_markdown_tables(index_text):
        hdrs_l = [h.lower() for h in tbl["headers"]]
        if any("plan id" in h for h in hdrs_l):
            plan_catalog.extend(tbl["rows"])
        elif any("requirement id" in h for h in hdrs_l):
            for r in tbl["rows"]:
                rid = next((v for k, v in r.items() if "requirement id" in k.lower()), "")
                if rid and rid.lower() != "tbd":
                    tier_raw = next((v for k, v in r.items() if "tier" in k.lower()), "G1")
                    tm = re.search(r"\b(G[123])\b", tier_raw)
                    requirements.append({
                        "id": rid,
                        "requirement": next((v for k, v in r.items() if k.lower() in ("requirement", "requirement / source")), ""),
                        "tier": tm.group(1) if tm else "G1",
                        "reason": next((v for k, v in r.items() if "reason" in k.lower()), ""),
                    })
        elif any("decision id" in h for h in hdrs_l):
            is_confirmed = any("选定" in h or "confirmed" in h or "来源" in h for h in hdrs_l)
            for r in tbl["rows"]:
                did = next((v for k, v in r.items() if "decision id" in k.lower()), "")
                if not did or did.lower() in ("none", "-"):
                    continue
                if is_confirmed:
                    confirmed_decisions.append({
                        "id": did,
                        "choice": next((v for k, v in r.items() if "选定" in k or "choice" in k.lower()), ""),
                        "source": next((v for k, v in r.items() if "来源" in k or "source" in k.lower()), ""),
                        "reason": next((v for k, v in r.items() if "理由" in k or "reason" in k.lower()), ""),
                    })
                else:
                    index_open_decisions.append({
                        "id": did,
                        "question": next((v for k, v in r.items() if "决定" in k or "question" in k.lower()), ""),
                        "options": next((v for k, v in r.items() if "方案" in k or "option" in k.lower()), ""),
                        "recommendation": next((v for k, v in r.items() if "推荐" in k or "recommend" in k.lower()), ""),
                        "blocking": next((v for k, v in r.items() if "阻塞" in k or "block" in k.lower()), "No"),
                    })

    for m in re.finditer(r"^\s*-\s+`?(CD-\d+)`?\s*[：:]\s*(.+?)\s*$", dec_text, re.M):
        cd_id, body = m.group(1), m.group(2).strip()
        if not any(d["id"] == cd_id for d in confirmed_decisions):
            confirmed_decisions.append({"id": cd_id, "choice": body, "source": "Plan Index", "reason": ""})

    plans_dir = iteration / "plans"
    plans = [parse_plan_file(p, available_evidence) for p in (sorted(plans_dir.glob("*.md")) if plans_dir.is_dir() else [])]

    for p in plans:
        cat = next((c for c in plan_catalog if (c.get("Plan ID") or "").strip() == p["id"]), None)
        p["summary_outcome"] = (
            (cat.get("Main outcome") or cat.get("Outcome") or cat.get("Wave objective") or cat.get("本波目标") or "")
            if cat else ""
        )

    seen_od = {d["id"] for d in index_open_decisions}
    conf_by_id = {d["id"]: d for d in confirmed_decisions}
    for p in plans:
        for d in p["open_decisions"]:
            if d["id"] not in seen_od:
                index_open_decisions.append(d)
                seen_od.add(d["id"])
        for c in p["confirmed_decisions"]:
            if c["id"] in conf_by_id:
                ex = conf_by_id[c["id"]]
                if c.get("reason") and not ex.get("reason"):
                    ex["reason"] = c["reason"]
                if c.get("source") and ex.get("source") == "Plan Index":
                    ex["source"] = c["source"]
            else:
                confirmed_decisions.append(c)
                conf_by_id[c["id"]] = c

    all_files_map: dict[str, dict[str, Any]] = {}
    for lang, code in parse_code_blocks(find_section(brief_subs, "变更树", "change tree") or brief_sec):
        if lang in ("", "text", "tree"):
            for f in parse_change_tree_block(code, default_plan="Index"):
                all_files_map[f["path"]] = f
    for p in plans:
        for f in p["files"]:
            all_files_map[f["path"]] = f

    all_checks = [c for p in plans for c in p["checks"]]
    min_criteria = [
        re.sub(r"^\s*\d+\.\s+", "", l).strip()
        for l in val_text.splitlines()
        if re.match(r"^\s*\d+\.\s+", l)
    ]
    verify_order_m = re.search(r"(?:Verification order|Verify order|验证顺序)[：:]\s*(.+)", val_text, re.I)
    verify_order = verify_order_m.group(1).strip() if verify_order_m else ""

    verify_info: dict[str, str] = {"present": "false", "overall": "Not run", "execution": "Not run"}
    verify_path = iteration / "verify.md"
    if verify_path.is_file():
        vkv = extract_kv(
            verify_path.read_text(encoding="utf-8"),
            ("Overall result", "Verification execution", "Verified at", "Snapshot HEAD", "Snapshot code SHA256", "Snapshot Plan SHA256"),
        )
        verify_info = {
            "present": "true",
            "overall": vkv.get("Overall result", "Not run"),
            "execution": vkv.get("Verification execution", "Not run"),
            "head": vkv.get("Snapshot HEAD", ""),
            "code_sha": vkv.get("Snapshot code SHA256", ""),
            "plan_sha": vkv.get("Snapshot Plan SHA256", ""),
        }

    cur_branch, head_sha, git_baselines = inspect_git_baselines(root, iteration)
    git_info: dict[str, Any] = {
        "current_branch": cur_branch,
        "head": head_sha,
        "declared_branch": meta.get("Branch", ""),
        "base_branch": meta.get("Base branch", cur_branch or "main"),
        "base_commit": meta.get("Base commit", "UNBORN" if head_sha == "UNBORN" else head_sha[:7]),
        "baselines": git_baselines,
    }

    trace_info: dict[str, Any] | None = None
    trace_script = root / ".agents/scripts/sdd_trace.py"
    ledger_path = iteration / "evidence-ledger.jsonl"
    if trace_script.is_file() and (ledger_path.is_file() or (root / ".sdd/.trace/sessions").is_dir()):
        try:
            import importlib.util as _ilu
            spec = _ilu.spec_from_file_location("_sdd_trace_mod", trace_script)
            if spec and spec.loader:
                mod = _ilu.module_from_spec(spec)
                spec.loader.exec_module(mod)
                summary = mod.build_iteration_summary(root, iteration.name)
                if summary.get("events_count") or summary.get("sessions_total"):
                    trace_info = summary
        except Exception:
            trace_info = None
    elif ledger_path.is_file():
        try:
            recs = [json.loads(ln) for ln in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            cmds = [r for r in recs if r.get("op") == "cmd"]
            exts = [r for r in recs if r.get("op") == "external_edit"]
            fmuts = [r for r in recs if r.get("op") == "file_mut"]
            s_recs = [r for r in recs if r.get("op") == "session_summary"]
            if recs:
                trace_info = {
                    "iteration": iteration.name,
                    "ledger_present": True,
                    "events_count": sum(1 for r in recs if r.get("op") not in ("session_summary", "turn_usage")),
                    "sessions_total": len(s_recs),
                    "child_sessions": sum(1 for r in s_recs if r.get("parent_session_id")),
                    "sessions": s_recs,
                    "tokens": {
                        "llm_calls": sum(int(r.get("llm_calls") or 0) for r in s_recs),
                        "input_tokens": sum(int(r.get("input_tokens") or 0) for r in s_recs),
                        "cache_read_tokens": sum(int(r.get("cache_read_tokens") or 0) for r in s_recs),
                        "output_tokens": sum(int(r.get("output_tokens") or 0) for r in s_recs),
                    },
                    "files_touched": sorted({r.get("path", "") for r in fmuts if r.get("path")}),
                    "commands": cmds[-20:],
                    "commands_total": len(cmds),
                    "commands_passed": sum(1 for c in cmds if c.get("exit_code") == 0),
                    "commands_failed": sum(1 for c in cmds if c.get("exit_code") not in (None, 0)),
                    "external_edits": exts[-10:],
                }
        except Exception:
            trace_info = None

    global_flow: dict[str, Any] | None = None
    if index_flows:
        global_flow = enrich_flow_with_changes(index_flows[0], list(all_files_map.values()))
    elif len(plans) > 1:
        dep_nodes = [
            {
                "id": p["id"],
                "label": f"{p['id']} · {p['short_title']}",
                "subtitle": f"{sum(1 for f in p['files'] if f.get('symbols'))} 核心文件 · {len(p['tasks'])} Tasks",
                "plan_id": p["id"],
            }
            for p in plans
        ]
        dep_edges = [
            {"from": d, "to": p["id"], "label": "depends", "dashed": False}
            for p in plans
            for d in re.findall(r"P\d+", p.get("depends_on", ""))
        ]
        global_flow = {"title": "模块依赖与推进路线", "direction": "LR", "nodes": dep_nodes, "edges": dep_edges, "raw": ""}

    risks = (
        extract_bullets(find_section(sections, "risk"))
        or extract_bullets(dec_text, "risk")
        or extract_bullets(dec_text, "风险")
    )
    narrative = extract_narrative_pillars(why_text, requirements, plans)
    total_tasks = sum(len(p["tasks"]) for p in plans)
    done_tasks = sum(sum(1 for t in p["tasks"] if t["done"]) for p in plans)

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "iteration": iteration.name,
        "meta": meta,
        "approval": approval,
        "narrative": narrative,
        "in_scope": in_scope,
        "out_scope": out_scope,
        "requirements": requirements,
        "open_decisions": index_open_decisions,
        "confirmed_decisions": confirmed_decisions,
        "risks": risks,
        "min_criteria": min_criteria,
        "verify_order": verify_order,
        "global_flow": global_flow,
        "plans": plans,
        "files": sorted(all_files_map.values(), key=lambda x: x["path"]),
        "checks": all_checks,
        "verify": verify_info,
        "evidence": evidence_map,
        "evidence_files": available_evidence,
        "git": git_info,
        "trace": trace_info,
        "stats": {
            "plans": len(plans),
            "requirements": len(requirements),
            "tasks_total": total_tasks,
            "tasks_done": done_tasks,
            "files_total": len(all_files_map),
            "open_decisions": len(index_open_decisions),
            "confirmed_decisions": len(confirmed_decisions),
            "g1_checks": sum(1 for c in all_checks if c["tier"] == "G1"),
            "evidence_count": len(available_evidence),
        },
    }



def normalize_view_data(
    raw: dict[str, Any],
    *,
    json_dir: Path | None = None,
    out_dir: Path | None = None,
    embed_images: bool = False,
) -> dict[str, Any]:
    """Normalize a minimal or full JSON content payload to satisfy the frozen HTML template."""
    if not isinstance(raw, dict):
        raise ValueError("Input JSON root must be an object.")
    data = dict(raw)
    data.setdefault("generated_at", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    data.setdefault("iteration", "untitled-iteration")
    data.setdefault("meta", {})
    data.setdefault("approval", {})
    data.setdefault("verify", {"present": "false", "overall": "Not run", "execution": "Not run"})
    nar = data.get("narrative")
    if not isinstance(nar, dict):
        nar = {}
    nar.setdefault("problem", "")
    nar.setdefault("solution", "")
    data["narrative"] = nar

    for list_key in (
        "in_scope", "out_scope", "requirements", "open_decisions",
        "confirmed_decisions", "risks", "min_criteria",
    ):
        if not isinstance(data.get(list_key), list):
            data[list_key] = []
    data.setdefault("verify_order", "")
    data.setdefault("global_flow", None)

    git = data.get("git")
    if not isinstance(git, dict):
        git = {}
    git.setdefault("current_branch", "")
    git.setdefault("head", "")
    git.setdefault("declared_branch", data["meta"].get("Branch", ""))
    git.setdefault("base_branch", data["meta"].get("Base branch", "main"))
    git.setdefault("base_commit", data["meta"].get("Base commit", ""))
    if not isinstance(git.get("baselines"), list):
        git["baselines"] = []
    data["git"] = git
    if not isinstance(data.get("trace"), dict):
        data["trace"] = None

    plans_in = data.get("plans") if isinstance(data.get("plans"), list) else []
    norm_plans: list[dict[str, Any]] = []
    agg_files: dict[str, dict[str, Any]] = {}
    agg_checks: list[dict[str, Any]] = []
    for idx, p_raw in enumerate(plans_in, start=1):
        if not isinstance(p_raw, dict):
            continue
        p = dict(p_raw)
        p.setdefault("id", f"P{idx:02d}")
        p.setdefault("file", "")
        p.setdefault("short_title", p.get("title") or p["id"])
        p.setdefault("title", p["short_title"])
        p.setdefault("status", "Planned")
        p.setdefault("depends_on", "None")
        p.setdefault("requirements", "")
        p.setdefault("summary_outcome", "")
        p.setdefault("goal_prose", p.get("summary_outcome", ""))
        for pk in (
            "in_scope", "out_scope", "files", "flows", "open_decisions",
            "confirmed_decisions", "risks", "tasks", "checks", "commands", "images",
        ):
            if not isinstance(p.get(pk), list):
                p[pk] = []
        p.setdefault("raw_markdown", "")
        norm_tasks: list[dict[str, Any]] = []
        for t_raw in p["tasks"]:
            if not isinstance(t_raw, dict):
                continue
            t = dict(t_raw)
            t.setdefault("id", f"T{len(norm_tasks) + 1}")
            t.setdefault("title", "")
            t["done"] = bool(t.get("done", False))
            t.setdefault("objective", "")
            t.setdefault("notes", "")
            if not isinstance(t.get("images"), list):
                t["images"] = []
            if not isinstance(t.get("checks"), list):
                t["checks"] = []
            for chk in t["checks"]:
                if isinstance(chk, dict):
                    chk.setdefault("tier", "G1")
                    chk.setdefault("modality", infer_check_modality(chk.get("check", ""), chk.get("evidence", "")))
            norm_tasks.append(t)
        p["tasks"] = norm_tasks
        if not p["checks"]:
            p["checks"] = [c for t in norm_tasks for c in t["checks"] if isinstance(c, dict)]
        else:
            for chk in p["checks"]:
                if isinstance(chk, dict):
                    chk.setdefault("tier", "G1")
                    chk.setdefault("modality", infer_check_modality(chk.get("check", ""), chk.get("evidence", "")))
        for f in p["files"]:
            if isinstance(f, dict) and f.get("path"):
                f.setdefault("op", "MOD")
                f.setdefault("role", "")
                if not isinstance(f.get("symbols"), list):
                    f["symbols"] = []
                agg_files[f["path"]] = f
        for fl in p["flows"]:
            if isinstance(fl, dict):
                enrich_flow_with_changes(fl, p["files"])
        agg_checks.extend(p["checks"])
        norm_plans.append(p)
    data["plans"] = norm_plans

    if not isinstance(data.get("files"), list) or not data["files"]:
        data["files"] = sorted(agg_files.values(), key=lambda x: x["path"])
    if isinstance(data.get("global_flow"), dict):
        enrich_flow_with_changes(data["global_flow"], data["files"])
    if not isinstance(data.get("checks"), list) or not data["checks"]:
        data["checks"] = agg_checks

    ev_raw = data.get("evidence")
    evidence: dict[str, dict[str, str]] = {}
    if isinstance(ev_raw, dict):
        for name, item in ev_raw.items():
            if isinstance(item, str):
                src = item
            elif isinstance(item, dict):
                src = str(item.get("src") or "")
                name = str(item.get("name") or name)
            else:
                continue
            if src and not src.startswith("data:") and json_dir is not None and out_dir is not None:
                cand = Path(src) if Path(src).is_absolute() else (json_dir / src)
                if cand.is_file():
                    src = build_image_src(cand, out_dir, embed=embed_images)
            if src:
                evidence[name] = {"name": name, "src": src}
    data["evidence"] = evidence
    if not isinstance(data.get("evidence_files"), list) or not data["evidence_files"]:
        data["evidence_files"] = list(evidence.keys())

    total_tasks = sum(len(p["tasks"]) for p in norm_plans)
    done_tasks = sum(sum(1 for t in p["tasks"] if t["done"]) for p in norm_plans)
    stats_in = data.get("stats") if isinstance(data.get("stats"), dict) else {}
    computed_stats = {
        "plans": len(norm_plans),
        "requirements": len(data["requirements"]),
        "tasks_total": total_tasks,
        "tasks_done": done_tasks,
        "files_total": len(data["files"]),
        "open_decisions": len(data["open_decisions"]),
        "confirmed_decisions": len(data["confirmed_decisions"]),
        "g1_checks": sum(1 for c in data["checks"] if isinstance(c, dict) and c.get("tier") == "G1"),
        "evidence_count": len(data["evidence_files"]),
    }
    computed_stats.update({k: v for k, v in stats_in.items() if k in computed_stats and v is not None})
    data["stats"] = computed_stats
    return data


def load_template(template_path: Path) -> str:
    if not template_path.is_file():
        raise ValueError(f"Frozen Plan review template not found: {template_path}")
    tpl = template_path.read_text(encoding="utf-8")
    for placeholder in ("__TITLE__", "__DEFAULT_THEME__", "__DATA_JSON__"):
        if placeholder not in tpl:
            raise ValueError(f"Template {template_path} is missing required placeholder {placeholder}")
    return tpl


def render_html(
    data: dict[str, Any],
    *,
    template_path: Path = DEFAULT_TEMPLATE,
    theme: str = "auto",
) -> str:
    if theme not in VALID_THEMES:
        raise ValueError(f"Unsupported theme {theme!r}; expected one of {', '.join(VALID_THEMES)}")
    tpl = load_template(template_path)
    safe_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (
        tpl
        .replace("__TITLE__", html.escape(str(data.get("iteration", "SDD Plan"))))
        .replace("__DEFAULT_THEME__", theme)
        .replace("__DATA_JSON__", safe_json)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "iteration",
        nargs="?",
        help="Exact Iteration name or unique three-digit ID (optional when --from-json and --out are provided)",
    )
    parser.add_argument("--repo", help="Optional target repository root (default: current SDD repo root)")
    parser.add_argument(
        "--from-json",
        help="Fill the frozen HTML template directly from a content JSON file (see assets/plan-view-schema.json)",
    )
    parser.add_argument(
        "--template",
        help="Optional path to HTML template (default: .agents/skills/sdd-plan/assets/plan-view-template.html)",
    )
    parser.add_argument(
        "--theme",
        choices=VALID_THEMES,
        default="auto",
        help="Initial color theme: auto (follow OS + remember toggle), light, or dark (default: auto)",
    )
    parser.add_argument("--out", help="Custom output HTML path (default: .sdd/<iteration>/plan-view.html)")
    parser.add_argument("--json-out", help="Optional path to also export normalized/parsed JSON data")
    parser.add_argument("--embed-images", action="store_true", help="Base64-embed evidence images for standalone portability")
    parser.add_argument("--open", action="store_true", help="Open generated HTML in the default browser")
    args = parser.parse_args()
    try:
        root = Path(args.repo).resolve() if args.repo else DEFAULT_ROOT
        template_path = Path(args.template).resolve() if args.template else DEFAULT_TEMPLATE
        if args.from_json:
            json_path = Path(args.from_json).resolve()
            if not json_path.is_file():
                raise ValueError(f"Input JSON file not found: {json_path}")
            if args.out:
                out_path = Path(args.out)
            elif args.iteration:
                iteration = resolve_iteration_path(root, args.iteration)
                out_path = iteration / "plan-view.html"
            else:
                raise ValueError("Provide either <iteration> or --out when using --from-json.")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            raw_data = json.loads(json_path.read_text(encoding="utf-8"))
            data = normalize_view_data(
                raw_data,
                json_dir=json_path.parent,
                out_dir=out_path.parent,
                embed_images=args.embed_images,
            )
        else:
            if not args.iteration:
                raise ValueError("Provide an Iteration ID/name (or use --from-json with --out).")
            iteration = resolve_iteration_path(root, args.iteration)
            out_path = Path(args.out) if args.out else (iteration / "plan-view.html")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            data = collect_iteration_data(root, iteration, out_path.parent, embed_images=args.embed_images)

        out_path.write_text(
            render_html(data, template_path=template_path, theme=args.theme),
            encoding="utf-8",
        )
        if args.json_out:
            jpath = Path(args.json_out)
            jpath.parent.mkdir(parents=True, exist_ok=True)
            jpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"SDD plan view render failed: {error}", file=sys.stderr)
        return 2

    rel = out_path.resolve().relative_to(root).as_posix() if out_path.resolve().is_relative_to(root) else str(out_path)
    print(f"Rendered Plan review view: `{rel}`")
    if args.open:
        webbrowser.open(out_path.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
