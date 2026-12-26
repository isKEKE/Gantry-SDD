"""Regression checks in disposable repositories; never mutate the real index."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECKER = ".agents/scripts/check_repository.py"
TRACE = ".agents/scripts/sdd_trace.py"
SNAPSHOT = ".agents/skills/sdd-verify/scripts/code_snapshot.py"
BASELINE = ".agents/skills/sdd-baseline/scripts/baseline.py"
RENDER = ".agents/skills/sdd-plan/scripts/render_plan_view.py"
PLAN_VIEW_TEMPLATE = ".agents/skills/sdd-plan/assets/plan-view-template.html"
DELIVERY = ".codex/hooks/check_iteration_delivery.py"


class RepositoryChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sdd checks ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in [CHECKER, TRACE, SNAPSHOT, BASELINE, RENDER, PLAN_VIEW_TEMPLATE, ".gitignore", ".codex/hooks.json", ".agents/hooks.json"]:
            self.write(name, (REPO / name).read_text(encoding="utf-8"))
        shutil.copytree(REPO / ".codex/hooks", self.root / ".codex/hooks",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.write("src/module.py", "value = 1\n")
        self.write(".memory/context.md", "# Shared Context\n")
        self.write(".memory/project-map.md", "# Project Map\n")
        self.write(".sdd/001-example/plan-index.md", "Approved R1\n")
        self.write(".sdd/001-example/plans/01-example.md", "Approved T1\n")
        self.iteration = self.root / ".sdd/001-example"
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "SDD Test")
        self.git("config", "user.email", "sdd@example.invalid")
        self.git("add", ".")
        self.commit("baseline")

    def run_command(self, command, *, cwd=None, input=None, env=None):
        return subprocess.run(command, cwd=cwd or self.root, input=input, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    def git(self, *args):
        result = self.run_command(["git", *args])
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def commit(self, message):
        self.git("-c", "user.name=SDD Test", "-c", "user.email=sdd@example.invalid",
                 "commit", "-q", "--allow-empty", "-m", message)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def script(self, path, *args, **kwargs):
        return self.run_command([sys.executable, str(self.root / path), *args], **kwargs)

    def record_verified(self):
        result = self.script(SNAPSHOT, "001")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = "## 1. Verification Metadata\n- Overall result: Passed\n- Verification execution: Complete\n"
        report += result.stdout
        report += "## 10. Conclusion\n- Overall result: Passed\n- Verification execution: Complete\n"
        self.write(".sdd/001-example/verify.md", report)

    def record_passed(self):
        self.record_verified()
        self.write(".sdd/001-example/delivery.md", "# Delivery\n")

    def assert_stale(self):
        result = self.script(SNAPSHOT, "001", "--check")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("stale", result.stderr)

    def test_root_and_nested_launch_produce_valid_stop_json(self):
        for cwd in (self.root, self.root / "src"):
            result = self.script(CHECKER, "--codex-stop", cwd=cwd, input="{}")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {})

    def test_stop_warning_is_json_and_does_not_require_delivery(self):
        self.write("business.py", "pass\n")
        result = self.script(CHECKER, "--codex-stop", input="{}")
        payload = json.loads(result.stdout)
        self.assertIn("business.py", payload["systemMessage"])
        self.assertNotIn("delivery", result.stdout.lower())

    def test_naming_failure_continues_once_and_remains_nonzero_in_cli(self):
        (self.root / ".sdd/003-gap").mkdir()
        result = self.script(CHECKER, "--codex-stop", input="{}")
        self.assertEqual(json.loads(result.stdout)["decision"], "block")
        result = self.script(CHECKER, "--codex-stop", input='{"stop_hook_active":true}')
        self.assertIn("systemMessage", json.loads(result.stdout))
        self.assertNotIn("decision", json.loads(result.stdout))
        self.assertEqual(self.script(CHECKER).returncode, 2)

    def test_registered_platform_command_from_nested_directory(self):
        hooks = json.loads((self.root / ".codex/hooks.json").read_text())
        handlers = hooks["hooks"]["Stop"][0]["hooks"]
        self.assertEqual(len(handlers), 1)
        handler = handlers[0]
        if os.name == "nt":
            shell = shutil.which("pwsh") or shutil.which("powershell")
            self.assertIsNotNone(shell, "PowerShell required to test commandWindows")
            command = [shell, "-NoProfile", "-NonInteractive", "-Command", handler["commandWindows"]]
        else:
            command = ["sh", "-c", handler["command"]]
        result = self.run_command(command, cwd=self.root / "src", input="{}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {})

    def test_agy_stop_hook_protocol_and_registered_command(self):
        hooks = json.loads((self.root / ".agents/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("sdd-checks", hooks)
        handlers = hooks["sdd-checks"]["Stop"]
        self.assertEqual(len(handlers), 1)
        command_str = handlers[0]["command"]

        # Clean pass via real AGY hooks.json command (shell=True matches cmd /c on Windows and sh -c on POSIX, cwd=.agents/)
        ok_res = subprocess.run(
            command_str,
            shell=True,
            cwd=self.root / ".agents",
            input=json.dumps({"terminationReason": "NO_TOOL_CALL", "continuationActive": False}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)
        self.assertEqual(json.loads(ok_res.stdout), {})

        # Warning-only (root business file) emits {} and does not force another turn
        self.write("business.py", "pass\n")
        warn_res = self.script(
            CHECKER,
            "--agy-stop",
            input=json.dumps({"terminationReason": "NO_TOOL_CALL", "continuationActive": False}),
        )
        self.assertEqual(warn_res.returncode, 0, warn_res.stderr)
        self.assertEqual(json.loads(warn_res.stdout), {})
        (self.root / "business.py").unlink()

        # Blocking naming failure continues once on normal stop with strict AGY protojson keys only
        (self.root / ".sdd/003-gap").mkdir()
        block_res = subprocess.run(
            command_str,
            shell=True,
            cwd=self.root / ".agents",
            input=json.dumps({"terminationReason": "NO_TOOL_CALL", "continuationActive": False}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(block_res.returncode, 0, block_res.stderr)
        payload = json.loads(block_res.stdout)
        self.assertEqual(set(payload.keys()), {"decision", "reason"})
        self.assertEqual(payload["decision"], "continue")
        self.assertIn("missing indexes: 002", payload["reason"])

        # Repeated continuation or non-normal termination (cancel/error) must stop cleanly with {}
        for event in (
            {"terminationReason": "NO_TOOL_CALL", "continuationActive": True},
            {"terminationReason": "USER_CANCELED", "continuationActive": False},
            {"terminationReason": "ERROR", "continuationActive": False},
        ):
            res = self.script(CHECKER, "--agy-stop", input=json.dumps(event))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(json.loads(res.stdout), {})

    def test_sdd_memory_templates_are_clean_and_have_required_headings(self):
        assets_dir = REPO / ".agents/skills/sdd-memory/assets"
        ctx_tpl = (assets_dir / "context.md.template").read_text(encoding="utf-8")
        map_tpl = (assets_dir / "project-map.md.template").read_text(encoding="utf-8")
        for heading in (
            "# Shared Context",
            "## Current Focus",
            "## Active Iteration",
            "## Open Decisions and Blockers",
            "## Recent Activity",
            "## Next Action",
        ):
            self.assertIn(heading, ctx_tpl)
        for heading in (
            "# Project Map",
            "## Technology Stack",
            "## Directory Tree",
            "## Path Descriptions",
        ):
            self.assertIn(heading, map_tpl)
        # Templates must stay free of starter-repo history pollution
        for forbidden in ("Gantry-SDD", "2026-", "sdd-plan"):
            self.assertNotIn(forbidden, ctx_tpl + map_tpl)

    def test_snapshot_passes_and_staging_same_content_does_not_invalidate(self):
        self.write("src/module.py", "value = 2\n")
        self.record_passed()
        self.git("add", "src/module.py")
        result = self.script(DELIVERY, "001", "--check-staged")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_tracked_code_change_invalidates_passed(self):
        self.record_passed()
        self.write("src/module.py", "value = 3\n")
        self.assert_stale()
        self.assertEqual(self.script(DELIVERY, "001").returncode, 2)

    def test_untracked_file_content_is_fingerprinted(self):
        self.write("src/new file.py", "value = 1\n")
        self.record_passed()
        self.write("src/new file.py", "value = 2\n")
        self.assert_stale()

    def test_new_untracked_file_invalidates_passed(self):
        self.record_passed()
        self.write("src/new.py", "pass\n")
        self.assert_stale()

    def test_tracked_deletion_invalidates_passed(self):
        self.record_passed()
        (self.root / "src/module.py").unlink()
        self.assert_stale()

    def test_plan_or_head_change_invalidates_passed(self):
        self.record_passed()
        self.write(".sdd/001-example/plans/01-example.md", "changed T1\n")
        self.assert_stale()
        self.record_passed()
        self.commit("new HEAD")
        self.assert_stale()

    def test_report_and_memory_updates_do_not_invalidate(self):
        self.record_passed()
        for name in (".memory/context.md", ".memory/project-map.md", ".sdd/001-example/delivery.md"):
            self.write(name, "updated handoff\n")
        with (self.iteration / "verify.md").open("a", encoding="utf-8") as report:
            report.write("\nadditional evidence\n")
        self.assertEqual(self.script(DELIVERY, "001").returncode, 0)

    def test_partial_staging_cannot_commit_other_content(self):
        self.write("src/module.py", "value = 2\n")
        self.git("add", "src/module.py")
        self.write("src/module.py", "value = 3\n")
        self.record_passed()
        self.assertEqual(self.script(SNAPSHOT, "001", "--check").returncode, 0)
        result = self.script(DELIVERY, "001", "--check-staged")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Staged files differ", result.stderr)

    def test_old_passed_without_snapshot_is_rejected(self):
        self.record_passed()
        path = self.iteration / "verify.md"
        path.write_text("\n".join(line for line in path.read_text().splitlines()
                                  if not line.startswith("- Snapshot")), encoding="utf-8")
        self.assertEqual(self.script(DELIVERY, "001").returncode, 2)

    def test_staged_deletion_with_recreated_working_file_is_rejected(self):
        self.git("rm", "src/module.py")
        self.write("src/module.py", "value = 1\n")
        self.record_passed()
        result = self.script(DELIVERY, "001", "--check-staged")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Staged files differ", result.stderr)

    def test_another_iterations_delivery_does_not_satisfy_target(self):
        self.record_passed()
        (self.iteration / "delivery.md").unlink()
        self.write(".sdd/002-other/delivery.md", "old delivery")
        result = self.script(DELIVERY, "001")
        self.assertEqual(result.returncode, 2)
        self.assertIn("own Delivery report", result.stderr)

    def test_inconsistent_verify_conclusion_is_rejected(self):
        self.record_passed()
        path = self.iteration / "verify.md"
        path.write_text(path.read_text().replace("Overall result: Passed", "Overall result: Failed", 1))
        self.assertEqual(self.script(DELIVERY, "001").returncode, 2)

    def test_ambiguous_id_and_missing_id_are_rejected(self):
        self.write(".sdd/001-other/plans/01-other.md", "T1")
        self.assertEqual(self.script(SNAPSHOT, "001").returncode, 2)
        self.assertEqual(self.script(DELIVERY).returncode, 2)

    def test_shared_memory_and_pi_extension_are_not_ignored(self):
        self.write(".pi/extensions/sdd-checks.ts", "export default () => {};\n")
        for name in (".memory/context.md", ".memory/project-map.md", ".pi/extensions/sdd-checks.ts"):
            result = self.run_command(["git", "check-ignore", "--no-index", name])
            self.assertEqual(result.returncode, 1, result.stdout)
        self.write(".pi/session.json", "{}")
        self.assertEqual(self.run_command(["git", "check-ignore", ".pi/session.json"]).returncode, 0)
        self.write(".sdd/001-example/plan-view.html", "<html></html>")
        self.assertEqual(self.run_command(["git", "check-ignore", ".sdd/001-example/plan-view.html"]).returncode, 0)

    def bind_feature_branch(self, branch_name="feat/sdd-001-example"):
        res = self.script(BASELINE, "branch", "001", "--create", "--name", branch_name)
        self.assertEqual(res.returncode, 0, res.stderr)
        base_sha = self.git("rev-parse", "--short", "main").strip()
        index = (
            "# Plan Index — Human Review Brief\n\n"
            "## 1. Metadata & Branch\n\n"
            "- Iteration: `001-example`\n"
            "- Plan mode: Full\n"
            "- Status: In Progress\n"
            f"- Branch: `{branch_name}`\n"
            "- Base branch: `main`\n"
            f"- Base commit: `{base_sha}`\n"
            "- Active wave: Wave 1 (`P01`)\n\n"
            "## 2. Human Review Brief\n\n"
            "### 2.1 问题与目标（Why & Done）\n\n"
            "- **当前问题**：缺少基线检查点。\n"
            "- **完成后可感知变化**：可在 feature 分支增量打点并回滚。\n\n"
            "### 2.2 解决思路与实现路线（How & Roadmap）\n\n"
            "```mermaid\n"
            "flowchart LR\n"
            '    plan["Plan"] --> impl["Implement"] --> verify["Verify"]\n'
            '    verify -->|Failed| impl\n'
            "```\n\n"
            "### 2.3 开发变更树与影响面（Change Tree & Blast Radius）\n\n"
            "```text\n"
            "src/\n"
            "├── [MOD] module.py — 更新核心计算\n"
            "└── [NEW] helper.py — 新增辅助函数\n"
            "```\n\n"
            "### 2.4 需要人类拍板的事项（Decisions & Key Risks）\n\n"
            "| Decision ID | 要决定什么 | 方案对比与主要影响 | 推荐项 | 阻塞审批？ |\n"
            "|---|---|---|---|---|\n"
            "| OD-01 | 缓存策略 | A: 内存 vs B: 文件 | A（更简单） | Yes |\n\n"
            "### 2.5 人类验收路书（How to Verify OK）\n\n"
            "- **G1 必须通过**：`V1` 运行单测全部通过。\n\n"
            "## 3. Requirement Baseline\n\n"
            "| Requirement ID | Requirement | Source | Verification tier | Reason for tier |\n"
            "|---|---|---|---|---|\n"
            "| R1 | 支持增量基线 | User | G1 | 核心路径 |\n\n"
            "## 5. Approval\n\n"
            "- Current wave: Wave 1 (`P01`)\n"
            "- Status: Approved\n"
        )
        self.write(".sdd/001-example/plan-index.md", index)
        plan1 = (
            "# Plan 1 — Core Module (Agent Execution Spec)\n\n"
            "## 1. Metadata\n\n"
            "- Plan ID: P01\n"
            "- Iteration: `001-example`\n"
            "- Wave / Target Baseline: Wave 1 (`b1`)\n"
            "- Status: Approved\n"
            "- Depends on: None\n"
            "- Requirement IDs: R1\n\n"
            "## 3. Impact Surface\n\n"
            "| Op | File | Module / Section | Symbols & Responsibility |\n"
            "|---|---|---|---|\n"
            "| MOD | `src/module.py` | core | `compute()` — main entry |\n"
            "| NEW | `src/helper.py` | helper | `assist()` — helper logic |\n\n"
            "## 5. Task\n\n"
            "- [x] T1 — Update module\n"
            "  - Objective: Update value in module\n"
            "- [ ] T2 — Add helper\n"
            "  - Objective: Add helper module\n\n"
            "## 6. Validation\n\n"
            "| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |\n"
            "|---|---|---|---|---|---|---|\n"
            "| V1 | R1 | T1 | Unit test passes | G1: Core | Exit 0 | Blocks delivery |\n"
            "| V2 | R1 | T2 | Edge latency check | G2: Current risk | Log | Human decision |\n"
        )
        self.write(".sdd/001-example/plans/01-example.md", plan1)

    def test_baseline_refuses_protected_branch_and_delivery_enforces_declared_branch(self):
        self.record_passed()
        # Still on protected `main`
        res = self.script(BASELINE, "check", "001")
        self.assertEqual(res.returncode, 2)
        self.assertIn("Protected branch", res.stderr)
        # Refuse creating protected branch name
        bad = self.script(BASELINE, "branch", "001", "--create", "--name", "master")
        self.assertEqual(bad.returncode, 2)
        # Bind feature branch, then switch back to main -> delivery gate must reject branch mismatch
        self.bind_feature_branch()
        self.record_passed()
        self.assertEqual(self.script(DELIVERY, "001").returncode, 0)
        self.git("add", ".")
        self.commit("save index on feature branch")
        self.git("checkout", "-q", "main")
        # Copy declared branch index onto main working tree to simulate accidental delivery on main
        self.git("checkout", "feat/sdd-001-example", "--", ".sdd/001-example")
        res_deliv = self.script(DELIVERY, "001")
        self.assertEqual(res_deliv.returncode, 2)
        self.assertIn("Protected branch", res_deliv.stderr)

    def test_multi_baseline_lifecycle_and_safe_local_rollback(self):
        self.bind_feature_branch()
        # Wave 1 -> b1
        self.write("src/module.py", "value = 10\n")
        self.record_verified()
        self.git("add", "src/module.py", ".sdd/001-example/plan-index.md", ".sdd/001-example/plans/01-example.md", ".sdd/001-example/verify.md")
        res1 = self.script(BASELINE, "create", "001", "--type", "feat", "--plans", "P01", "--summary", "wave 1 core")
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertIn("Created Baseline `b1`", res1.stdout)
        b1_sha = self.git("rev-parse", "HEAD").strip()

        # Wave 2 -> append P02, verify, create b2
        self.write(".sdd/001-example/plans/02-wave2.md", "# Plan 2 — Wave 2\n\n- Plan ID: P02\n- Status: Approved\n")
        self.write("src/helper.py", "def assist(): return 20\n")
        self.record_verified()
        self.git("add", "src/helper.py", ".sdd/001-example/plans/02-wave2.md", ".sdd/001-example/verify.md")
        res2 = self.script(BASELINE, "create", "001", "--type", "feat", "--plans", "P02", "--summary", "wave 2 helper")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertIn("Created Baseline `b2`", res2.stdout)

        # List baselines via JSON
        listed = self.script(BASELINE, "list", "001", "--json")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        payload = json.loads(listed.stdout)
        self.assertEqual([b["id"] for b in payload["baselines"]], ["b1", "b2"])
        self.assertEqual(payload["next_baseline"], "b3")

        # Dirty working tree blocks rollback without --discard-working
        self.write("src/module.py", "value = 999\n")
        blocked = self.script(BASELINE, "rollback", "001", "--to", "b1")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("uncommitted changes", blocked.stderr)

        # Rollback unpushed b2 -> b1 with --discard-working archives HEAD + saves backup patch + resets to b1
        rb = self.script(BASELINE, "rollback", "001", "--to", "b1", "--discard-working", "--clean-untracked")
        self.assertEqual(rb.returncode, 0, rb.stderr)
        self.assertIn("safe local reset", rb.stdout)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), b1_sha)
        self.assertEqual((self.root / "src/module.py").read_text(encoding="utf-8"), "value = 10\n")
        self.assertFalse((self.root / "src/helper.py").exists())
        archive_refs = self.git("for-each-ref", "refs/sdd-archive/001-example/").strip()
        self.assertTrue(archive_refs)
        backups = list((self.root / ".git/sdd-backups").glob("001-example-*.patch"))
        self.assertTrue(backups)

    def test_pushed_baseline_rollback_uses_non_destructive_revert(self):
        self.bind_feature_branch()
        bare = tempfile.TemporaryDirectory(prefix="sdd remote ")
        self.addCleanup(bare.cleanup)
        self.assertEqual(self.run_command(["git", "init", "--bare", "-q"], cwd=bare.name).returncode, 0)
        self.git("remote", "add", "origin", bare.name)

        # Create b1 and b2, push feature branch to origin
        self.write("src/module.py", "value = 100\n")
        self.record_verified()
        self.git("add", "src/module.py", ".sdd/001-example/plan-index.md", ".sdd/001-example/plans/01-example.md", ".sdd/001-example/verify.md")
        self.assertEqual(self.script(BASELINE, "create", "001", "--plans", "P01", "--summary", "wave 1").returncode, 0)

        self.write("src/module.py", "value = 200\n")
        self.record_verified()
        self.git("add", "src/module.py", ".sdd/001-example/verify.md")
        self.assertEqual(self.script(BASELINE, "create", "001", "--plans", "P01", "--summary", "wave 2").returncode, 0)
        self.git("push", "-q", "-u", "origin", "feat/sdd-001-example")

        # Destructive --mode reset must be blocked when already pushed
        blocked = self.script(BASELINE, "rollback", "001", "--to", "b1", "--mode", "reset")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("already been pushed", blocked.stderr)

        # --mode auto performs non-destructive revert commit
        rb = self.script(BASELINE, "rollback", "001", "--to", "b1", "--mode", "auto", "--reason", "replan wave 2")
        self.assertEqual(rb.returncode, 0, rb.stderr)
        self.assertIn("non-destructive revert commit", rb.stdout)
        self.assertEqual((self.root / "src/module.py").read_text(encoding="utf-8"), "value = 100\n")
        listed = json.loads(self.script(BASELINE, "list", "001", "--json").stdout)
        self.assertEqual(listed["baselines"][-1]["kind"], "rollback")

    def test_unborn_repo_can_bind_feature_branch(self):
        unborn_tmp = tempfile.TemporaryDirectory(prefix="sdd unborn ")
        self.addCleanup(unborn_tmp.cleanup)
        uroot = Path(unborn_tmp.name)
        for name in (SNAPSHOT, BASELINE):
            dst = uroot / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text((REPO / name).read_text(encoding="utf-8"), encoding="utf-8")
        (uroot / ".sdd/001-init").mkdir(parents=True)
        (uroot / ".sdd/001-init/plan-index.md").write_text("# Plan Index\n", encoding="utf-8")
        self.assertEqual(self.run_command(["git", "init", "-q", "-b", "main"], cwd=uroot).returncode, 0)
        res = self.run_command([sys.executable, str(uroot / BASELINE), "branch", "001", "--create"], cwd=uroot)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("feat/sdd-001-init", res.stdout)
        self.assertIn("UNBORN", res.stdout)

    def test_plan_visualizer_renders_offline_html_without_invalidating_snapshot(self):
        self.bind_feature_branch()
        self.write("src/module.py", "value = 42\n")
        # Add a tiny valid 1x1 PNG under evidence/ to verify image discovery & embedding
        png_1x1 = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        ev_img = self.iteration / "evidence/check-shot.png"
        ev_img.parent.mkdir(parents=True, exist_ok=True)
        ev_img.write_bytes(png_1x1)
        self.record_verified()
        # Create b1 so the visualizer also renders real Git Baseline history
        self.git("add", "src/module.py", ".sdd/001-example/plan-index.md", ".sdd/001-example/plans/01-example.md", ".sdd/001-example/verify.md")
        self.assertEqual(self.script(BASELINE, "create", "001", "--plans", "P01", "--summary", "wave 1").returncode, 0)
        self.record_verified()
        out_dir = tempfile.TemporaryDirectory(prefix="sdd json ")
        self.addCleanup(out_dir.cleanup)
        json_out = Path(out_dir.name) / "parsed.json"
        res = self.script(RENDER, "001", "--json-out", str(json_out), "--embed-images")
        self.assertEqual(res.returncode, 0, res.stderr)
        view = self.iteration / "plan-view.html"
        self.assertTrue(view.is_file())
        html_text = view.read_text(encoding="utf-8")
        self.assertIn("SDD Plan Review", html_text)
        self.assertIn("feat/sdd-001-example", html_text)
        self.assertIn("data:image/png;base64,", html_text)
        # Strictly offline: no external CDN script/link tags
        self.assertNotIn("https://", html_text)
        self.assertNotIn("http://", html_text)
        # Parsed structure checks
        data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertEqual(data["stats"]["tasks_total"], 2)
        self.assertEqual(data["stats"]["tasks_done"], 1)
        self.assertEqual(data["stats"]["open_decisions"], 1)
        self.assertEqual(data["stats"]["g1_checks"], 1)
        self.assertEqual(data["stats"]["evidence_count"], 1)
        self.assertEqual([b["id"] for b in data["git"]["baselines"]], ["b1"])
        self.assertEqual({f["path"] for f in data["files"]}, {"src/module.py", "src/helper.py"})
        # Generated HTML must NOT invalidate code_snapshot
        snap_check = self.script(SNAPSHOT, "001", "--check")
        self.assertEqual(snap_check.returncode, 0, snap_check.stderr)
        # Verify embedded JavaScript has valid syntax when Node is available
        node = shutil.which("node")
        if node:
            import re as _re
            m = _re.search(r"<script>(.*)</script>", html_text, _re.S)
            self.assertIsNotNone(m)
            js_file = Path(out_dir.name) / "plan-view.js"
            js_file.write_text(m.group(1), encoding="utf-8")
            chk = self.run_command([node, "--check", str(js_file)])
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_plan_visualizer_supports_dark_theme_and_direct_json_fill(self):
        out_dir = tempfile.TemporaryDirectory(prefix="sdd json fill ")
        self.addCleanup(out_dir.cleanup)
        payload = {
            "iteration": "002-dark-template-demo",
            "meta": {"Owner": "alice", "Created at": "2026-12-08", "Branch": "feat/sdd-002-dark-template-demo"},
            "approval": {"Status": "Pending"},
            "narrative": {
                "problem": "Agents waste tokens regenerating HTML/CSS from scratch.",
                "solution": "Freeze plan-view-template.html with Light & Dark themes and inject content JSON only.",
            },
            "requirements": [
                {"id": "R1", "requirement": "Freeze visual template with dark mode", "tier": "G1", "reason": "Consistent UI"},
            ],
            "plans": [
                {
                    "id": "P01",
                    "short_title": "Frozen Template & Dark Theme",
                    "status": "Planned",
                    "files": [
                        {
                            "path": "src/theme.py",
                            "op": "NEW",
                            "role": "Theme config",
                            "symbols": [{"kind": "fn", "name": "resolve_theme", "desc": "Map auto/light/dark mode"}],
                        }
                    ],
                    "tasks": [
                        {
                            "id": "T1",
                            "title": "Render dark mode",
                            "done": False,
                            "checks": [
                                {"check_id": "V1", "tier": "G1", "check": "pytest theme tests", "evidence": "exit 0"}
                            ],
                        }
                    ],
                }
            ],
        }
        in_json = Path(out_dir.name) / "content.json"
        out_html = Path(out_dir.name) / "custom-plan-view.html"
        norm_json = Path(out_dir.name) / "normalized.json"
        in_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        res = self.script(
            RENDER,
            "--from-json", str(in_json),
            "--theme", "dark",
            "--out", str(out_html),
            "--json-out", str(norm_json),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        html_text = out_html.read_text(encoding="utf-8")
        self.assertIn('const DEFAULT_THEME = "dark";', html_text)
        self.assertIn('html[data-theme="dark"]', html_text)
        self.assertIn('data-set-theme="dark"', html_text)
        self.assertIn('data-set-theme="light"', html_text)
        self.assertIn('id="diag-modal"', html_text)
        self.assertIn("zoomDiagramAt", html_text)
        self.assertIn("layoutFlowGraph", html_text)
        self.assertIn("002-dark-template-demo", html_text)
        # Strictly offline: zero external HTTP/HTTPS references
        self.assertNotIn("https://", html_text)
        self.assertNotIn("http://", html_text)

        norm = json.loads(norm_json.read_text(encoding="utf-8"))
        self.assertEqual(norm["stats"]["plans"], 1)
        self.assertEqual(norm["stats"]["tasks_total"], 1)
        self.assertEqual(norm["stats"]["g1_checks"], 1)
        self.assertEqual(norm["stats"]["files_total"], 1)

        # Verify Mermaid container subgraphs + %% map component-to-file linking
        self.bind_feature_branch()
        p1_path = self.iteration / "plans/01-example.md"
        p1_txt = p1_path.read_text(encoding="utf-8") + (
            "\n```mermaid\n"
            "flowchart LR\n"
            '  subgraph ext["外部调用方"]\n'
            '    caller["CLI 入口"]\n'
            "  end\n"
            '  subgraph sys["核心引擎 · Python"]\n'
            '    engine["计算与辅助引擎<br/>核心能力"]\n'
            "  end\n"
            "  caller -->|调用| engine\n"
            "  %% map: engine -> src/module.py, src/helper.py\n"
            "```\n"
        )
        p1_path.write_text(p1_txt, encoding="utf-8")
        enr_json = Path(out_dir.name) / "enriched.json"
        res_enr = self.script(RENDER, "001", "--json-out", str(enr_json))
        self.assertEqual(res_enr.returncode, 0, res_enr.stderr)
        enr_data = json.loads(enr_json.read_text(encoding="utf-8"))
        flow = enr_data["plans"][0]["flows"][0]
        self.assertEqual(len(flow.get("subgraphs", [])), 2)
        self.assertEqual(flow["subgraphs"][0]["kind"], "external")
        self.assertEqual(flow["subgraphs"][1]["kind"], "system")
        nodes_by_id = {n["id"]: n for n in flow["nodes"]}
        self.assertEqual(nodes_by_id["engine"].get("change_op"), "NEW")
        self.assertEqual(nodes_by_id["engine"].get("files"), ["src/module.py", "src/helper.py"])
        sym_names = {s["name"] for s in nodes_by_id["engine"].get("symbols", [])}
        self.assertIn("compute()", sym_names)
        self.assertIn("assist()", sym_names)

        # Missing template path fails cleanly with exit 2
        bad = self.script(RENDER, "--from-json", str(in_json), "--out", str(out_html), "--template", str(Path(out_dir.name) / "missing.html"))
        self.assertEqual(bad.returncode, 2)
        self.assertIn("template not found", bad.stderr.lower())

        node = shutil.which("node")
        if node:
            import re as _re
            m = _re.search(r"<script>(.*)</script>", html_text, _re.S)
            self.assertIsNotNone(m)
            js_file = Path(out_dir.name) / "dark-view.js"
            js_file.write_text(m.group(1), encoding="utf-8")
            chk = self.run_command([node, "--check", str(js_file)])
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_all_bundled_skills_are_explicit_only_for_pi_and_codex(self):
        skills_dir = REPO / ".agents/skills"
        skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        self.assertEqual(len(skill_dirs), 10)
        for sdir in skill_dirs:
            skill_md = (sdir / "SKILL.md").read_text(encoding="utf-8")
            openai_yaml = (sdir / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn(f"name: {sdir.name}", skill_md, sdir.name)
            self.assertIn("disable-model-invocation: true", skill_md, sdir.name)
            self.assertIn("allow_implicit_invocation: false", openai_yaml, sdir.name)

    def test_sdd_direct_skill_structure_and_records_validation(self):
        direct_dir = REPO / ".agents/skills/sdd-direct"
        for required in ("SKILL.md", "agents/openai.yaml", "assets/direct-record.md"):
            self.assertTrue((direct_dir / required).is_file(), f"missing {required}")
        skill_text = (direct_dir / "SKILL.md").read_text(encoding="utf-8")
        tpl_text = (direct_dir / "assets/direct-record.md").read_text(encoding="utf-8")
        self.assertIn(".sdd/direct/YYYY-MM-DD-<short-slug>.md", skill_text)
        self.assertIn("sdd-memory", skill_text)
        self.assertIn("Direct check only", tpl_text)
        self.assertIn("Simplified Chinese", tpl_text)

        # Valid .sdd/direct record passes repository checks and does NOT invalidate Iteration snapshots
        self.record_passed()
        self.write(".sdd/direct/2026-12-11-sse-restart-fix.md", "# Direct Change Record\n")
        self.assertEqual(self.script(CHECKER).returncode, 0)
        stop_ok = self.script(CHECKER, "--codex-stop", input="{}")
        self.assertEqual(stop_ok.returncode, 0, stop_ok.stderr)
        self.assertEqual(json.loads(stop_ok.stdout), {})
        self.assertEqual(self.script(SNAPSHOT, "001", "--check").returncode, 0)
        self.assertEqual(self.script(DELIVERY, "001").returncode, 0)

        # Invalid filename, impossible date, and nested directory under .sdd/direct/ must be rejected
        self.write(".sdd/direct/bad-name.md", "invalid\n")
        res_bad = self.script(CHECKER)
        self.assertEqual(res_bad.returncode, 2)
        self.assertIn("bad-name.md", res_bad.stdout)
        stop_bad = self.script(CHECKER, "--codex-stop", input="{}")
        self.assertEqual(json.loads(stop_bad.stdout)["decision"], "block")
        (self.root / ".sdd/direct/bad-name.md").unlink()

        self.write(".sdd/direct/2026-02-31-impossible-date.md", "invalid\n")
        res_date = self.script(CHECKER)
        self.assertEqual(res_date.returncode, 2)
        self.assertIn("2026-02-31-impossible-date.md", res_date.stdout)
        (self.root / ".sdd/direct/2026-02-31-impossible-date.md").unlink()

        (self.root / ".sdd/direct/nested").mkdir()
        res_nested = self.script(CHECKER)
        self.assertEqual(res_nested.returncode, 2)
        self.assertIn("nested", res_nested.stdout)
        (self.root / ".sdd/direct/nested").rmdir()

        # Works cleanly even when .sdd/ has only direct/ and no numbered Iterations yet
        shutil.rmtree(self.iteration)
        self.assertEqual(self.script(CHECKER).returncode, 0)

    def test_sdd_agents_uses_lean_worker_verifier_structure(self):
        agents_dir = REPO / ".agents/skills/sdd-agents"
        for required in (
            "SKILL.md",
            "references/orchestration.md",
            "assets/worker-brief.md",
            "assets/verifier-brief.md",
        ):
            self.assertTrue((agents_dir / required).is_file(), f"missing {required}")
        for retired in (
            "references/implementation-orchestration.md",
            "assets/implementation-input.md",
            "assets/verification-input.md",
            "assets/delivery-input.md",
        ):
            self.assertFalse((agents_dir / retired).exists(), f"stale file remains: {retired}")
        skill_text = (agents_dir / "SKILL.md").read_text(encoding="utf-8")
        orch_text = (agents_dir / "references/orchestration.md").read_text(encoding="utf-8")
        self.assertIn("references/orchestration.md", skill_text)
        self.assertIn("assets/worker-brief.md", skill_text)
        self.assertIn("assets/verifier-brief.md", skill_text)
        self.assertNotIn("USD 0.", skill_text + orch_text)
        self.assertNotIn("delivery-input.md", skill_text + orch_text)

    def test_agent_facing_skills_and_templates_are_english_only(self):
        cjk = re.compile(r"[\u4e00-\u9fff]")
        strict_english = [
            REPO / "AGENTS.md",
            REPO / "README.md",
            REPO / ".github/copilot-instructions.md",
            REPO / ".memory/context.md",
            REPO / ".memory/project-map.md",
            REPO / ".agents/skills/sdd-implementation/SKILL.md",
            REPO / ".agents/skills/sdd-verify/SKILL.md",
            REPO / ".agents/skills/sdd-verify/assets/verify.md",
            REPO / ".agents/skills/sdd-baseline/SKILL.md",
            REPO / ".agents/skills/sdd-delivery/SKILL.md",
            REPO / ".agents/skills/sdd-delivery/assets/delivery.md",
            REPO / ".agents/skills/sdd-direct/SKILL.md",
            REPO / ".agents/skills/sdd-direct/assets/direct-record.md",
            REPO / ".agents/skills/sdd-run/SKILL.md",
            REPO / ".agents/skills/sdd-run/references/goal-execution.md",
            REPO / ".agents/skills/sdd-root/SKILL.md",
            REPO / ".agents/skills/sdd-memory/SKILL.md",
            REPO / ".agents/skills/sdd-memory/assets/context.md.template",
            REPO / ".agents/skills/sdd-memory/assets/project-map.md.template",
            REPO / ".agents/skills/sdd-agents/SKILL.md",
            REPO / ".agents/skills/sdd-agents/references/orchestration.md",
            REPO / ".agents/skills/sdd-agents/assets/worker-brief.md",
            REPO / ".agents/skills/sdd-agents/assets/verifier-brief.md",
            REPO / ".agents/skills/sdd-plan/assets/plan-index-lite.md",
            REPO / ".agents/skills/sdd-plan/assets/plan-lite.md",
        ]
        strict_english.extend(sorted((REPO / ".agents/skills").glob("*/agents/openai.yaml")))
        for path in strict_english:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(cjk.search(text), f"unexpected CJK in agent-facing file: {path.relative_to(REPO)}")

        # Plan skill & Full templates remain English except the explicit (高/中/低) severity chip format
        for rel in (
            ".agents/skills/sdd-plan/SKILL.md",
            ".agents/skills/sdd-plan/assets/plan-index.md",
            ".agents/skills/sdd-plan/assets/plan.md",
        ):
            text = (REPO / rel).read_text(encoding="utf-8")
            stripped = text.replace("(高/中/低)", "")
            self.assertIsNone(cjk.search(stripped), f"unexpected CJK outside severity enum in {rel}")
            self.assertIn("Simplified Chinese", text, f"missing Chinese prose directive in {rel}")

    def test_plan_visualizer_parses_english_skeleton_with_chinese_prose(self):
        self.bind_feature_branch()
        self.write(
            ".sdd/001-example/plan-index.md",
            """# Plan Index — Human Review Brief

## 1. Metadata & Branch

- Iteration: `001-example`
- Plan mode: Full
- Created at: 2026-12-09
- Status: Planned
- Owner: alice
- Branch: `feat/sdd-001-example`
- Base branch: `main`
- Base commit: `abc1234`
- Active wave: Wave 1 (`P01`)

## 2. Human Review Brief

### 2.1 Problem, Requirements & Solution

- **Problem**: 现有规则混杂中英文导致长上下文约束漂移。
- **Core Requirements**: 规则全英文，审阅面保持纯中文且守住单源真相。
- **Solution**: 英文骨架承接高确定性约束，中文业务内容直出 HTML 审阅页。

#### In scope
- 全量技能文档英文化
- 渲染脚本双语表头兼容

#### Out of scope
- 重写冻结 HTML 模板

### 2.2 Architecture & Roadmap

```mermaid
flowchart LR
    subgraph sys["核心系统边界"]
        parser["双语解析器<br/>读取 Plan 真相源"]
    end
    subgraph client["审阅工作台"]
        view["离线 HTML 视图<br/>纯中文展示"]
    end
    parser -->|JSON 注入| view
```

#### Plan Catalog (Waves & Baselines)

| Wave / Target Baseline | Plan ID | Outcome | Depends on | Status | Spec Link |
|---|---|---|---|---|---|
| Wave 1 (`b1`) | P01 | 完成语言边界与渲染兼容 | None | Planned | `plans/01-example.md` |

### 2.3 Change Tree & Blast Radius

- **Blast Radius**: Files `+0 NEW / ~1 MOD / -0 DEL` | New dependencies: `None` | Public API / migration impact: `None`

```text
src/
└── [MOD] src/module.py — 增强双语解析逻辑
```

### 2.4 Decisions & Key Risks

#### Open Decisions

| Decision ID | Decision Question | Options & Main Impact | Recommendation | Blocking Approval? |
|---|---|---|---|---|
| OD-01 | 下层 Plan 业务词语言选择？ | A 英文 / B 中文 | 推荐 B 保持全页中文审阅 | No |

#### Confirmed Decisions

| Decision ID | Confirmed Choice | Source / Date | Reason |
|---|---|---|---|
| CD-01 | verify.md 与 delivery.md 全英文 | User / 2026-12-09 | 人类仅看 HTML 与对话总结 |

#### Top Risks

- **旧表头回归（中）**：历史中文 Plan 可能解析失败，通过双语兜底正则缓解。

### 2.5 How to Verify OK

Verification order: 单元测试 → 离线 HTML 渲染核验

1. 运行 `unittest` 验证中英双语模板解析全部通过。

## 3. Requirement Baseline

| Requirement ID | Requirement | Source | Verification tier | Reason for tier |
|---|---|---|---|---|
| R1 | 英文骨架 + 中文业务叙述完整渲染至 HTML | User conversation | G1 | 核心审阅路径 |
""",
        )
        self.write(
            ".sdd/001-example/plans/01-example.md",
            """# Plan 1 — 语言契约与渲染兼容 (Agent Execution Spec)

## 1. Metadata

- Plan ID: P01
- Iteration: `001-example`
- Wave / Target Baseline: Wave 1 (`b1`)
- Status: Planned
- Depends on: None
- Requirement IDs: R1

## 2. Goal & Scope

落地双语骨架解析并保证中文业务内容无损进入 HTML。

### Scope Boundary

#### In scope
- 兼容英文与中文表头字段

#### Out of scope
- 修改冻结前端模板

## 3. Impact Surface

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| MOD | `src/module.py` | 解析核心 | `fn parse_brief — 兼容英文 Problem/Solution 与 Top Risks` |

## 5. Task

- [ ] T1 — 补齐英文表头解析
  - Objective: 让英文骨架与中文业务叙述都能精确渲染。
  - Affected files:
    ```text
    Expected:
      src/module.py
    Actual:
      Pending
    ```
  - Implementation backfill:
    ```text
    Notes: Pending
    Changed files:
      Pending
    ```

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R1 | T1 | 运行渲染脚本并校验解析 JSON | G1: 决定审阅工作台可用性 | 所有字段非空且为中文业务内容 | 阻塞交付 |
""",
        )
        out_dir = tempfile.TemporaryDirectory(prefix="sdd en skeleton ")
        self.addCleanup(out_dir.cleanup)
        json_out = Path(out_dir.name) / "parsed.json"
        res = self.script(RENDER, "001", "--json-out", str(json_out))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertIn("现有规则混杂中英文", data["narrative"]["problem"])
        self.assertIn("英文骨架承接高确定性约束", data["narrative"]["solution"])
        self.assertEqual(data["in_scope"], ["全量技能文档英文化", "渲染脚本双语表头兼容"])
        self.assertEqual(data["out_scope"], ["重写冻结 HTML 模板"])
        self.assertEqual(len(data["open_decisions"]), 1)
        self.assertEqual(data["open_decisions"][0]["id"], "OD-01")
        self.assertEqual(len(data["confirmed_decisions"]), 1)
        self.assertEqual(data["confirmed_decisions"][0]["id"], "CD-01")
        self.assertEqual(len(data["risks"]), 1)
        self.assertIn("旧表头回归", data["risks"][0])
        self.assertIn("单元测试", data["verify_order"])
        self.assertEqual(data["plans"][0]["summary_outcome"], "完成语言边界与渲染兼容")
        self.assertEqual(data["plans"][0]["in_scope"], ["兼容英文与中文表头字段"])
        self.assertEqual(data["plans"][0]["out_scope"], ["修改冻结前端模板"])
        html_text = (self.iteration / "plan-view.html").read_text(encoding="utf-8")
        self.assertIn("现有规则混杂中英文", html_text)
        self.assertIn("旧表头回归", html_text)

    def test_v1_trace_gitignore_naming_and_snapshot_isolation(self):
        self.record_passed()
        self.write(".sdd/.trace/sessions/sess-1.jsonl", '{"op":"cmd"}\n')
        self.write(".sdd/.trace/watermark.json", '{"files":{}}\n')
        self.assertEqual(self.run_command(["git", "check-ignore", ".sdd/.trace/sessions/sess-1.jsonl"]).returncode, 0)
        self.assertEqual(self.script(CHECKER).returncode, 0)
        self.assertEqual(self.script(SNAPSHOT, "001", "--check").returncode, 0)
        self.assertEqual(self.script(DELIVERY, "001").returncode, 0)

    def test_v1_trace_agy_codex_hooks_watermark_compile_query_and_html(self):
        self.bind_feature_branch()
        self.write("src/module.py", "value = 42\n")
        # Add concise semantic Notes + Evidence slot on T1 so blame cross-references it
        p1 = self.iteration / "plans/01-example.md"
        p1.write_text(
            p1.read_text(encoding="utf-8").replace(
                "  - Objective: Update value in module",
                "  - Objective: Update value in module\n  - Implementation backfill:\n    - Notes: Switched compute() default to 42 for stable calibration\n    - Evidence: ev:001#001",
            ),
            encoding="utf-8",
        )

        # Build synthetic AGY parent & child transcripts in temp dir
        tdir = tempfile.TemporaryDirectory(prefix="sdd transcripts ")
        self.addCleanup(tdir.cleanup)
        parent_t = Path(tdir.name) / "parent.jsonl"
        child_t = Path(tdir.name) / "child.jsonl"
        mod_abs = (self.root / "src/module.py").resolve().as_posix()
        ext_abs = (Path(tdir.name) / "outside_artifact.html").resolve().as_posix()

        parent_lines = [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T10:00:01Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1200,
                "cache_read_tokens": 4000,
                "output_tokens": 350,
                "tool_calls": [
                    {"name": "edit_file", "args": {"Path": f'"{mod_abs}"'}},
                    {"name": "write_file", "args": {"Path": f'"{ext_abs}"'}},
                    {"name": "run_command", "args": {"CommandLine": '"pytest -v --token GITEA_TOKEN=ghp_1234567890abcdefghij123456 && Authorization: Bearer secret_xyz"'}},
                    {"name": "invoke_subagent", "args": {"Role": '"Unit Worker"'}},
                ],
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-16T10:00:02Z",
                "content": "Command exited with code 0\n\nCommand output:\n2 passed in 0.12s (api_key=sk-1234567890abcdefghijklmno)",
            },
            {
                "step_index": 3,
                "type": "GENERIC",
                "created_at": "2026-12-16T10:00:03Z",
                "content": 'Subagent started with conversationId: "child-99887766"',
            },
            {
                "step_index": 4,
                "type": "CHECKPOINT",
                "created_at": "2026-12-16T10:00:04Z",
                "content": "compacted",
            },
        ]
        parent_t.write_text("\n".join(json.dumps(x) for x in parent_lines) + "\n", encoding="utf-8")

        child_lines = [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T10:00:05Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 800,
                "cache_read_tokens": 0,
                "output_tokens": 200,
                "tool_calls": [
                    {"name": "run_command", "args": {"CommandLine": '"ruff check src/"'}},
                ],
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-16T10:00:06Z",
                "content": "Command exited with code 1\n\nCommand output:\nsrc/module.py:1:1: F401 unused import",
            },
        ]
        child_t.write_text("\n".join(json.dumps(x) for x in child_lines) + "\n", encoding="utf-8")

        # 1. Execute real AGY hooks.json commands (Stop on parent & child)
        agy_hooks = json.loads((self.root / ".agents/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("sdd-trace", agy_hooks)
        agy_start_cmd = agy_hooks["sdd-trace"]["SessionStart"][0]["command"]
        agy_stop_cmd = agy_hooks["sdd-trace"]["Stop"][0]["command"]

        for cid, tpath in (("parent-11223344", parent_t), ("child-99887766", child_t)):
            stop_res = subprocess.run(
                agy_stop_cmd,
                shell=True,
                cwd=self.root / ".agents",
                input=json.dumps({"conversationId": cid, "transcriptPath": str(tpath)}),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(stop_res.returncode, 0, stop_res.stderr)
            self.assertEqual(json.loads(stop_res.stdout), {})

        # Re-running Stop on unchanged transcript must be cursor-idempotent
        stop_dup = subprocess.run(
            agy_stop_cmd,
            shell=True,
            cwd=self.root / ".agents",
            input=json.dumps({"conversationId": "parent-11223344", "transcriptPath": str(parent_t)}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(stop_dup.returncode, 0, stop_dup.stderr)

        # 2. Simulate human manual edit in vacuum between turns -> AGY SessionStart detects external_edit
        self.write("src/module.py", "value = 99\n")
        start_res = subprocess.run(
            agy_start_cmd,
            shell=True,
            cwd=self.root / ".agents",
            input=json.dumps({"conversationId": "next-55667788", "transcriptPath": ""}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(start_res.returncode, 0, start_res.stderr)
        start_payload = json.loads(start_res.stdout)
        self.assertEqual(set(start_payload.keys()), {"injectSteps"})
        injected = start_payload["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("[SDD Live Trace]", injected)
        self.assertIn("ALERT external_edit", injected)
        self.assertIn("src/module.py", injected)

        # 3. Verify Codex hooks.json SessionStart & Stop[1] run cleanly from nested directory
        codex_hooks = json.loads((self.root / ".codex/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("SessionStart", codex_hooks["hooks"])
        self.assertEqual(len(codex_hooks["hooks"]["Stop"]), 2)
        for handler, expected_key in (
            (codex_hooks["hooks"]["SessionStart"][0]["hooks"][0], "hookSpecificOutput"),
            (codex_hooks["hooks"]["Stop"][1]["hooks"][0], None),
        ):
            if os.name == "nt":
                shell = shutil.which("pwsh") or shutil.which("powershell")
                cmd = [shell, "-NoProfile", "-NonInteractive", "-Command", handler["commandWindows"]]
            else:
                cmd = ["sh", "-c", handler["command"]]
            cres = self.run_command(cmd, cwd=self.root / "src", input='{"session_id":"codex-1"}')
            self.assertEqual(cres.returncode, 0, cres.stderr)
            cpayload = json.loads(cres.stdout)
            if expected_key:
                self.assertIn(expected_key, cpayload)
            else:
                self.assertEqual(cpayload, {})

        # 4. Compile tracked evidence-ledger.jsonl & verify redaction, outside-repo filtering, child linkage, idempotency
        comp1 = self.script(TRACE, "compile", "001", "--json")
        self.assertEqual(comp1.returncode, 0, comp1.stderr)
        comp_data = json.loads(comp1.stdout)
        ledger_path = self.iteration / "evidence-ledger.jsonl"
        self.assertTrue(ledger_path.is_file())
        ledger_text = ledger_path.read_text(encoding="utf-8")
        # Secrets must be redacted; real repo paths preserved; outside artifact path excluded
        self.assertNotIn("ghp_1234567890", ledger_text)
        self.assertNotIn("secret_xyz", ledger_text)
        self.assertNotIn("sk-1234567890", ledger_text)
        self.assertIn("[REDACTED]", ledger_text)
        self.assertIn("src/module.py", ledger_text)
        self.assertNotIn("outside_artifact.html", ledger_text)
        # Child linked to parent
        records = [json.loads(ln) for ln in ledger_text.splitlines() if ln.strip()]
        child_recs = [r for r in records if r.get("session_id") == "child-99887766"]
        self.assertTrue(child_recs and all(r.get("parent_session_id") == "parent-11223344" for r in child_recs))

        # Recompile after deleting local .sdd/.trace/ (simulating fresh Git clone) preserves IDs and session tokens
        shutil.rmtree(self.root / ".sdd/.trace")
        comp2 = self.script(TRACE, "compile", "001", "--json")
        self.assertEqual(comp2.returncode, 0, comp2.stderr)
        self.assertEqual(json.loads(comp2.stdout)["events"], comp_data["events"])
        records_after = [json.loads(ln) for ln in ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(
            [r["ev_id"] for r in records],
            [r["ev_id"] for r in records_after],
        )

        # 5. Bounded query CLI: summary, blame, timeline, query (--failed, --grep), show
        sum_res = self.script(TRACE, "summary", "001")
        self.assertEqual(sum_res.returncode, 0, sum_res.stderr)
        self.assertIn("SDD Trace Summary", sum_res.stdout)
        self.assertIn("children: 1", sum_res.stdout)

        bl_res = self.script(TRACE, "blame", "src/module.py")
        self.assertEqual(bl_res.returncode, 0, bl_res.stderr)
        self.assertIn("stable calibration", bl_res.stdout)
        self.assertIn("external_edit", bl_res.stdout)

        tl_res = self.script(TRACE, "timeline", "001")
        self.assertEqual(tl_res.returncode, 0, tl_res.stderr)
        self.assertIn("checkpoint", tl_res.stdout)

        fail_res = self.script(TRACE, "query", "--iter", "001", "--failed", "--json")
        self.assertEqual(fail_res.returncode, 0, fail_res.stderr)
        failed_events = json.loads(fail_res.stdout)["events"]
        self.assertEqual(len(failed_events), 1)
        self.assertEqual(failed_events[0]["exit_code"], 1)
        ev_id = failed_events[0]["ev_id"]

        show_res = self.script(TRACE, "show", ev_id)
        self.assertEqual(show_res.returncode, 0, show_res.stderr)
        self.assertIn("ruff check src/", show_res.stdout)
        self.assertIn("F401", show_res.stdout)

        # 6. HTML Plan View renders Atomic Trace card offline without breaking JS or snapshot
        self.record_verified()
        out_dir = tempfile.TemporaryDirectory(prefix="sdd trace html ")
        self.addCleanup(out_dir.cleanup)
        json_out = Path(out_dir.name) / "trace_plan.json"
        r_res = self.script(RENDER, "001", "--json-out", str(json_out))
        self.assertEqual(r_res.returncode, 0, r_res.stderr)
        view_data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertIsNotNone(view_data.get("trace"))
        self.assertEqual(view_data["trace"]["commands_failed"], 1)
        self.assertEqual(view_data["trace"]["commands_passed"], 1)
        html_text = (self.iteration / "plan-view.html").read_text(encoding="utf-8")
        self.assertIn("原子执行账本", html_text)
        self.assertNotIn("https://", html_text)
        self.assertNotIn("http://", html_text)
        self.assertEqual(self.script(SNAPSHOT, "001", "--check").returncode, 0)
        node = shutil.which("node")
        if node:
            m = re.search(r"<script>(.*)</script>", html_text, re.S)
            self.assertIsNotNone(m)
            js_file = Path(out_dir.name) / "trace-view.js"
            js_file.write_text(m.group(1), encoding="utf-8")
            chk = self.run_command([node, "--check", str(js_file)])
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_v1_trace_v221_midturn_compile_bg_tasks_query_aliases_and_compaction(self):
        self.bind_feature_branch()
        self.write("src/module.py", "value = 10\n")
        tdir = tempfile.TemporaryDirectory(prefix="sdd v221 ")
        self.addCleanup(tdir.cleanup)
        live_t = Path(tdir.name) / "transcript_full.jsonl"
        mod_abs = (self.root / "src/module.py").resolve().as_posix()

        # Simulate a live mid-turn Verifier/Implementer transcript BEFORE Stop has fired:
        # - Repeated edits to src/module.py (2x -> must collapse into 1 file_mut with edits=2)
        # - Backgrounded slow command (must NOT shift exit_code of subsequent sync command!)
        # - Multi-line inline failed probe script (must compact to 1-line summary)
        # - Self-referential sdd_trace.py query command (must be excluded from ledger)
        # - Background task completion SYSTEM_MESSAGE (must upgrade [bg] exit_code=0)
        # - Sync final command code_snapshot.py --check (must get exit_code=0, NOT None!)
        # - Trailing IN-FLIGHT PLANNER_RESPONSE running sdd_trace.py compile (no GENERIC yet -> must NOT be consumed!)
        multiline_probe = "@'\nimport sys\nfor i in range(20):\n    print('probe line', i)\n'@ | python -"
        lines = [
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T12:00:01Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 1000,
                "cache_read_tokens": 2000,
                "output_tokens": 100,
                "tool_calls": [
                    {"name": "edit_file", "args": {"Path": f'"{mod_abs}"'}},
                    {"name": "run_command", "args": {"CommandLine": '"pytest -v"'}},
                ],
            },
            {
                "step_index": 2,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:02Z",
                "content": "Applied 1 edit",
            },
            {
                "step_index": 3,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:03Z",
                "content": "Tool is running as a background task with task id: midturn-1/task-99\nTask logs are available at: foo.log",
            },
            {
                "step_index": 4,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T12:00:04Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 500,
                "cache_read_tokens": 3000,
                "output_tokens": 80,
                "tool_calls": [
                    {"name": "edit_file", "args": {"Path": f'"{mod_abs}"'}},
                    {"name": "run_command", "args": {"CommandLine": json.dumps(multiline_probe)}},
                    {"name": "run_command", "args": {"CommandLine": '"python .agents/scripts/sdd_trace.py summary 001"'}},
                ],
            },
            {
                "step_index": 5,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:05Z",
                "content": "Applied 1 edit",
            },
            {
                "step_index": 6,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:06Z",
                "content": "Command exited with code 1\n\nCommand output:\nNameError: bad probe",
            },
            {
                "step_index": 7,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:07Z",
                "content": "Command exited with code 0\n\nCommand output:\nSDD Trace Summary",
            },
            {
                "step_index": 8,
                "type": "SYSTEM_MESSAGE",
                "created_at": "2026-12-16T12:00:08Z",
                "content": 'Task id "midturn-1/task-99" finished with result:\nDuration: 14s\nCommand exited with code 0.\n\nCommand output:\n12 passed in 1.2s',
            },
            {
                "step_index": 9,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T12:00:09Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 400,
                "cache_read_tokens": 3500,
                "output_tokens": 60,
                "tool_calls": [
                    {"name": "run_command", "args": {"CommandLine": '"python .agents/skills/sdd-verify/scripts/code_snapshot.py 001 --check"'}},
                ],
            },
            {
                "step_index": 10,
                "type": "GENERIC",
                "created_at": "2026-12-16T12:00:10Z",
                "content": "Command exited with code 0.\n\nCommand output:\nSDD snapshot matches the current code and Plan.",
            },
            {
                "step_index": 11,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-16T12:00:11Z",
                "model": "gemini-4-neon-xhigh",
                "input_tokens": 300,
                "cache_read_tokens": 3900,
                "output_tokens": 50,
                "tool_calls": [
                    {"name": "run_command", "args": {"CommandLine": '"python .agents/scripts/sdd_trace.py compile 001"'}},
                ],
            },
        ]
        live_t.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

        live_env = {
            **os.environ,
            "ANTIGRAVITY_CONVERSATION_ID": "midturn-sess-1",
            "SDD_TRACE_TRANSCRIPT": str(live_t),
        }

        # 1. Mid-turn compile (NO Stop hook has ever fired!) must harvest steps 1..10 while leaving in-flight step 11
        comp = self.script(TRACE, "compile", "001", "--json", env=live_env)
        self.assertEqual(comp.returncode, 0, comp.stderr)
        ledger = [json.loads(ln) for ln in (self.iteration / "evidence-ledger.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]

        # File edits collapsed: 2 edits to src/module.py -> 1 record with edits=2
        fmuts = [r for r in ledger if r.get("op") == "file_mut"]
        self.assertEqual(len(fmuts), 1)
        self.assertEqual(fmuts[0].get("edits"), 2)
        self.assertIn("(2x)", fmuts[0].get("summary", ""))

        # Commands: pytest (upgraded from bg -> exit 0), inline probe (compacted 1-line, exit 1), code_snapshot (exit 0);
        # self-trace sdd_trace.py summary MUST be excluded!
        cmds = [r for r in ledger if r.get("op") == "cmd"]
        self.assertEqual(len(cmds), 3, cmds)
        by_cmd = {c["command"]: c for c in cmds}
        self.assertEqual(by_cmd["pytest -v"]["exit_code"], 0)
        self.assertIn("12 passed", by_cmd["pytest -v"].get("output_summary", ""))
        snap_rec = next(c for c in cmds if "code_snapshot.py" in c["command"])
        self.assertEqual(snap_rec["exit_code"], 0)
        self.assertIn("SDD snapshot matches", snap_rec.get("output_summary", ""))
        probe_rec = next(c for c in cmds if "5 lines" in c["command"])
        self.assertEqual(probe_rec["exit_code"], 1)
        self.assertNotIn("\n", probe_rec["command"])
        self.assertFalse(any("sdd_trace.py" in c["command"] for c in cmds))

        # 2. Natural CLI query aliases: positional iteration + --kind / --type
        q_pos = self.script(TRACE, "query", "001", "--kind", "cmd", "--json", env=live_env)
        self.assertEqual(q_pos.returncode, 0, q_pos.stderr)
        self.assertEqual(len(json.loads(q_pos.stdout)["events"]), 3)
        q_type = self.script(TRACE, "query", "001", "--type", "file_mut", "--json", env=live_env)
        self.assertEqual(q_type.returncode, 0, q_type.stderr)
        self.assertEqual(len(json.loads(q_type.stdout)["events"]), 1)

        # 3. Once step 11 completes + another sync command runs in step 13, Stop harvests only the new tail cleanly
        with live_t.open("a", encoding="utf-8") as fh:
            for extra in (
                {"step_index": 12, "type": "GENERIC", "created_at": "2026-12-16T12:00:12Z", "content": "Command exited with code 0.\n\nCommand output:\nCompiled"},
                {"step_index": 13, "type": "PLANNER_RESPONSE", "created_at": "2026-12-16T12:00:13Z", "model": "gemini-4-neon-xhigh", "input_tokens": 200, "cache_read_tokens": 4100, "output_tokens": 40, "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"ruff check src/"'}}]},
                {"step_index": 14, "type": "GENERIC", "created_at": "2026-12-16T12:00:14Z", "content": "Command exited with code 0.\n\nCommand output:\nAll checks passed!"},
            ):
                fh.write(json.dumps(extra) + "\n")
        stop_res = self.script(
            TRACE,
            "--agy-stop",
            input=json.dumps({"conversationId": "midturn-sess-1", "transcriptPath": str(live_t)}),
            env=live_env,
        )
        self.assertEqual(stop_res.returncode, 0, stop_res.stderr)
        comp2 = self.script(TRACE, "compile", "001", "--json", env=live_env)
        self.assertEqual(comp2.returncode, 0, comp2.stderr)
        ledger2 = [json.loads(ln) for ln in (self.iteration / "evidence-ledger.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
        ruff_recs = [r for r in ledger2 if r.get("op") == "cmd" and "ruff check" in r.get("command", "")]
        self.assertEqual(len(ruff_recs), 1)
        self.assertEqual(ruff_recs[0]["exit_code"], 0)

        # 4. Cross-repo guard: an outer session with a different ANTIGRAVITY_PROJECT_ID must NEVER bleed into this repo
        other_env = {
            **os.environ,
            "ANTIGRAVITY_CONVERSATION_ID": "other-repo-conv-999",
            "ANTIGRAVITY_PROJECT_ID": "proj-other-repo",
        }
        other_env.pop("SDD_TRACE_TRANSCRIPT", None)
        comp3 = self.script(TRACE, "compile", "001", "--json", env=other_env)
        self.assertEqual(comp3.returncode, 0, comp3.stderr)
        cursors_after = json.loads((self.root / ".sdd/.trace/cursors.json").read_text(encoding="utf-8"))
        self.assertNotIn("other-repo-conv-999", cursors_after.get("sessions", {}))


class SddSyncTests(unittest.TestCase):
    def setUp(self):
        self._iso_tmp = tempfile.TemporaryDirectory(prefix="sdd-sync-iso-")
        self.addCleanup(self._iso_tmp.cleanup)
        iso_root = Path(self._iso_tmp.name)
        self._iso_repos_path = iso_root / "repos.json"
        self._iso_plugin_dir = iso_root / "global-plugin" / "gantry-sdd"
        self._iso_bin_dir = iso_root / "local-bin"

    def _run_sync(self, *args, cwd=None, env=None):
        sync_script = REPO / ".agents/scripts/sdd_sync.py"
        merged_env = os.environ.copy()
        merged_env.setdefault("SDD_SYNC_REPOS_PATH", str(self._iso_repos_path))
        merged_env.setdefault("GANTRY_SDD_AGY_PLUGIN_DIR", str(self._iso_plugin_dir))
        merged_env.setdefault("SDD_SYNC_BIN_DIR", str(self._iso_bin_dir))
        if env:
            merged_env.update(env)
        return subprocess.run(
            [sys.executable, str(sync_script), *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=merged_env,
        )

    def _init_repo(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        for cmd in (
            ["git", "init", "-q", "-b", "main"],
            ["git", "config", "user.name", "SDD Test"],
            ["git", "config", "user.email", "sdd@example.invalid"],
        ):
            r = subprocess.run(cmd, cwd=str(path), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_sync_install_idempotent_guards_pruning_and_dry_run(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-sync-test-")
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "downstream"
        self._init_repo(target)

        # Pre-existing downstream repo state that MUST be preserved
        (target / ".gitignore").write_text("node_modules/\ndist/\n", encoding="utf-8")
        (target / "README.md").write_text("# Downstream Project\n", encoding="utf-8")
        (target / ".memory").mkdir()
        (target / ".memory/context.md").write_text("# Downstream Memory\n", encoding="utf-8")
        (target / ".sdd/001-existing").mkdir(parents=True)
        (target / ".sdd/001-existing/plan-index.md").write_text("# Existing\n", encoding="utf-8")
        (target / ".agents/skills/my-custom-skill").mkdir(parents=True)
        (target / ".agents/skills/my-custom-skill/SKILL.md").write_text("# Custom Skill\n", encoding="utf-8")
        (target / ".agents/skills/sdd-plan").mkdir(parents=True)
        (target / ".agents/skills/sdd-plan/obsolete.md").write_text("stale\n", encoding="utf-8")

        # 1. Dry-run makes zero changes
        dry = self._run_sync(str(target), "--source", str(REPO), "--dry-run", "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        dry_data = json.loads(dry.stdout)
        self.assertTrue(dry_data["dry_run"])
        self.assertIn("AGENTS.md", dry_data["created"])
        self.assertIn(".agents/skills/sdd-plan/obsolete.md", dry_data["pruned"])
        self.assertFalse((target / "AGENTS.md").exists())
        self.assertTrue((target / ".agents/skills/sdd-plan/obsolete.md").exists())

        # 2. Real sync installs framework, prunes stale sdd-plan file, preserves custom state
        res = self._run_sync(str(target), "--source", str(REPO), "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["check"]["status"], "passed")
        self.assertTrue((target / "AGENTS.md").is_file())
        self.assertTrue((target / ".agents/scripts/sdd_sync.py").is_file())
        self.assertTrue((target / ".agents/.sdd-version.json").is_file())
        self.assertFalse((target / ".agents/skills/sdd-plan/obsolete.md").exists())
        # Preserved target assets
        self.assertEqual((target / "README.md").read_text(encoding="utf-8"), "# Downstream Project\n")
        self.assertEqual((target / ".memory/context.md").read_text(encoding="utf-8"), "# Downstream Memory\n")
        self.assertFalse((target / ".memory/project-map.md").exists())
        self.assertFalse((target / "tests/test_sdd_checks.py").exists())
        self.assertTrue((target / ".agents/skills/my-custom-skill/SKILL.md").is_file())
        self.assertTrue((target / ".sdd/001-existing/plan-index.md").is_file())
        gi = (target / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("node_modules/", gi)
        self.assertIn(".sdd/.trace/", gi)

        # 3. Second sync is completely idempotent
        res2 = self._run_sync(str(target), "--source", str(REPO), "--json")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        data2 = json.loads(res2.stdout)
        self.assertEqual(data2["created"], [])
        self.assertEqual(data2["updated"], [])
        self.assertEqual(data2["pruned"], [])
        self.assertEqual(data2["gitignore"]["added"], [])

        # 4. Customized AGENTS.md is preserved unless --force-agents is passed
        (target / "AGENTS.md").write_text("# My Custom Repo Rules\nDo custom things.\n", encoding="utf-8")
        res3 = self._run_sync(str(target), "--source", str(REPO), "--json")
        self.assertEqual(res3.returncode, 0, res3.stderr)
        data3 = json.loads(res3.stdout)
        self.assertEqual(len(data3["conflicts"]), 1)
        self.assertEqual(data3["conflicts"][0]["path"], "AGENTS.md")
        self.assertIn("# My Custom Repo Rules", (target / "AGENTS.md").read_text(encoding="utf-8"))

        res4 = self._run_sync(str(target), "--source", str(REPO), "--force-agents", "--json")
        self.assertEqual(res4.returncode, 0, res4.stderr)
        data4 = json.loads(res4.stdout)
        self.assertEqual(data4["conflicts"], [])
        self.assertIn("AGENTS.md", data4["updated"])
        self.assertIn("Spec-Driven Development (SDD)", (target / "AGENTS.md").read_text(encoding="utf-8"))

        # 5. Self-sync into upstream starter repo is refused
        self_res = self._run_sync(str(REPO), "--source", str(REPO), "--dry-run")
        self.assertNotEqual(self_res.returncode, 0)
        self.assertIn("Refusing to sync", self_res.stderr)

    def test_sync_user_config_and_env_override_and_excludes_codex_env(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-sync-cfg-")
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "downstream"
        self._init_repo(target)
        cfg_file = Path(temp.name) / "config.json"
        cfg_file.write_text(
            json.dumps({"source": str(REPO), "local_path": str(REPO)}),
            encoding="utf-8",
        )
        env = {
            **os.environ,
            "SDD_SYNC_CONFIG": str(cfg_file),
        }
        env.pop("SDD_SYNC_SOURCE", None)
        env.pop("SDD_SYNC_LOCAL_PATH", None)
        env.pop("SDD_SYNC_FALLBACK_URL", None)

        sync_script = REPO / ".agents/scripts/sdd_sync.py"
        res = subprocess.run(
            [sys.executable, str(sync_script), str(target), "--local", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["check"]["status"], "passed")
        self.assertFalse((target / ".codex/.env").exists())
        self.assertIn(".codex/.env", (target / ".gitignore").read_text(encoding="utf-8"))

    def test_sync_pre_manifest_agents_upgrade_vs_custom_section(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-sync-agents-")
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "legacy-repo"
        self._init_repo(target)

        # Pure older SDD AGENTS.md (no .sdd-version.json yet) -> upgrades seamlessly
        legacy_sdd = "# Agent Instructions\n\nThis repository uses Spec-Driven Development (SDD).\n\n## Required SDD flow\nOld rule.\n"
        (target / "AGENTS.md").write_text(legacy_sdd, encoding="utf-8")
        r1 = self._run_sync(str(target), "--source", str(REPO), "--json")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        d1 = json.loads(r1.stdout)
        self.assertEqual(d1["conflicts"], [])
        self.assertIn("AGENTS.md", d1["updated"])

        # Remove manifest and add a custom section -> must be preserved as conflict
        (target / ".agents/.sdd-version.json").unlink()
        (target / "AGENTS.md").write_text(
            legacy_sdd + "\n## Custom Deployment Rules\nNever touch prod.\n",
            encoding="utf-8",
        )
        r2 = self._run_sync(str(target), "--source", str(REPO), "--json")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        d2 = json.loads(r2.stdout)
        self.assertEqual(len(d2["conflicts"]), 1)
        self.assertIn("Custom Deployment Rules", d2["conflicts"][0]["reason"])
        self.assertIn("Never touch prod.", (target / "AGENTS.md").read_text(encoding="utf-8"))

    def test_sdd_stage_end_to_end_and_slim_verify_delivery_contracts(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-stage-")
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "work"
        self._init_repo(repo)
        # Sync starter framework into disposable repo
        r_sync = self._run_sync(str(repo), "--source", str(REPO), "--json")
        self.assertEqual(r_sync.returncode, 0, r_sync.stderr)
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: install sdd"], cwd=repo, check=True, capture_output=True)

        stage_py = repo / ".agents/scripts/sdd_stage.py"
        self.assertTrue(stage_py.is_file())

        def run_stage(*args: str):
            return subprocess.run(
                [sys.executable, str(stage_py), *args],
                cwd=repo,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

        # 1. plan-init allocates 001-slim-flow and binds feature branch
        r_init = run_stage("plan-init", "slim-flow")
        self.assertEqual(r_init.returncode, 0, r_init.stderr)
        self.assertIn("001-slim-flow", r_init.stdout)
        cur_branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo, text=True
        ).strip()
        self.assertEqual(cur_branch, "feat/sdd-001-slim-flow")

        it_dir = repo / ".sdd/001-slim-flow"
        (it_dir / "plan-index.md").write_text(
            "# Plan Index — Human Review Brief (Lite)\n\n"
            "## 1. Metadata & Branch\n\n"
            "- Iteration: `001-slim-flow`\n"
            "- Plan mode: Lite\n"
            "- Status: Approved\n"
            "- Branch: `feat/sdd-001-slim-flow`\n"
            "- Base branch: `main`\n"
            "- Base commit: `0000000`\n"
            "- Active wave: Wave 1 (`P01`)\n\n"
            "## 2. Human Review Brief\n\n"
            "- **Problem & Goal**: 验证精简阶段脚本。\n\n"
            "## 5. Approval\n\n"
            "- Status: Approved\n",
            encoding="utf-8",
        )
        (it_dir / "plans/01-slim.md").write_text(
            "# Plan 1 — slim (Agent Execution Spec · Lite)\n\n"
            "## 1. Metadata\n\n- Plan ID: P01\n- Status: Approved\n\n"
            "## 5. Task\n\n- [x] T1 — 新增模块\n  - Expected files: `src/app.py`\n  - Deviation / Note: None\n",
            encoding="utf-8",
        )

        # 2. plan-render generates plan-view.html
        r_render = run_stage("plan-render", "001")
        self.assertEqual(r_render.returncode, 0, r_render.stderr)
        self.assertTrue((it_dir / "plan-view.html").is_file())

        # Create a code change and a pre-existing unrelated working-tree file before Verify
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/app.py").write_text("VALUE = 1\n", encoding="utf-8")
        (repo / "notes-unrelated.txt").write_text("keep untouched\n", encoding="utf-8")

        # 3. verify-prep writes machine header/facts and semantic skeleton
        r_vprep = run_stage("verify-prep", "001")
        self.assertEqual(r_vprep.returncode, 0, r_vprep.stderr)
        vpath = it_dir / "verify.md"
        vtext = vpath.read_text(encoding="utf-8")
        self.assertIn("<!-- sdd:machine-header:start -->", vtext)
        self.assertIn("<!-- sdd:machine-facts:start -->", vtext)
        self.assertIn("## 2. G1 Checklist", vtext)
        self.assertIn("src/app.py", vtext)

        # Fill semantic sections
        vtext = vtext.replace(
            "- [ ] `R1` — Pending",
            "- [x] `R1` (`V1`): `Pass` — `src/app.py` exports `VALUE = 1`",
        ).replace(
            "## 4. Unverified / Human Checks\n\nNone.",
            "## 4. Unverified / Human Checks\n\n- Live smoke after merge (G2).",
        ).replace(
            "Pending verification.",
            "All G1 checks passed cleanly.",
        )
        vpath.write_text(vtext, encoding="utf-8")

        # Re-running verify-prep must preserve semantic edits
        r_vprep2 = run_stage("verify-prep", "001")
        self.assertEqual(r_vprep2.returncode, 0, r_vprep2.stderr)
        self.assertIn("Live smoke after merge (G2).", vpath.read_text(encoding="utf-8"))

        # 4. verify-finalize refuses Passed + Incomplete
        r_bad_exec = run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Incomplete")
        self.assertNotEqual(r_bad_exec.returncode, 0)

        # 5. verify-finalize refuses Passed if code drifted after verify-prep
        (repo / "src/app.py").write_text("VALUE = 2\n", encoding="utf-8")
        r_drift = run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Complete")
        self.assertNotEqual(r_drift.returncode, 0)

        # Re-prep on current code, then finalize Passed + Complete
        self.assertEqual(run_stage("verify-prep", "001").returncode, 0)
        r_vfin = run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Complete")
        self.assertEqual(r_vfin.returncode, 0, r_vfin.stderr)
        final_v = vpath.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^- Overall result: Passed\s*$", final_v, re.M)), 1)
        self.assertIn("Matched", final_v)

        # 6. deliver-prep auto-generates delivery.md (0 LLM tokens) and passes delivery gate
        r_dprep = run_stage("deliver-prep", "001", "--type", "feat", "--summary", "add slim stage")
        self.assertEqual(r_dprep.returncode, 0, r_dprep.stderr)
        dpath = it_dir / "delivery.md"
        self.assertTrue(dpath.is_file())
        dtext = dpath.read_text(encoding="utf-8")
        self.assertIn("sdd:auto-generated", dtext)
        self.assertIn("Live smoke after merge (G2).", dtext)

        # Stage only in-scope files and verify --check-staged passes while listing unrelated file as excluded
        subprocess.run(
            ["git", "add", "src/app.py", ".sdd/001-slim-flow/plan-index.md", ".sdd/001-slim-flow/plans/01-slim.md", ".sdd/001-slim-flow/verify.md", ".sdd/001-slim-flow/delivery.md"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        r_dprep_staged = run_stage("deliver-prep", "001", "--type", "feat", "--summary", "add slim stage", "--check-staged")
        self.assertEqual(r_dprep_staged.returncode, 0, r_dprep_staged.stderr)
        dtext2 = dpath.read_text(encoding="utf-8")
        self.assertIn("notes-unrelated.txt", dtext2)
        self.assertIn("src/app.py", dtext2)

    def _setup_stage_repo(self, prefix: str = "sdd-p01-"):
        temp = tempfile.TemporaryDirectory(prefix=prefix)
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name) / "work"
        self._init_repo(repo)
        r_sync = self._run_sync(str(repo), "--source", str(REPO), "--json")
        self.assertEqual(r_sync.returncode, 0, r_sync.stderr)
        (repo / ".memory").mkdir(exist_ok=True)
        (repo / ".memory/context.md").write_text(
            "# Shared Context\n\n"
            "## Current Focus\nTest focus.\n\n"
            "## Active Iteration\n`001-demo-flow` — Active.\n\n"
            "## Open Decisions and Blockers\nNone\n\n"
            "## Recent Activity\n\n"
            "2026-12-20 — plan: Initialized test repo; .sdd/001-demo-flow/plan-index.md.\n\n"
            "## Next Action\nDeliver 001.\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: install sdd"], cwd=repo, check=True, capture_output=True)
        stage_py = repo / ".agents/scripts/sdd_stage.py"

        def run_stage(*args: str):
            return subprocess.run(
                [sys.executable, str(stage_py), *args],
                cwd=repo,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

        return Path(temp.name), repo, run_stage

    def test_sdd_stage_status_json_five_states(self):
        _, repo, run_stage = self._setup_stage_repo("sdd-status-")

        # Add a direct record for history parsing
        (repo / ".sdd/direct").mkdir(parents=True, exist_ok=True)
        (repo / ".sdd/direct/2026-12-25-hotfix-typo.md").write_text(
            "# Direct Change Record — Fix Typo\n\nDone.\n",
            encoding="utf-8",
        )

        # 1. Idle state on protected main branch
        r_idle = run_stage("status", "--json")
        self.assertEqual(r_idle.returncode, 0, r_idle.stderr)
        d_idle = json.loads(r_idle.stdout)
        self.assertEqual(d_idle["view_state"], "idle")
        self.assertTrue(d_idle["repo"]["is_protected_branch"])
        self.assertIsNone(d_idle["active_iteration"])
        self.assertEqual(len(d_idle["history"]["direct_records"]), 1)

        # 2. plan-init --json + Planned -> plan_review
        r_init = run_stage("plan-init", "demo-flow", "--json")
        self.assertEqual(r_init.returncode, 0, r_init.stderr)
        init_data = json.loads(r_init.stdout)
        self.assertTrue(init_data["ok"])
        self.assertEqual(init_data["iteration"], "001-demo-flow")
        self.assertEqual(init_data["branch"], "feat/sdd-001-demo-flow")

        it_dir = repo / ".sdd/001-demo-flow"
        (it_dir / "plan-index.md").write_text(
            "# Plan Index\n\n## 1. Metadata & Branch\n\n"
            "- Iteration: `001-demo-flow`\n- Plan mode: Full\n- Status: Planned\n"
            "- Branch: `feat/sdd-001-demo-flow`\n- Base branch: `main`\n- Base commit: `0000000`\n\n"
            "## 2. Human Review Brief\n\n"
            "- **Problem**: 测试五态状态机。\n\n"
            "#### Plan Catalog\n\n"
            "| Wave | Plan ID | Outcome | Depends on | Status | Spec Link |\n"
            "|---|---|---|---|---|---|\n"
            "| Wave 1 | P01 | Core | None | Planned | `plans/01-core.md` |\n\n"
            "#### Open Decisions\n\n"
            "| Decision ID | Decision Question | Options | Recommendation | Blocking Approval? |\n"
            "|---|---|---|---|---|\n"
            "| None | Clear | - | - | No |\n\n"
            "## 5. Approval\n\n- Status: Pending human review\n- Approved by:\n- Approval date:\n",
            encoding="utf-8",
        )
        (it_dir / "plans/01-core.md").write_text(
            "# Plan 1 — Core Module (Agent Execution Spec)\n\n"
            "## 1. Metadata\n\n- Plan ID: P01\n- Wave / Target Baseline: Wave 1 (`b1`)\n- Status: Planned\n- Depends on: None\n- Requirement IDs: R1\n\n"
            "## 5. Task\n\n"
            "- [ ] T1 — Add core module\n  - Expected files: `src/core.py`\n"
            "- [ ] T2 — Add test\n  - Expected files: `tests/test_core.py`\n\n"
            "## 7. Risks & Approval\n\n### Approval\n\n- Status: Pending human review\n- Approved by:\n- Approval date:\n",
            encoding="utf-8",
        )

        d_pr = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_pr["view_state"], "plan_review")
        self.assertEqual(d_pr["active_iteration"]["tasks_summary"], {"done": 0, "total": 2})
        self.assertEqual(d_pr["active_iteration"]["waves"][0]["tasks"][0]["expected_files"], ["src/core.py"])

        # 3. Approve -> running
        r_app = run_stage("plan-approve", "001", "--json")
        self.assertEqual(r_app.returncode, 0, r_app.stderr)
        d_run = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_run["view_state"], "running")

        # Create expected file + unrelated untracked file to test file classification
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/core.py").write_text("X = 1\n", encoding="utf-8")
        (repo / "scratch.tmp").write_text("temp\n", encoding="utf-8")
        d_files = json.loads(run_stage("status", "--json").stdout)["active_iteration"]["files"]
        by_path = {f["path"]: f for f in d_files}
        self.assertTrue(by_path["src/core.py"]["default_selected"])
        self.assertTrue(by_path["src/core.py"]["in_expected"])
        self.assertFalse(by_path["scratch.tmp"]["default_selected"])
        self.assertEqual(by_path["scratch.tmp"]["category"], "untracked_extra")

        # 4. Verify Passed -> verified
        self.assertEqual(run_stage("verify-prep", "001").returncode, 0)
        self.assertEqual(run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Complete").returncode, 0)
        d_ver = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_ver["view_state"], "verified")
        self.assertTrue(d_ver["active_iteration"]["verify"]["snapshot_fresh"])

        # 5. Drift after Passed -> drift_or_failed
        (repo / "src/core.py").write_text("X = 2\n", encoding="utf-8")
        d_drift = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_drift["view_state"], "drift_or_failed")
        self.assertFalse(d_drift["active_iteration"]["verify"]["snapshot_fresh"])
        self.assertIn("src/core.py", d_drift["active_iteration"]["verify"]["drift_files"])

        # Explicit Failed verify -> drift_or_failed
        self.assertEqual(run_stage("verify-prep", "001").returncode, 0)
        self.assertEqual(run_stage("verify-finalize", "001", "--result", "Failed", "--execution", "Complete").returncode, 0)
        d_fail = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_fail["view_state"], "drift_or_failed")
        self.assertEqual(d_fail["active_iteration"]["verify"]["overall"], "Failed")

    def test_sdd_stage_plan_approve_blocks_open_decision_and_approves_waves(self):
        _, repo, run_stage = self._setup_stage_repo("sdd-approve-")
        self.assertEqual(run_stage("plan-init", "multi-wave", "--json").returncode, 0)
        it_dir = repo / ".sdd/001-multi-wave"

        index_tpl = (
            "# Plan Index\n\n## 1. Metadata & Branch\n\n"
            "- Iteration: `001-multi-wave`\n- Plan mode: Full\n- Status: Planned\n"
            "- Branch: `feat/sdd-001-multi-wave`\n- Base branch: `main`\n- Base commit: `0000000`\n\n"
            "#### Plan Catalog\n\n"
            "| Wave | Plan ID | Outcome | Depends on | Status | Spec Link |\n"
            "|---|---|---|---|---|---|\n"
            "| Wave 1 | P01 | Base | None | Baselined (b1) | `plans/01-base.md` |\n"
            "| Wave 2 | P02 | Feature | P01 | Planned | `plans/02-feat.md` |\n"
            "| Wave 3 | P03 | Docs | P02 | Planned | `plans/03-docs.md` |\n\n"
            "#### Open Decisions\n\n"
            "| Decision ID | Decision Question | Options | Recommendation | Blocking Approval? |\n"
            "|---|---|---|---|---|\n"
            "{od_row}\n\n"
            "## 5. Approval\n\n- Status: Pending human review\n- Approved by:\n- Approval date:\n"
        )
        (it_dir / "plan-index.md").write_text(
            index_tpl.format(od_row="| OD-01 | Pick storage? | A / B | A | Yes |"),
            encoding="utf-8",
        )
        for num, pid, st in (("01-base", "P01", "Baselined (b1)"), ("02-feat", "P02", "Planned"), ("03-docs", "P03", "Planned")):
            (it_dir / f"plans/{num}.md").write_text(
                f"# Plan {pid}\n\n## 1. Metadata\n\n- Plan ID: {pid}\n- Status: {st}\n\n"
                "## 7. Risks & Approval\n\n### Approval\n\n- Status: Pending\n- Approved by:\n- Approval date:\n",
                encoding="utf-8",
            )

        # Blocking OD-01 rejects approval
        r_blk = run_stage("plan-approve", "001", "--all", "--json")
        self.assertNotEqual(r_blk.returncode, 0)
        blk_data = json.loads(r_blk.stdout)
        self.assertFalse(blk_data["ok"])
        self.assertIn("OD-01", blk_data["error"])

        # Resolve blocking decision (No) and approve only P02
        (it_dir / "plan-index.md").write_text(
            index_tpl.format(od_row="| OD-01 | Pick storage? | A / B | A | No |"),
            encoding="utf-8",
        )
        r_p02 = run_stage("plan-approve", "001", "--waves", "P02", "--json")
        self.assertEqual(r_p02.returncode, 0, r_p02.stderr)
        p02_data = json.loads(r_p02.stdout)
        self.assertTrue(p02_data["ok"])
        self.assertEqual(p02_data["approved_plans"], ["P02"])
        self.assertEqual(p02_data["locked_plans"], ["P01"])
        # Locked P01 stayed Baselined (b1), P02 became Approved, P03 stayed Planned
        self.assertIn("- Status: Baselined (b1)", (it_dir / "plans/01-base.md").read_text(encoding="utf-8"))
        self.assertIn("- Status: Approved", (it_dir / "plans/02-feat.md").read_text(encoding="utf-8"))
        self.assertIn("- Status: Planned", (it_dir / "plans/03-docs.md").read_text(encoding="utf-8"))
        self.assertTrue((it_dir / "plan-view.html").is_file())

        # plan-open --no-browser --json returns file URI
        r_open = run_stage("plan-open", "001", "--no-browser", "--json")
        self.assertEqual(r_open.returncode, 0, r_open.stderr)
        open_data = json.loads(r_open.stdout)
        self.assertTrue(open_data["ok"])
        self.assertTrue(open_data["uri"].startswith("file://"))
        self.assertFalse(open_data["opened"])

    def test_sdd_stage_deliver_exec_selective_staging_commit_and_push(self):
        root_tmp, repo, run_stage = self._setup_stage_repo("sdd-deliver-")
        bare = root_tmp / "origin.git"
        subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
        subprocess.run(["git", "remote", "add", "origin", str(bare)], cwd=repo, check=True)
        subprocess.run(["git", "push", "-u", "origin", "main"], cwd=repo, check=True, capture_output=True)

        self.assertEqual(run_stage("plan-init", "ship-it", "--json").returncode, 0)
        it_dir = repo / ".sdd/001-ship-it"
        (it_dir / "plan-index.md").write_text(
            "# Plan Index\n\n## 1. Metadata & Branch\n\n"
            "- Iteration: `001-ship-it`\n- Plan mode: Lite\n- Status: Approved\n"
            "- Branch: `feat/sdd-001-ship-it`\n- Base branch: `main`\n- Base commit: `0000000`\n\n"
            "## 5. Approval\n\n- Status: Approved\n",
            encoding="utf-8",
        )
        (it_dir / "plans/01-ship.md").write_text(
            "# Plan 1 — Ship\n\n## 1. Metadata\n\n- Plan ID: P01\n- Status: Approved\n\n"
            "## 5. Task\n\n- [x] T1 — Ship feature\n  - Expected files: `src/feature.py`\n",
            encoding="utf-8",
        )
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/feature.py").write_text("READY = True\n", encoding="utf-8")
        (repo / "notes-unrelated.txt").write_text("do not commit me\n", encoding="utf-8")

        self.assertEqual(run_stage("verify-prep", "001").returncode, 0)
        self.assertEqual(run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Complete").returncode, 0)

        # Deliver & push with explicit selected files (excluding notes-unrelated.txt)
        selected = [
            "src/feature.py",
            ".sdd/001-ship-it/plan-index.md",
            ".sdd/001-ship-it/plans/01-ship.md",
            ".sdd/001-ship-it/verify.md",
        ]
        r_deliv = run_stage(
            "deliver-exec",
            "001",
            "--files",
            *selected,
            "--type",
            "feat",
            "--summary",
            "ship selective delivery",
            "--push",
            "--json",
        )
        self.assertEqual(r_deliv.returncode, 0, r_deliv.stdout + r_deliv.stderr)
        data = json.loads(r_deliv.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(data["committed"])
        self.assertTrue(data["pushed"])
        self.assertIn("src/feature.py", data["staged_files"])
        self.assertIn(".sdd/001-ship-it/delivery.md", data["staged_files"])
        self.assertIn(".memory/context.md", data["staged_files"])
        self.assertNotIn("notes-unrelated.txt", data["staged_files"])

        # Unselected dirty file MUST still remain untouched in working tree
        self.assertTrue((repo / "notes-unrelated.txt").is_file())
        status_after = subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True)
        self.assertIn("?? notes-unrelated.txt", status_after)
        self.assertNotIn("src/feature.py", status_after)

        # Bare remote received the branch and commit
        remote_log = subprocess.check_output(
            ["git", "--git-dir", str(bare), "log", "-1", "--pretty=%s", "feat/sdd-001-ship-it"],
            text=True,
        ).strip()
        self.assertEqual(remote_log, "sdd(001): feat ship selective delivery")

        # Memory context updated and status returns to idle
        ctx = (repo / ".memory/context.md").read_text(encoding="utf-8")
        self.assertIn("Delivered `001-ship-it`", ctx)
        d_after = json.loads(run_stage("status", "--json").stdout)
        self.assertEqual(d_after["view_state"], "idle")
        self.assertTrue(d_after["history"]["iterations"][0]["delivered"])

        # Second iteration: verify pre-staged guard rejection and --commit-only (no remote branch created)
        subprocess.run(["git", "checkout", "main"], cwd=repo, check=True, capture_output=True)
        self.assertEqual(run_stage("plan-init", "local-only", "--json").returncode, 0)
        it2 = repo / ".sdd/002-local-only"
        (it2 / "plan-index.md").write_text(
            "# Plan Index\n\n## 1. Metadata & Branch\n\n"
            "- Iteration: `002-local-only`\n- Plan mode: Lite\n- Status: Approved\n"
            "- Branch: `feat/sdd-002-local-only`\n- Base branch: `main`\n- Base commit: `0000000`\n\n"
            "## 5. Approval\n\n- Status: Approved\n",
            encoding="utf-8",
        )
        (it2 / "plans/01-local.md").write_text(
            "# Plan 1 — Local\n\n## 1. Metadata\n\n- Plan ID: P01\n- Status: Approved\n\n"
            "## 5. Task\n\n- [x] T1 — Local change\n  - Expected files: `src/local.py`\n",
            encoding="utf-8",
        )
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/local.py").write_text("LOCAL = 1\n", encoding="utf-8")
        self.assertEqual(run_stage("verify-prep", "002").returncode, 0)
        self.assertEqual(run_stage("verify-finalize", "002", "--result", "Passed", "--execution", "Complete").returncode, 0)

        # Pre-staging an unselected file must be rejected cleanly
        subprocess.run(["git", "add", "notes-unrelated.txt"], cwd=repo, check=True, capture_output=True)
        r_pre = run_stage(
            "deliver-exec", "002",
            "--files", "src/local.py", ".sdd/002-local-only/plan-index.md", ".sdd/002-local-only/plans/01-local.md", ".sdd/002-local-only/verify.md",
            "--commit-only", "--json",
        )
        self.assertNotEqual(r_pre.returncode, 0)
        self.assertIn("notes-unrelated.txt", json.loads(r_pre.stdout)["error"])
        subprocess.run(["git", "reset", "HEAD", "--", "notes-unrelated.txt"], cwd=repo, check=True, capture_output=True)

        # --commit-only commits locally without pushing to bare remote
        r_local = run_stage(
            "deliver-exec", "002",
            "--files", "src/local.py", ".sdd/002-local-only/plan-index.md", ".sdd/002-local-only/plans/01-local.md", ".sdd/002-local-only/verify.md",
            "--commit-only", "--summary", "local only commit", "--json",
        )
        self.assertEqual(r_local.returncode, 0, r_local.stdout + r_local.stderr)
        local_data = json.loads(r_local.stdout)
        self.assertTrue(local_data["ok"])
        self.assertTrue(local_data["committed"])
        self.assertFalse(local_data["pushed"])
        remote_heads = subprocess.check_output(["git", "--git-dir", str(bare), "branch"], text=True)
        self.assertNotIn("feat/sdd-002-local-only", remote_heads)

    def test_agy_plugin_mcp_stdio_protocol_and_visibility(self):
        _, repo, _ = self._setup_stage_repo("sdd-mcp-")
        temp_data = tempfile.TemporaryDirectory(prefix="sdd-mcp-data-")
        self.addCleanup(temp_data.cleanup)
        server_py = REPO / "plugins/gantry-sdd/server.py"
        self.assertTrue(server_py.is_file())
        self.assertFalse((REPO / ".agents/plugins/gantry-sdd/plugin.json").exists())

        env = os.environ.copy()
        env["SDD_SYNC_REPOS_PATH"] = str(Path(temp_data.name) / "repos.json")

        proc = subprocess.Popen(
            [sys.executable, str(server_py), "--data-dir", temp_data.name, "--repo", str(repo)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self.addCleanup(lambda: (proc.terminate(), proc.wait(timeout=5)) if proc.poll() is None else None)

        def rpc(msg: dict) -> dict | None:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            if "id" not in msg:
                return None
            line = proc.stdout.readline()
            if not line:
                err_out = proc.stderr.read() if proc.stderr else ""
                self.fail(f"EOF from server; stderr={err_out}")
            return json.loads(line)

        # 1. initialize + initialized notification + ping
        init_res = rpc({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}},
        })
        self.assertEqual(init_res["result"]["protocolVersion"], "2025-03-26")
        self.assertIn("tools", init_res["result"]["capabilities"])
        self.assertIn("resources", init_res["result"]["capabilities"])
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        ping_res = rpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(ping_res["result"], {})

        # 2. tools/list: exactly 1 aux_pane entrypoint + 9 visibility:["app"] tools
        tools_res = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tools = tools_res["result"]["tools"]
        by_name = {t["name"]: t for t in tools}
        self.assertIn("open_sdd_panel", by_name)
        self.assertIn("sdd_list_repos", by_name)
        entry = by_name["open_sdd_panel"]
        self.assertEqual(entry["_meta"]["ui"]["resourceUri"], "ui://gantry-sdd/panel.html")
        self.assertIn("repo", entry["inputSchema"]["properties"])
        eps = entry["_meta"]["com.google.antigravity/ui"]["entrypoints"]
        self.assertEqual(eps[0]["type"], "aux_pane")
        self.assertTrue(eps[0]["hideFloatingComposer"])

        app_only = [t for t in tools if t["name"] != "open_sdd_panel"]
        self.assertEqual(len(app_only), 9)
        for t in app_only:
            self.assertEqual(t.get("_meta", {}).get("ui", {}).get("visibility"), ["app"], f"Tool {t['name']} leaked to model")
            if t["name"] != "sdd_list_repos":
                self.assertIn("repo", t["inputSchema"]["properties"], f"Tool {t['name']} missing optional repo param")

        # 3. resources/list & resources/read MIME check
        rlist = rpc({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
        self.assertEqual(rlist["result"]["resources"][0]["uri"], "ui://gantry-sdd/panel.html")
        self.assertEqual(rlist["result"]["resources"][0]["mimeType"], "text/html;profile=mcp-app")

        rread = rpc({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": "ui://gantry-sdd/panel.html"}})
        content = rread["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/html;profile=mcp-app")
        self.assertIn("<!DOCTYPE html>", content["text"])
        self.assertFalse(content["_meta"]["ui"]["prefersBorder"])

        # 4. tools/call: open_sdd_panel ({}) & sdd_status
        open_res = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "open_sdd_panel", "arguments": {}}})
        self.assertFalse(open_res["result"]["isError"])
        self.assertEqual(open_res["result"]["structuredContent"]["view_state"], "idle")
        self.assertEqual(open_res["result"]["structuredContent"]["workspace_binding"]["source"], "cli_fallback")

        st_res = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "sdd_status", "arguments": {}}})
        self.assertFalse(st_res["result"]["isError"])
        self.assertEqual(st_res["result"]["structuredContent"]["schema_version"], 1)

        # Clean shutdown
        assert proc.stdin is not None
        proc.stdin.close()
        proc.wait(timeout=5)
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()
        self.assertEqual(proc.returncode, 0)

    def test_agy_plugin_multirepo_routing_and_onboarding(self):
        _, repo_a, _ = self._setup_stage_repo("sdd-mr-a-")
        _, repo_b, _ = self._setup_stage_repo("sdd-mr-b-")
        temp_misc = tempfile.TemporaryDirectory(prefix="sdd-mr-misc-")
        self.addCleanup(temp_misc.cleanup)
        data_dir = Path(temp_misc.name) / "plugin-data"
        data_dir.mkdir(parents=True)
        repos_file = Path(temp_misc.name) / "repos.json"

        # Non-SDD git repo
        repo_plain = Path(temp_misc.name) / "plain-app"
        self._init_repo(repo_plain)

        # Outdated SDD repo (has sdd_stage.py without `status` subcommand)
        repo_old = Path(temp_misc.name) / "legacy-sdd"
        self._init_repo(repo_old)
        (repo_old / ".agents/scripts").mkdir(parents=True)
        (repo_old / ".agents/scripts/sdd_stage.py").write_text(
            "#!/usr/bin/env python3\nimport argparse\np=argparse.ArgumentParser()\ns=p.add_subparsers()\ns.add_parser('plan-init')\n",
            encoding="utf-8",
        )

        # Seed repos.json and active-workspace.json pointing to repo_a
        repos_file.write_text(
            json.dumps({"schema_version": 1, "repos": [{"path": str(repo_a)}, {"path": str(repo_b)}, {"path": str(repo_old)}]}),
            encoding="utf-8",
        )
        (data_dir / "active-workspace.json").write_text(
            json.dumps({
                "schema_version": 1,
                "active_repo": str(repo_a),
                "updated_at": "2026-12-26T00:00:00Z",
                "recent_repos": [{"path": str(repo_a), "last_seen": "2026-12-26T00:00:00Z"}],
            }),
            encoding="utf-8",
        )

        env = os.environ.copy()
        env["SDD_SYNC_REPOS_PATH"] = str(repos_file)
        server_py = REPO / "plugins/gantry-sdd/server.py"
        proc = subprocess.Popen(
            [sys.executable, str(server_py), "--data-dir", str(data_dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        self.addCleanup(lambda: (proc.terminate(), proc.wait(timeout=5)) if proc.poll() is None else None)

        def rpc(msg: dict) -> dict:
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                err_out = proc.stderr.read() if proc.stderr else ""
                self.fail(f"EOF from server; stderr={err_out}")
            return json.loads(line)

        rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}}})

        # 1. Default status follows active-workspace.json (repo_a)
        st_a = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "sdd_status", "arguments": {}}})
        sc_a = st_a["result"]["structuredContent"]
        self.assertFalse(st_a["result"]["isError"])
        self.assertEqual(Path(sc_a["repo"]["root"]).resolve(), repo_a.resolve())
        self.assertEqual(sc_a["workspace_binding"]["source"], "active_hook")
        self.assertTrue(sc_a["workspace_binding"]["matches_active_hook"])

        # 2. Mutate repo_b via explicit `repo` arg on the SAME MCP process
        init_b = rpc({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "sdd_plan_init", "arguments": {"slug": "multi-check", "repo": str(repo_b)}},
        })
        self.assertFalse(init_b["result"]["isError"])
        self.assertEqual(init_b["result"]["structuredContent"]["iteration"], "001-multi-check")
        self.assertTrue((repo_b / ".sdd/001-multi-check").is_dir())
        self.assertFalse((repo_a / ".sdd/001-multi-check").exists())

        # 3. Query repo_b status via explicit repo -> sees 001-multi-check; matches_active_hook is False
        st_b = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "sdd_status", "arguments": {"repo": str(repo_b)}}})
        sc_b = st_b["result"]["structuredContent"]
        self.assertEqual(sc_b["active_iteration"]["id"], "001-multi-check")
        self.assertEqual(sc_b["workspace_binding"]["source"], "explicit_arg")
        self.assertFalse(sc_b["workspace_binding"]["matches_active_hook"])

        # 4. sdd_list_repos lists deduplicated catalog with readiness states
        cat = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "sdd_list_repos", "arguments": {}}})
        cat_sc = cat["result"]["structuredContent"]
        self.assertTrue(cat_sc["ok"])
        by_path = {Path(item["path"]).resolve(): item for item in cat_sc["repos"]}
        self.assertTrue(by_path[repo_a.resolve()]["sdd_ready"])
        self.assertTrue(by_path[repo_a.resolve()]["is_active_hook"])
        self.assertTrue(by_path[repo_b.resolve()]["sdd_ready"])
        self.assertFalse(by_path[repo_old.resolve()]["sdd_ready"])
        self.assertEqual(by_path[repo_old.resolve()]["sdd_status"], "outdated_sdd")

        # 5. Non-SDD and outdated-SDD repos return graceful onboarding payloads (isError=False)
        st_plain = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "sdd_status", "arguments": {"repo": str(repo_plain)}}})
        self.assertFalse(st_plain["result"]["isError"])
        self.assertEqual(st_plain["result"]["structuredContent"]["view_state"], "not_sdd")
        self.assertTrue(len(st_plain["result"]["structuredContent"]["onboarding"]["available_sdd_repos"]) >= 2)

        st_old = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "sdd_status", "arguments": {"repo": str(repo_old)}}})
        self.assertFalse(st_old["result"]["isError"])
        self.assertEqual(st_old["result"]["structuredContent"]["view_state"], "outdated_sdd")

        # Mutating tool on non-SDD repo returns explicit structured error
        bad_init = rpc({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "sdd_plan_init", "arguments": {"slug": "x", "repo": str(repo_plain)}}})
        self.assertTrue(bad_init["result"]["isError"])

        assert proc.stdin is not None
        proc.stdin.close()
        proc.wait(timeout=5)
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()

    def test_agy_plugin_workspace_hook_tracking_and_overwrite(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-hook-ws-")
        self.addCleanup(temp.cleanup)
        data_dir = Path(temp.name) / "plugin-data"
        repo_a = Path(temp.name) / "repo-a"
        repo_b = Path(temp.name) / "repo-b"
        self._init_repo(repo_a)
        self._init_repo(repo_b)
        nested_a = repo_a / "sub" / "dir"
        nested_a.mkdir(parents=True)

        hooks_cfg = json.loads((REPO / "plugins/gantry-sdd/hooks.json").read_text(encoding="utf-8"))
        self.assertIn("gantry-sdd-workspace", hooks_cfg)
        for ev in ("SessionStart", "PreInvocation", "PreToolUse"):
            self.assertIn(ev, hooks_cfg["gantry-sdd-workspace"])

        hook_py = REPO / "plugins/gantry-sdd/track_workspace.py"
        env = os.environ.copy()
        env["PLUGIN_DATA"] = str(data_dir)

        def run_hook(stdin_text: str) -> dict:
            res = subprocess.run(
                [sys.executable, str(hook_py)],
                input=stdin_text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout.strip())

        # 1. SessionStart with file:// URI to nested dir -> normalizes to Git root repo_a
        uri_a = nested_a.as_uri()
        out1 = run_hook(json.dumps({
            "hookEventName": "SessionStart",
            "conversationId": "conv-1",
            "workspacePaths": [uri_a],
        }))
        self.assertEqual(out1, {})
        state = json.loads((data_dir / "active-workspace.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(state["active_repo"]).resolve(), repo_a.resolve())

        # 2. PreInvocation with invocationNum=1 MUST be skipped (no disk rewrite)
        out2 = run_hook(json.dumps({
            "hookEventName": "PreInvocation",
            "invocationNum": 1,
            "conversationId": "conv-2",
            "workspacePaths": [str(repo_b)],
        }))
        self.assertEqual(out2, {})
        state2 = json.loads((data_dir / "active-workspace.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(state2["active_repo"]).resolve(), repo_a.resolve())

        # 3. PreInvocation with invocationNum=0 updates active_repo to repo_b and deduplicates recent_repos
        out3 = run_hook(json.dumps({
            "hookEventName": "PreInvocation",
            "invocationNum": 0,
            "conversationId": "conv-2",
            "workspacePaths": [str(repo_b)],
        }))
        self.assertEqual(out3, {})
        state3 = json.loads((data_dir / "active-workspace.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(state3["active_repo"]).resolve(), repo_b.resolve())
        self.assertEqual(len(state3["recent_repos"]), 2)

        # 4. PreToolUse for direct open_sdd_panel without repo -> strict protojson overwrite
        out4 = run_hook(json.dumps({
            "hookEventName": "PreToolUse",
            "conversationId": "conv-1",
            "workspacePaths": [str(repo_a)],
            "toolCall": {"id": "t1", "name": "mcp_gantry-sdd_sdd_open_sdd_panel", "args": {"iteration": "001"}},
        }))
        self.assertEqual(out4.get("decision"), "allow")
        self.assertEqual(Path(out4["overwrite"]["repo"]).resolve(), repo_a.resolve())

        # 5. PreToolUse for open_sdd_panel WITH explicit repo -> no overwrite
        out5 = run_hook(json.dumps({
            "hookEventName": "PreToolUse",
            "conversationId": "conv-1",
            "workspacePaths": [str(repo_a)],
            "toolCall": {"id": "t2", "name": "open_sdd_panel", "args": {"repo": str(repo_b)}},
        }))
        self.assertEqual(out5, {})

        # 6. PreToolUse for lazy call_mcp_tool targeting open_sdd_panel -> injects Arguments.repo
        out6 = run_hook(json.dumps({
            "hookEventName": "PreToolUse",
            "conversationId": "conv-2",
            "workspacePaths": [str(repo_b)],
            "toolCall": {
                "id": "t3",
                "name": "call_mcp_tool",
                "args": {"ServerName": "gantry-sdd_sdd", "ToolName": "open_sdd_panel", "Arguments": {"iteration": "002"}},
            },
        }))
        self.assertEqual(out6.get("decision"), "allow")
        self.assertEqual(out6["overwrite"]["Arguments"]["iteration"], "002")
        self.assertEqual(Path(out6["overwrite"]["Arguments"]["repo"]).resolve(), repo_b.resolve())

        # 7. Malformed stdin JSON fails open with {} and exit 0
        out7 = run_hook("{not valid json")
        self.assertEqual(out7, {})

    def test_agy_panel_html_offline_csp_invariants(self):
        plugin_dir = REPO / "plugins/gantry-sdd"
        plugin_json = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_json["name"], "gantry-sdd")

        mcp_json = json.loads((plugin_dir / "mcp_config.json").read_text(encoding="utf-8"))
        srv = mcp_json["mcpServers"]["sdd"]
        self.assertIn("${PLUGIN_ROOT}/server.py", srv["args"])
        self.assertIn("${PLUGIN_DATA}", srv["args"])
        self.assertNotIn("--repo", srv["args"])

        panel_path = plugin_dir / "ui/panel.html"
        self.assertTrue(panel_path.is_file())
        raw = panel_path.read_text(encoding="utf-8")
        self.assertLess(panel_path.stat().st_size, 2 * 1024 * 1024)
        self.assertNotRegex(raw, r'(?:src|href)\s*=\s*["\']https?://')
        self.assertNotIn("localStorage", raw)
        self.assertIn("--color-background-primary", raw)
        self.assertIn('data-theme="light"', raw)
        self.assertIn('data-theme="dark"', raw)

    def test_sync_prunes_legacy_repo_agy_plugin_and_registers_repo(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-sync-plugin-")
        self.addCleanup(temp.cleanup)
        upstream = Path(temp.name) / "upstream"
        target = Path(temp.name) / "downstream"
        repos_file = Path(temp.name) / "repos.json"
        self._init_repo(upstream)
        self._init_repo(target)

        # Build a realistic committed upstream mirror including top-level plugins/gantry-sdd/,
        # upstream-only tools/agy-sidepane/, and docs/design/
        for rel in ("AGENTS.md", ".gitignore", ".github/copilot-instructions.md"):
            src = REPO / rel
            dst = upstream / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        for sub in (".agents", ".codex", ".pi", "plugins"):
            shutil.copytree(
                REPO / sub,
                upstream / sub,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env", ".sdd-version.json"),
            )
        # Ensure upstream mirror has no legacy .agents/plugins/gantry-sdd/
        legacy_up = upstream / ".agents/plugins/gantry-sdd"
        if legacy_up.exists():
            shutil.rmtree(legacy_up)
        (upstream / "tools/agy-sidepane").mkdir(parents=True)
        (upstream / "tools/agy-sidepane/package.json").write_text('{"name":"dev-only"}\n', encoding="utf-8")
        (upstream / "docs/design").mkdir(parents=True)
        (upstream / "docs/design/sdd-agy-sidepane-v4.fig").write_bytes(b"fig-baseline")
        subprocess.run(["git", "add", "."], cwd=upstream, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "chore: upstream snapshot"], cwd=upstream, check=True, capture_output=True)

        # Pre-seed legacy workspace-scoped .agents/plugins/gantry-sdd/ (without any prior manifest)
        # plus a custom downstream plugin that MUST be preserved
        (target / ".agents/plugins/gantry-sdd/ui").mkdir(parents=True)
        (target / ".agents/plugins/gantry-sdd/plugin.json").write_text('{"name":"gantry-sdd"}\n', encoding="utf-8")
        (target / ".agents/plugins/gantry-sdd/server.py").write_text("# legacy\n", encoding="utf-8")
        (target / ".agents/plugins/gantry-sdd/ui/panel.html").write_text("<html>old</html>", encoding="utf-8")
        (target / ".agents/plugins/my-custom-plugin").mkdir(parents=True)
        (target / ".agents/plugins/my-custom-plugin/plugin.json").write_text('{"name":"my-custom-plugin"}\n', encoding="utf-8")

        res = self._run_sync(
            str(target),
            "--source",
            str(upstream),
            "--json",
            env={"SDD_SYNC_REPOS_PATH": str(repos_file)},
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["check"]["status"], "passed")
        for legacy_rel in (
            ".agents/plugins/gantry-sdd/plugin.json",
            ".agents/plugins/gantry-sdd/server.py",
            ".agents/plugins/gantry-sdd/ui/panel.html",
        ):
            self.assertIn(legacy_rel, data["pruned"])
            self.assertFalse((target / legacy_rel).exists())

        # Upstream plugins/, tools/, docs/design/ NEVER leak downstream; custom plugin preserved
        self.assertFalse((target / "plugins").exists())
        self.assertFalse((target / "tools").exists())
        self.assertFalse((target / "docs/design").exists())
        self.assertTrue((target / ".agents/plugins/my-custom-plugin/plugin.json").is_file())

        # Target repo registered in repos.json
        self.assertTrue(repos_file.is_file())
        reg = json.loads(repos_file.read_text(encoding="utf-8"))
        paths = [Path(item["path"]).resolve() for item in reg["repos"]]
        self.assertIn(target.resolve(), paths)

    def test_sync_installs_and_updates_global_agy_plugin(self):
        temp = tempfile.TemporaryDirectory(prefix="sdd-sync-global-plugin-")
        self.addCleanup(temp.cleanup)
        plugin_dir = Path(temp.name) / "agy-plugins" / "gantry-sdd"
        bin_dir = Path(temp.name) / "bin"
        repos_file = Path(temp.name) / "repos.json"
        target = Path(temp.name) / "downstream"
        self._init_repo(target)

        iso_env = {
            "GANTRY_SDD_AGY_PLUGIN_DIR": str(plugin_dir),
            "SDD_SYNC_BIN_DIR": str(bin_dir),
            "SDD_SYNC_REPOS_PATH": str(repos_file),
        }

        # 1. --self-update when plugin is NOT yet installed does NOT create the plugin dir
        r_no_plugin = self._run_sync(str(target), "--source", str(REPO), "--self-update", "--json", env=iso_env)
        self.assertEqual(r_no_plugin.returncode, 0, r_no_plugin.stderr)
        d_no_plugin = json.loads(r_no_plugin.stdout)
        self.assertTrue(d_no_plugin["self_updated"])
        self.assertIsNone(d_no_plugin["agy_plugin_updated"])
        self.assertFalse((plugin_dir / "plugin.json").exists())

        # 2. --install-agy-plugin installs all 6 runtime files cleanly and prunes stale files
        plugin_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "obsolete.txt").write_text("stale", encoding="utf-8")
        r_plug = self._run_sync("--install-agy-plugin", "--source", str(REPO), "--json", env=iso_env)
        self.assertEqual(r_plug.returncode, 0, r_plug.stderr)
        d_plug = json.loads(r_plug.stdout)
        self.assertTrue(d_plug["ok"])
        self.assertFalse(d_plug["cli_installed"])
        self.assertIn("obsolete.txt", d_plug["agy_plugin"]["pruned"])
        self.assertFalse((plugin_dir / "obsolete.txt").exists())
        for rel in (
            "plugin.json",
            "mcp_config.json",
            "hooks.json",
            "track_workspace.py",
            "server.py",
            "ui/panel.html",
        ):
            self.assertTrue((plugin_dir / rel).is_file(), f"Missing global plugin file: {rel}")

        # 3. --install-global installs BOTH CLI shims and global AGY plugin
        bin_dir2 = Path(temp.name) / "bin2"
        plugin_dir2 = Path(temp.name) / "agy-plugins2" / "gantry-sdd"
        r_glob = self._run_sync(
            "--install-global",
            "--source",
            str(REPO),
            "--json",
            env={**iso_env, "SDD_SYNC_BIN_DIR": str(bin_dir2), "GANTRY_SDD_AGY_PLUGIN_DIR": str(plugin_dir2)},
        )
        self.assertEqual(r_glob.returncode, 0, r_glob.stderr)
        d_glob = json.loads(r_glob.stdout)
        self.assertTrue(d_glob["ok"])
        self.assertTrue(d_glob["cli_installed"])
        self.assertTrue((bin_dir2 / "sdd-sync").is_file())
        self.assertTrue((plugin_dir2 / "hooks.json").is_file())

        # 4. --self-update when plugin IS already installed refreshes it automatically
        (plugin_dir / "server.py").write_text("# modified\n", encoding="utf-8")
        r_upd = self._run_sync(str(target), "--source", str(REPO), "--self-update", "--json", env=iso_env)
        self.assertEqual(r_upd.returncode, 0, r_upd.stderr)
        d_upd = json.loads(r_upd.stdout)
        self.assertIsNotNone(d_upd["agy_plugin_updated"])
        self.assertIn("server.py", d_upd["agy_plugin_updated"]["updated"])

    def test_sdd_stage_deliver_exec_restages_recompiled_ledger_and_rolls_back_on_error(self):
        _, repo, run_stage = self._setup_stage_repo("sdd-deliv-ledger-")
        self.assertEqual(run_stage("plan-init", "ledger-fix", "--json").returncode, 0)
        it_dir = repo / ".sdd/001-ledger-fix"
        (it_dir / "plan-index.md").write_text(
            "# Plan Index\n\n## 1. Metadata & Branch\n\n"
            "- Iteration: `001-ledger-fix`\n- Plan mode: Lite\n- Status: Approved\n"
            "- Branch: `feat/sdd-001-ledger-fix`\n- Base branch: `main`\n- Base commit: `0000000`\n\n"
            "## 5. Approval\n\n- Status: Approved\n",
            encoding="utf-8",
        )
        (it_dir / "plans/01-fix.md").write_text(
            "# Plan 1 — Fix\n\n## 1. Metadata\n\n- Plan ID: P01\n- Status: Approved\n\n"
            "## 5. Task\n\n- [x] T1 — Fix\n  - Expected files: `src/a.py`\n",
            encoding="utf-8",
        )
        (repo / "src").mkdir(exist_ok=True)
        (repo / "src/a.py").write_text("A = 1\n", encoding="utf-8")
        self.assertEqual(run_stage("verify-prep", "001").returncode, 0)
        self.assertEqual(run_stage("verify-finalize", "001", "--result", "Passed", "--execution", "Complete").returncode, 0)

        # Simulate a live trace shard arriving after verify-finalize so deliver-prep recompiles evidence-ledger.jsonl
        trace_dir = repo / ".sdd/.trace"
        trace_dir.mkdir(parents=True, exist_ok=True)
        (trace_dir / "session-live.jsonl").write_text(
            json.dumps({
                "ts": "2026-12-26T00:00:00Z",
                "session": "s-live",
                "harness": "agy",
                "op": "cmd",
                "cmd": "python -m unittest",
                "exit_code": 0,
                "branch": "feat/sdd-001-ledger-fix",
                "iteration": "001-ledger-fix",
            }) + "\n",
            encoding="utf-8",
        )
        # Seed an older evidence-ledger.jsonl that differs from what compile will emit
        (it_dir / "evidence-ledger.jsonl").write_text('{"op":"cmd","cmd":"stale"}\n', encoding="utf-8")

        selected = [
            "src/a.py",
            ".sdd/001-ledger-fix/plan-index.md",
            ".sdd/001-ledger-fix/plans/01-fix.md",
            ".sdd/001-ledger-fix/verify.md",
            ".sdd/001-ledger-fix/evidence-ledger.jsonl",
        ]
        r_ok = run_stage("deliver-exec", "001", "--files", *selected, "--commit-only", "--summary", "recompiled ledger", "--json")
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        data = json.loads(r_ok.stdout)
        self.assertTrue(data["ok"])
        self.assertIn(".sdd/001-ledger-fix/evidence-ledger.jsonl", data["staged_files"])
        # Working tree must have zero AM divergence on evidence-ledger.jsonl after commit
        st = subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True).strip()
        self.assertEqual(st, "")


if __name__ == "__main__":
    unittest.main()
