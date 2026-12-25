# Plan 3 — Sync Integration, Sanitized Design Baseline & Docs (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P03
- Iteration: `001-agy-sidepane-plugin`
- Wave / Target Baseline: Wave 3 (`b3`)
- Status: Approved
- Depends on: P02
- Requirement IDs: R5, R6

## 2. Goal & Scope

打通 `sdd-sync` 对仓库级 AGY 插件的端到端分发与升级清理闭环（同时确保上游开发目录 `tools/` 与 `docs/design/` 绝不泄漏到下游仓库），将完全脱敏的 Style A v4 OpenPencil 设计源文件落盘至 `docs/design/sdd-agy-sidepane-v4.fig`，并同步更新双语 README 与 `docs/` 文档（含未来 Pi / Codex / Claude Code 扩展位说明）。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R5 | `sdd_sync.py` 同步 `.agents/plugins/gantry-sdd/` 并清理升级后残留陈旧文件，同时确认 `tools/agy-sidepane/`、`docs/design/` 与根 `.gitignore` 不污染下游 | `SddSyncTests` 新增单测断言下游仓库精确收到插件运行时文件且零多余目录 |
| R6 | 脱敏版 `docs/design/sdd-agy-sidepane-v4.fig` 入库；`docs/harnesses.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md` 完整记录 AGY 侧栏插件与跨宿主路线 | 脱敏静态扫描 0 私有词/本地路径命中；文档与实际脚本/文件路径 100% 一致 |

### Scope Boundary

#### In scope
- `.agents/scripts/sdd_sync.py` 增加 `.agents/plugins/gantry-sdd/` 陈旧文件清理扫描与回归单测
- 生成并提交脱敏版 `docs/design/sdd-agy-sidepane-v4.fig`（将示例文本替换为通用 `my-service` / `004-auth-flow` 等公开占位名）
- 更新 `docs/harnesses.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`
- 补齐 `tests/test_sdd_checks.py` 同步、清理与公开仓库零个人信息回归检查

#### Out of scope
- 实现 Pi / Codex / Claude Code 侧栏或状态栏代码（仅在 `docs/harnesses.md` 记录未来扩展接口与复用 `sdd_stage.py status --json` 的接入方式）
- 修改 `LICENSE` 或 GitHub Actions 发布流水线

- Dependencies / configuration changes: None

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - `.agents/scripts/sdd_sync.py`（`FRAMEWORK_PREFIXES` 已覆盖 `.agents/`；`_collect_stale_files` 当前仅针对 `.agents/skills/sdd-*` 做目录级残留扫描，需补上 `.agents/plugins/gantry-sdd/` 目录级扫描）
  - `docs/harnesses.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`（已有双语结构与清晰章节编号）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| MOD | `.agents/scripts/sdd_sync.py` | 下游框架同步与清理 CLI | `fn _collect_stale_files — 补充上游托管插件目录 .agents/plugins/gantry-sdd/ 的陈旧文件清理，防止升级残留` |
| NEW | `docs/design/sdd-agy-sidepane-v4.fig` | 公开 UI 权威设计基线 | `var Style A v4 (Sanitized) — 含 AGY · Gantry Linear Dark/Light 变量集与 6 屏脱敏示例（零个人项目名/路径）` |
| MOD | `docs/harnesses.md` | 宿主适配指南 | `var AGY Side-Pane Plugin & Roadmap — 记录仓库级插件启用步骤、app-only 安全边界、多仓说明及 Pi/Codex/Claude 未来扩展契约` |
| MOD | `docs/workflow.md` | 工作流手册 | `var Zero-Token Control Plane — 补充侧栏触发 plan-approve / deliver-exec / plan-open 与 CLI 等价命令` |
| MOD | `README.md` | 英文主页 | `var AGY Side-Pane Highlight — 增补薄插件零 Token 控制面与零依赖特性入口` |
| MOD | `README.zh-CN.md` | 中文主页 | `var AGY 侧栏插件亮点 — 与英文主页同步更新核心说明` |
| MOD | `tests/test_sdd_checks.py` | 同步与隐私回归测试 | `fn test_sync_distributes_agy_plugin_and_prunes_stale_plugin_files — 验证下游精确同步 .agents/plugins/gantry-sdd/、排除 tools/ 与 docs/design/ 并清理陈旧插件文件` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph upstream["Gantry-SDD 上游仓库"]
        runtime["插件运行时产物<br/>.agents/plugins/gantry-sdd/"]
        devonly["上游专属资产（不同步）<br/>tools/ + docs/design/"]
        sync["同步分发器<br/>sdd_sync.py"]
    end
    subgraph downstream["任意接入 SDD 的下游仓库"]
        target["零依赖运行时目录<br/>.agents/plugins/gantry-sdd/"]
        clean["保持干净的目录<br/>无 tools/、无 node_modules"]
    end
    runtime -->|框架白名单同步| sync
    devonly -.->|显式排除| sync
    sync -->|复制并清理陈旧文件| target
    sync -.->|隔离保护| clean
    %% map: runtime -> .agents/plugins/gantry-sdd/server.py, .agents/plugins/gantry-sdd/ui/panel.html
    %% map: devonly -> tools/agy-sidepane/package.json, docs/design/sdd-agy-sidepane-v4.fig
    %% map: sync -> .agents/scripts/sdd_sync.py
```

## 4. Decision

### 4.1 Open Decision

- None。

### 4.2 Confirmed Decision

- **CD-04**（2026-12-25）：将脱敏版 Style A v4 `.fig` 文件提交至 `docs/design/sdd-agy-sidepane-v4.fig`；严格清除私有项目名与本机路径以保证 Gitea 与 GitHub 均可安全推送。

## 5. Task

- [x] T1 — 扩展 `sdd_sync.py` 支持 `.agents/plugins/gantry-sdd/` 陈旧文件清理并补单测
  - Objective: 在 `_collect_stale_files` 增加对上游托管插件目录 `.agents/plugins/<plugin>/` 的残留清理逻辑（不触碰下游用户自建的其它插件）；在 `tests/test_sdd_checks.py` 校验同步到下游仓库后包含完整 `plugin.json`/`mcp_config.json`/`server.py`/`ui/panel.html` 且不包含 `tools/` 或 `docs/design/`，且再次升级可清理陈旧插件文件。
  - Expected files: `.agents/scripts/sdd_sync.py`, `tests/test_sdd_checks.py`
  - Deviation / Note: None

- [x] T2 — 生成并落盘完全脱敏的 `docs/design/sdd-agy-sidepane-v4.fig`
  - Objective: 复用已批准的 Style A v4 OpenPencil 渲染脚本，将画布内的私有项目示例文案（如具体个人仓库名、内部主机简称）全部替换为公开通用的示例（如 `my-service`、`004-ci-e2e`、通用任务文案），导出写入 `docs/design/sdd-agy-sidepane-v4.fig` 并验证可用 `openpencil info` / `openpencil export` 正常解析且不含敏感字样。
  - Expected files: `docs/design/sdd-agy-sidepane-v4.fig`
  - Deviation / Note: None

- [x] T3 — 更新 `docs/harnesses.md`、`docs/workflow.md`、`README.md` 与 `README.zh-CN.md`
  - Objective: 记录仓库级 AGY 侧栏插件的启用路径、0-Token 本地操作与 Agent 派发边界、多仓并发注意事项（若实机有边界），并在 `docs/harnesses.md` 明确留出未来 Pi / Codex / Claude Code 复用 `sdd_stage.py status --json` 的演进说明；确保所有文档无个人信息、无内网 IP。
  - Expected files: `docs/harnesses.md`, `docs/workflow.md`, `README.md`, `README.zh-CN.md`
  - Deviation / Note: None

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R5 | T1 | `sdd-sync` 分发插件、隔离 `tools/`/`docs/design/` 与清理陈旧插件文件单测通过 | G1: 保证“作为仓库能力随 SDD 分发”的完整生命周期 | `unittest` `SddSyncTests` 全部通过 | 失败阻断 P03 验收 |
| V2 | R6 | T2, T3 | `docs/design/sdd-agy-sidepane-v4.fig` 可被 OpenPencil 正常解析，且新增/改动文件脱敏扫描零命中 | G1: 确保公开 GitHub 推送零个人信息与私有词泄漏 | `openpencil info` 正常退出、`rg` 敏感词检查零结果 | 失败阻断 P03 验收 |
| V3 | R5, R6 | T1–T3 | 全量回归测试与 `check_repository.py` 全部绿灯 | G1: 迭代最终验收基线 | `python -m unittest tests.test_sdd_checks` 与 `check_repository.py` 退出码 0 | 失败阻断最终 Delivery |

### Commands

- Sync & full regression tests (`V1`, `V3`): `python -m unittest tests.test_sdd_checks -v`
- Repo hygiene check (`V3`): `python .agents/scripts/check_repository.py`
- Design baseline sanity check (`V2`): `openpencil info docs/design/sdd-agy-sidepane-v4.fig`
- Sanitization audit (`V2`): `rg -i "(192\.168\.|10\.\d+\.\d+\.|C:\\\\Users\\\\|/Users/|/home/|ghp_|sk-)" .agents/plugins/ tools/agy-sidepane/ docs/ README.md README.zh-CN.md .sdd/001-agy-sidepane-plugin/`

### Manual / browser checks

- None（设计文件解析、同步单测与脱敏检查均自动化覆盖）。

## 7. Risks & Approval

### Local Risks

- **`.fig` 二进制内残留未脱敏文本字符串 (中)**：重新基于干净脱敏脚本从空种子生成 `docs/design/sdd-agy-sidepane-v4.fig`（而非原地改旧文件），彻底杜绝历史节点残留文本。
- **下游用户自建插件被误清理 (中)**：`_collect_stale_files` 仅扫描上游同样存在的 `.agents/plugins/<name>/` 子目录，绝不删除下游独有的自定义插件目录。

### Approval

- Status: Approved
- Approved by: User
- Approval date: 2026-12-26
- Baseline commit: Pending
- Notes: Authorized for continuous `$sdd-run 001 all` (P01–P03) by User on 2026-12-26 (main agent execution). Substantive edits to Goal, Scope, Decision, Task, or Validation reset Status to Pending; lock as `Baselined (bN)` once committed into a Baseline.
