# Plan 1 — Deterministic Stage JSON & Mechanical Actions CLI (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P01
- Iteration: `001-agy-sidepane-plugin`
- Wave / Target Baseline: Wave 1 (`b1`)
- Status: Approved
- Depends on: None
- Requirement IDs: R1, R2

## 2. Goal & Scope

为 `.agents/scripts/sdd_stage.py` 补齐 0-Token 状态机查询与机械动作执行内核（`status --json`、`plan-approve`、`deliver-exec`、`plan-open`），使侧栏插件与任何外部 CLI/Hook 均可通过单一 Python stdlib 契约驱动 SDD 流转，彻底消除 UI 层重复造业务逻辑。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R1 | `sdd_stage.py status [--iteration <NNN>] --json` 完整吐出仓库态势、5 态判断、Wave/Task 实时进度、阻塞决策、快照新鲜度、文件分类、Baseline、Trace 摘要与历史记录 | 临时 Git 仓库单测覆盖 5 种核心状态与边界情况，JSON Schema 字段完整稳定 |
| R2 | `sdd_stage.py` 新增 `plan-approve`、`deliver-exec`（含显式勾选文件暂存、门禁复验、提交与可选推送）与 `plan-open`（默认浏览器直开 `plan-view.html`） | 单测验证阻塞审批拒绝、审批写回与 HTML 重渲、排他暂存提交、本地 bare remote 推送及浏览器打开参数 |

### Scope Boundary

#### In scope
- `sdd_stage.py status [--iteration] --json` 全量状态解析与 5 态推导
- `sdd_stage.py plan-approve <NNN> [--waves | --all] [--json]` 确定性审批
- `sdd_stage.py deliver-exec <NNN>` 显式文件暂存、门禁复验、提交、更新 `.memory/context.md` 与可选推送
- `sdd_stage.py plan-open <NNN>` 渲染并调用系统默认浏览器打开 `plan-view.html`
- `plan-init` 增加 `--json` 输出支持，方便插件零正则消费
- `tests/test_sdd_checks.py` 全覆盖单测

#### Out of scope
- AGY MCP App 服务端与前端 HTML（归属 P02）
- `sdd_sync.py` 插件分发与文档更新（归属 P03）
- 修改既有 `verify-prep` / `verify-finalize` / `deliver-prep` 原有 CLI 兼容性

- Dependencies / configuration changes: None（纯 Python 3 标准库）

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - `.agents/scripts/sdd_stage.py`（已实现 `plan-init`、`plan-render`、`verify-prep`、`verify-finalize`、`deliver-prep` 与 `_collect_git_changed_files`、`_load_ledger_facts`）
  - `.agents/skills/sdd-baseline/scripts/baseline.py`（已实现 `current_branch`、`is_protected_branch`、`parse_index_branch_meta`、`check_branch_guard`、`check_verify_passed`、`parse_git_baselines`）
  - `.agents/skills/sdd-verify/scripts/code_snapshot.py`（已实现 `iteration_path`、`snapshot`、`check_snapshot`、`check_staged`）
  - `.codex/hooks/check_iteration_delivery.py`（已实现显式 Delivery 门禁检查）
  - `.agents/scripts/sdd_trace.py`（已实现 `.sdd/.trace/` 轻量状态统计与编译）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| MOD | `.agents/scripts/sdd_stage.py` | 确定性阶段状态机与执行内核 | `fn _detect_active_iteration — 按当前特性分支或未交付状态确定活跃迭代`; `fn _parse_plan_waves_and_tasks — 解析 plan-index 与 plans/0N-*.md 的波次状态、Task 勾选与阻塞 Open Decision`; `fn _classify_working_tree_files — 枚举 Git 变更文件并区分 SDD/范围内源码与无关未跟踪草稿`; `fn _derive_view_state — 推导 5 态(idle/plan_review/running/verified/drift_or_failed)与 4 阶段进度及合法动作`; `fn cmd_status — 输出结构化 JSON 或紧凑文本状态快照`; `fn cmd_plan_approve — 校验 0 阻塞决策并确定性翻改 plan-index 与选定波次为 Approved 并重渲 HTML`; `fn cmd_deliver_exec — 仅暂存指定文件、执行 deliver-prep 与交付门禁、提交并更新 .memory/context.md 及可选推送`; `fn cmd_plan_open — 补渲并用系统默认浏览器打开 plan-view.html`; `fn _update_memory_context_entry — 按 sdd-memory 契约向 .memory/context.md 追加一条交付活动并裁剪至 8 条内` |
| MOD | `tests/test_sdd_checks.py` | 回归测试套件 | `fn test_sdd_stage_status_json_five_states — 覆盖 idle/plan_review/running/verified/drift_or_failed 完整状态机与 Wave/Task/Direct 解析`; `fn test_sdd_stage_plan_approve_blocks_open_decision_and_approves_waves — 验证阻塞决策拦截与多波次选择性审批`; `fn test_sdd_stage_deliver_exec_selective_staging_commit_and_push — 验证排他文件暂存、保留无关脏文件、本地提交与 bare remote 推送` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph caller["调用方（MCP 插件 / 终端 CLI）"]
        cli["命令行入口<br/>JSON / 文本参数"]
    end
    subgraph kernel["阶段内核（sdd_stage.py）"]
        state["只读态势聚合器<br/>5 态推导 + Wave/Task 解析"]
        approve["确定性审批执行器<br/>阻塞校验 + 状态回写"]
        deliver["安全交付执行器<br/>排他暂存 + 门禁 + 提交推送"]
        opener["外部视图唤起器<br/>补渲 + 默认浏览器打开"]
    end
    subgraph guards["既有确定性守卫与真相源"]
        snap["快照与分支守卫<br/>code_snapshot / baseline"]
        git[("Git 与仓库文件<br/>.sdd/ + .memory/")]
    end
    cli -->|status / plan-approve / deliver-exec / plan-open| state
    cli --> approve
    cli --> deliver
    cli --> opener
    state --> snap
    approve --> git
    deliver --> snap
    deliver --> git
    opener --> git
    %% map: state -> .agents/scripts/sdd_stage.py
    %% map: approve -> .agents/scripts/sdd_stage.py
    %% map: deliver -> .agents/scripts/sdd_stage.py
    %% map: opener -> .agents/scripts/sdd_stage.py
    %% map: snap -> .agents/skills/sdd-verify/scripts/code_snapshot.py, .agents/skills/sdd-baseline/scripts/baseline.py
```

## 4. Decision

### 4.1 Open Decision

- None（本 Wave 所有契约均已明确并对齐 `../plan-index.md` §2.4）。

### 4.2 Confirmed Decision

- **CD-02**（User `ask_question`, 2026-12-25）：`deliver-exec` 默认支持一键完成 `deliver-prep` → 按勾选暂存 → `git commit` → `git push`，并支持 `--commit-only` 退路；严禁 `git add -A` 与 `--force`。

## 5. Task

- [x] T1 — 在 `sdd_stage.py` 实现只读状态机聚合与 `status --json`
  - Objective: 解析活跃迭代（优先匹配当前特性分支，其次最新未交付迭代）、保护分支态、Wave 列表与 `plans/0N-*.md` 的 `[x]/[ ]` Task 清单、阻塞 Open Decisions、Verify 快照新鲜度（含相对上次验收的漂移文件与最近失败命令）、工作区文件自动分类（默认勾选已跟踪改动与目标 `.sdd/<NNN>/` / `.memory/`，默认排除未知临时扩展名或非关联未跟踪文件）、已有 Baselines、以及历史迭代与 `.sdd/direct/` 列表，稳定输出 5 态与 4 阶段 JSON。
  - Expected files: `.agents/scripts/sdd_stage.py`
  - Deviation / Note: None

- [x] T2 — 在 `sdd_stage.py` 实现 `plan-approve`、`plan-open` 与 `plan-init --json`
  - Objective: `plan-approve <NNN> [--waves P01,P02 | --all] [--json]` 严格解析 `plan-index.md` Open Decisions 表，凡存在 `Blocking Approval? = Yes` 项即拒绝并给出结构化原因；通过后将 `plan-index.md` 与所选未锁定 `plans/0N-*.md` 状态更新为 `Approved`（锁定 `Baselined (bN)` 波次不动）并重渲 `plan-view.html`；`plan-open <NNN>` 缺 HTML 时自动补渲并调用默认浏览器打开；`plan-init` 支持 `--json` 输出。
  - Expected files: `.agents/scripts/sdd_stage.py`
  - Deviation / Note: None

- [x] T3 — 在 `sdd_stage.py` 实现 0-Token 安全交付 `deliver-exec`
  - Objective: `deliver-exec <NNN> --files <f1> [f2 ...] [--commit-only | --push] [--type feat|fix|docs] [--summary ...] [--json]` 校验非受保护分支与新鲜 `Passed` 快照，拒绝空文件列表，先重置暂存区或精确 `git add --` 指定文件，自动生成并暂存 `delivery.md` 与更新后的 `.memory/context.md`（若用户未显式排除），执行 `check_iteration_delivery.py <NNN> --check-staged`，通过后创建规范 `sdd(<NNN>):` 提交；若传 `--push` 则执行普通 `git push -u origin <branch>` 并返回远端结果（推送失败不回滚提交，如实返回错误）。
  - Expected files: `.agents/scripts/sdd_stage.py`
  - Deviation / Note: None

- [x] T4 — 在 `tests/test_sdd_checks.py` 补齐 P01 全量回归单测
  - Objective: 使用一次性临时 Git 仓库覆盖 5 态 `status --json`、阻塞决策拦截与选择性波次 `plan-approve`、含无关脏文件的排他暂存 `deliver-exec`（`--commit-only` 与本地 bare remote `--push`）及 `plan-open --no-browser`（或 mock opener）校验。
  - Expected files: `tests/test_sdd_checks.py`
  - Deviation / Note: None

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R1 | T1, T4 | `status --json` 5 态、Wave/Task 进度、快照新鲜度与历史/Direct 解析单测通过 | G1: 侧栏状态唯一数据源，错误会导致误导操作 | `unittest` 新增用例全部 OK 且返回严格 JSON | 失败阻断 P01 验收 |
| V2 | R2 | T2, T3, T4 | `plan-approve` 阻塞拦截与多波次写回、`deliver-exec` 排他暂存提交推送、`plan-open` 行为单测通过 | G1: 涉及真实 Markdown 写回与 Git 提交推送，必须零误提 | `unittest` 验证未勾选脏文件仍保留在工作区、bare remote 收到规范 commit | 失败阻断 P01 验收 |
| V3 | R1, R2 | T1–T4 | 既有 38 项仓储检查与 `check_repository.py` 零回归 | G1: 保护现有 SDD 流程不被破坏 | `python -m unittest tests.test_sdd_checks` 与 `check_repository.py` 退出码 0 | 失败阻断 P01 验收 |

### Commands

- Targeted test (`V1`, `V2`): `python -m unittest tests.test_sdd_checks.SddSyncTests -v`
- Full regression suite (`V3`): `python -m unittest tests.test_sdd_checks -v`
- Static / repo check (`V3`): `python .agents/scripts/check_repository.py`

### Manual / browser checks

- None（P01 为纯 Python 命令行内核，全自动化验证覆盖）。

## 7. Risks & Approval

### Local Risks

- **Open Decision 表格格式变体解析漏判 (中)**：不同项目可能微调 `Yes`/`是`/`Blocking` 写法；解析器对 `Blocking Approval?` 列兼容大小写与中英文肯定词，并对非空 Open Decision 表格采取保守拦截策略。
- **`deliver-exec` 暂存区已有用户手动暂存文件时的干扰 (中)**：执行显式文件暂存前检测已有 staged 差异，仅操作显式传入路径并在调用 `check_iteration_delivery.py --check-staged` 前确保无半暂存漂移，出错时明确报错不强行提交。

### Approval

- Status: Approved
- Approved by: User
- Approval date: 2026-12-26
- Baseline commit: Pending
- Notes: Authorized for continuous `$sdd-run 001 all` (P01–P03) by User on 2026-12-26 (main agent execution; pre-existing dirty file `.memory/context.md` preserved). Substantive edits to Goal, Scope, Decision, Task, or Validation reset Status to Pending; lock as `Baselined (bN)` once committed into a Baseline.
