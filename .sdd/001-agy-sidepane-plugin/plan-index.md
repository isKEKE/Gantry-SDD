# Plan Index — Human Review Brief

> Language: Keep section headings, field labels, status enums, file paths, symbol names, CLI commands, and standard technical terms in English. Fill all human-reviewed business prose, Mermaid labels, change-tree summaries, decisions, risks, and verification walkthroughs in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Target 2–5 minutes for human review and decision-making. Exact symbols, Task checklists, backfill placeholders, and full R/T/V traceability matrices belong in `plans/0N-*.md`.

## 1. Metadata & Branch

- Iteration: `001-agy-sidepane-plugin`
- Plan mode: Full
- Created at: 2026-12-25T23:56:13+08:00
- Status: Approved
- Owner: Main agent
- Branch: `feat/sdd-001-agy-sidepane-plugin`
- Base branch: `main`
- Base commit: `9f97b8e`
- Active wave: Wave 1 (`P01`), Wave 2 (`P02`), Wave 3 (`P03`)

## 2. Human Review Brief

### 2.1 Problem, Requirements & Solution

- **Problem**: Gantry-SDD 已把校验、快照与交付单抽成 0-Token Python 脚本，但状态感知与机械动作触发仍需唤醒大模型跑一轮对话，且交付阶段的 Git 暂存与推送频繁出现模型重试；同时长 `$sdd-run` 运行时缺乏常驻进度视图。
- **Core Requirements**:
  1. 在当前仓库内提供 0-Token 确定性状态机 JSON 与机械动作 CLI（审批、勾选文件交付推送、外部浏览器打开 `plan-view.html`）。
  2. 以仓库级 AGY 插件（`.agents/plugins/gantry-sdd/`）提供常驻 `aux_pane` 侧栏面板，覆盖 5 个核心流转态与历史切换抽屉，做到零模型工具膨胀与零下游运行依赖。
  3. 通过 `sdd-sync` 自动仅分发到接入 Gantry-SDD 的仓库，沉淀脱敏设计基线并补齐跨宿主扩展文档。
- **Solution**: 采用「仓库 Python 内核 + 极薄纯标准库 MCP App 桥接 + 预编译离线单文件 UI」三层解耦；上游用官方 `@modelcontextprotocol/ext-apps` 打包出单文件 `panel.html` 入库，下游仓库纯 Python 3 stdlib 零依赖即装即用。

#### In scope
- 确定性 `status --json` 状态机内核
- 零 Token `plan-approve` / `deliver-exec`
- 外部浏览器 `plan-open` 快捷入口
- 仓库级 AGY MCP App 侧栏插件
- Style A v4 六屏离线单文件 UI
- `sdd-sync` 插件同步与清理支持
- 脱敏 `.fig` 基线与跨宿主文档

#### Out of scope
- 全局跨仓库安装器与路由守护进程
- 在侧栏内嵌 `plan-view.html` 网页
- 重造 AGY 原生 `ask_question` 弹窗
- 本迭代实现 Pi / Codex / Claude 面板
- 改动现有 SDD 阶段门禁与追溯格式

### 2.2 Architecture & Roadmap

核心坚持「薄插件哑壳」原则：全部状态判断、快照新鲜度校验、文件暂存范围与分支保护逻辑统一收口在仓库本地 Python 内核，AGY 侧栏插件只通过 `visibility: ["app"]` 工具做零模型污染的本地转发，并通过 `sendMessage` 在需要语义工作时把标准命令发给当前或全新对话。

```mermaid
flowchart LR
    subgraph host["AGY 宿主交互面"]
        pane["侧栏薄面板<br/>aux_pane · 6 屏 UI"]
        chat["对话执行面<br/>LLM Agent 会话"]
    end
    subgraph plugin["仓库级 MCP App 桥接（纯 Python stdlib）"]
        mcp["本地 Stdio MCP 服务<br/>app-only 工具 + ui:// 资源"]
    end
    subgraph kernel["仓库确定性工程内核（0 LLM Token）"]
        stage["阶段状态机与执行器<br/>status / approve / deliver"]
        guards["分支守卫与快照追溯<br/>baseline / snapshot / trace"]
        repo[("仓库真相源<br/>Git + .sdd/ + .memory/")]
    end
    subgraph browser["系统默认浏览器"]
        planhtml["离线方案工作台<br/>plan-view.html"]
    end
    pane -->|app.callServerTool| mcp
    pane -->|app.sendMessage 派发阶段| chat
    mcp -->|JSON 子进程调用| stage
    stage --> guards
    guards -->|读写与指纹校验| repo
    stage -->|唤醒外部打开| planhtml
    chat -->|代码变更与勾选| repo
```

#### Plan Catalog (Waves & Baselines)

| Wave / Target Baseline | Plan ID | Outcome | Depends on | Status | Spec Link |
|---|---|---|---|---|---|
| Wave 1 (`b1`) | P01 | 补齐 `sdd_stage.py` 确定性 `status --json`、`plan-approve`、`deliver-exec` 与 `plan-open` 内核及单测 | None | Approved | `plans/01-stage-json-and-mechanical-cli.md` |
| Wave 2 (`b2`) | P02 | 落地仓库级 AGY MCP App 插件（纯 Python stdlib 服务端 + `@modelcontextprotocol/ext-apps` 构建的 Style A v4 离线单文件 6 屏 UI）及 AGY 实机发现验证 | P01 | Approved | `plans/02-agy-mcp-app-plugin-and-ui.md` |
| Wave 3 (`b3`) | P03 | 升级 `sdd_sync.py` 插件同步/清理规则、落盘脱敏 `docs/design/sdd-agy-sidepane-v4.fig` 基线并更新双语文档与跨宿主预留说明 | P02 | Approved | `plans/03-sync-design-baseline-and-docs.md` |

> Status lifecycle: `Planned` → `Approved` → `Baselined (bN)` (verified and committed on the feature branch; locked against re-review when appending later waves).

### 2.3 Change Tree & Blast Radius

- **Blast Radius**: Files `+10 NEW / ~7 MOD / -0 DEL` | New dependencies: `Upstream authoring-only devDependencies (@modelcontextprotocol/ext-apps, esbuild, typescript) under tools/agy-sidepane/; downstream runtime remains 0 external dependencies (Python 3 stdlib only)` | Public API / migration impact: `Additive CLI subcommands on sdd_stage.py; existing commands and hooks remain 100% backward compatible`

```text
.agents/
├── scripts/
│   ├── [MOD] sdd_stage.py                       — 新增 status --json / plan-approve / deliver-exec / plan-open
│   └── [MOD] sdd_sync.py                        — 支持 .agents/plugins/gantry-sdd/ 升级时陈旧文件清理与隔离校验
└── plugins/
    └── gantry-sdd/
        ├── [NEW] plugin.json                    — AGY 仓库级插件清单
        ├── [NEW] mcp_config.json                — 指向 ${PLUGIN_ROOT}/server.py 的 Stdio MCP 配置
        ├── [NEW] server.py                      — 纯 Python 3 stdlib MCP App 服务端（app-only 工具 + ui:// 资源）
        └── ui/
            └── [NEW] panel.html                 — 预编译离线单文件 Style A v4 六屏侧栏页面
tools/
└── agy-sidepane/                                — 仅上游开发构建源码（不同步到下游仓库）
    ├── [NEW] .gitignore                         — 隔离 node_modules/，避免污染根 .gitignore
    ├── [NEW] package.json                       — 声明 @modelcontextprotocol/ext-apps 与 esbuild 构建脚本
    ├── [NEW] build.mjs                          — 打包生成单文件 .agents/plugins/gantry-sdd/ui/panel.html
    └── src/
        ├── [NEW] main.ts                        — MCP App SDK 握手、轮询刷新与 6 屏交互状态机
        ├── [NEW] views.ts                       — Style A v4 纯英文 Chrome × 用户内容视图渲染
        └── [NEW] styles.css                     — 1:1 映射 AGY 宿主浅/深色变量的极简样式表
docs/
├── design/
│   └── [NEW] sdd-agy-sidepane-v4.fig            — 脱敏版 Style A v4 OpenPencil 权威设计源文件
├── [MOD] harnesses.md                           — 补充 AGY 仓库级侧栏插件说明及 Pi/Codex/Claude 扩展位
└── [MOD] workflow.md                            — 补充 0-Token 侧栏触发与一键 Deliver & Push 流程
[MOD] README.md / README.zh-CN.md                — 补充 AGY 侧栏插件能力入口与零依赖说明
tests/
└── [MOD] test_sdd_checks.py                     — 覆盖内核 JSON/审批/交付推送、MCP 协议与 sdd-sync 回归测试
```

### 2.4 Decisions & Key Risks

#### Open Decisions

| Decision ID | Decision Question | Options & Main Impact | Recommendation | Blocking Approval? |
|---|---|---|---|---|
| None | 全部关键设计、依赖与交付边界均已确认，无阻塞审批的未决项 | - | - | No |

#### Confirmed Decisions

| Decision ID | Confirmed Choice | Source / Date | Reason |
|---|---|---|---|
| CD-01 | 仓库级 AGY 插件（`.agents/plugins/gantry-sdd/`），非全局安装 | User conversation / 2026-12-25 | SDD 属于仓库能力，未接入 SDD 的仓库不应出现多余面板；天然绑定 `${PLUGIN_ROOT}` 消除多仓路由复杂度 |
| CD-02 | `Deliver & Push Branch` 主按钮一键本地完成（`deliver-prep` → 暂存勾选文件 → `commit` → `push`），保留 `Commit Only` 与 `Save Baseline` 次入口 | User `ask_question` / 2026-12-25 | 根治交付阶段 LLM 反复重试 staging 与漏推分支的高频痛点，同时保留不推远端或存检查点的安全退路 |
| CD-03 | 上游 `tools/agy-sidepane/` 引入 `@modelcontextprotocol/ext-apps` + `esbuild` 构建单文件 `panel.html` 入库，下游零 Node/npm 且纯 Python stdlib | User `ask_question` / 2026-12-25 | 遵循 AGY MCP Apps 官方 SDK 规范避免手写脆弱桥接，同时守住下游仓库零外部依赖的工程底线 |
| CD-04 | 将脱敏后的 Style A v4 OpenPencil 设计稿提交到 `docs/design/sdd-agy-sidepane-v4.fig` | User `ask_question` / 2026-12-25 | 作为公开仓库的长期 UI 对齐基线；提交前彻底清除个人项目名与本地路径确保 GitHub 脱敏合规 |
| CD-05 | Style A v4 六屏基线：纯英文 UI Chrome × 用户自定义语言内容、真实 4 阶段进度条、`Plan View ↗` 默认浏览器直开 | User conversation / 2026-12-25 | 贴合真实高频工作流（Wave 选择 + `New Session` 一键 `Approve & Run` + Live Run HUD + Deliver & Push），大幅降低认知噪音 |

#### Top Risks

- **AGY 仓库级插件发现与多窗口并发隔离风险 (中)**：AGY 实机是否默认启用 `.agents/plugins/gantry-sdd/` 及同时打开两个 SDD 仓库窗口时 MCP 名称是否隔离，需在 P02 通过 `GetAllPlugins` 与实机侧栏冒烟验证；若发现多窗共享约束则在 `docs/harnesses.md` 明确说明并支持 `repoPath` 兜底。
- **单文件离线 UI 与 CSP 违规风险 (中)**：AGY MCP App 默认 CSP 为 `default-src 'none'`，任何外链脚本/字体都会导致白屏；通过 `esbuild` 内联打包全部 JS/CSS/SVG 图标、零外链请求并在无头校验中强制断言零外部 URL。
- **交付推送误提无关文件或强推风险 (高)**：`deliver-exec` 严禁 `git add -A` 或 `--force`，必须校验受保护分支守卫、仅 `git add -- <explicit files>`、执行 `check_iteration_delivery.py --check-staged` 并只允许普通 `git push`。
- **公开仓库脱敏泄漏风险 (中)**：设计稿 `.fig`、测试样例与文档不得包含私有仓库名、内网地址或个人路径；P03 增加关键词静态脱敏检查确保 `origin` 与 `github` 均可安全推送。

### 2.5 How to Verify OK

- **G1 Must Pass (Delivery Gate)**:
  - `V1` (`R1`): 在临时 Git 仓库执行 `sdd_stage.py status --json` → 精准返回 5 种真实状态（`idle` / `plan_review` / `running` / `verified` / `drift_or_failed`）、Wave 列表与任务勾选、快照新鲜度、范围内外文件分离与历史 Direct 记录。
  - `V2` (`R2`): 运行 `plan-approve`、`deliver-exec`（含 `--commit-only` 与本地 bare remote `--push`）及 `plan-open` → 阻塞决策存在时拒绝审批、无阻塞时同步更新状态与 HTML；`deliver-exec` 严格只提交勾选文件、保留未勾选脏文件、通过 `check_iteration_delivery.py --check-staged` 并成功推送。
  - `V3` (`R3`): 通过 Python 子进程向 `.agents/plugins/gantry-sdd/server.py` 发送标准 MCP JSON-RPC（`initialize` / `tools/list` / `resources/read` / `tools/call`）→ 正确声明 `aux_pane` 入口与 `visibility: ["app"]` 隔离，返回 `text/html;profile=mcp-app` 且零外部依赖启动。
  - `V4` (`R4`): 运行 `tools/agy-sidepane` 构建并校验生成的 `.agents/plugins/gantry-sdd/ui/panel.html` → 单文件零外部 CDN、包含完整 6 屏状态视图与 AGY 浅/深色宿主变量映射，经本地浏览器无头渲染截图目检通过。
  - `V5` (`R5`): 运行 `sdd_sync.py` 同步到临时下游仓库 + 在本仓库调用 AGY `GetAllPlugins` RPC → 下游精准获得 `.agents/plugins/gantry-sdd/` 且不含 `tools/` 与 `docs/design/`，AGY 成功发现仓库级 `gantry-sdd` 插件，全量 `python -m unittest tests.test_sdd_checks` 通过。
  - `V6` (`R6`): 检查 `docs/design/sdd-agy-sidepane-v4.fig`、`docs/harnesses.md`、`docs/workflow.md` 与双语 README → 文件存在、脱敏扫描 0 敏感词命中、文档准确覆盖 AGY 启用步骤与未来多宿主扩展位。
- **G2 Current Risks (Conditionally Acceptable)**:
  - `V7` (`R7`): 同时在两个独立 AGY 窗口打开不同 SDD 仓库时的并发侧栏隔离 → 若单窗实机冒烟通过、双窗存在宿主级 MCP 命名复用限制，先记录于 `docs/harnesses.md` 已知边界；若高频影响多仓并行开发则升级为 G1 补充工作区路由参数。
- **G3 Future Scenarios (Deferred)**:
  - Pi TUI 底栏与 `/sdd` 扩展、Codex `/statusline` 与 Claude Code CLI 适配 → 本迭代仅在内核 `--json` 契约与 `docs/harnesses.md` 预留接入位，待 AGY 实机打磨稳定后按需单开迭代实现。

## 3. Requirement Baseline

| Requirement ID | Requirement | Source | Verification tier | Reason for tier |
|---|---|---|---|---|
| R1 | `sdd_stage.py status [--iteration <NNN>] --json` 确定性输出当前分支守卫、4 阶段进度、Wave 与 Task 勾选、阻塞决策、快照新鲜度、文件范围分类、Baseline、Trace 摘要及历史迭代/Direct 列表 | User conversation & 62-session empirical scan | G1 | 侧栏面板及未来跨宿主适配器的唯一事实源，直接决定状态准确性 |
| R2 | `sdd_stage.py` 新增 `plan-approve`、`deliver-exec`（支持 `--commit-only`/`--push` 与显式文件列表）与 `plan-open`（默认浏览器打开 `plan-view.html`），全程 0 LLM Token 且遵守既有安全门禁 | User conversation & CD-02 | G1 | 直接替代高频机械动作并根治交付阶段 staging 反复失败痛点 |
| R3 | 在 `.agents/plugins/gantry-sdd/` 实现仓库级 AGY MCP App 插件（纯 Python 3 stdlib `server.py`），操作工具全设 `visibility: ["app"]` 避免污染模型上下文，并注册 `aux_pane` 入口 | User conversation & CD-01/CD-03 | G1 | 核心交付物；保证仓库级按需加载与下游零依赖运行 |
| R4 | 通过上游 `tools/agy-sidepane/`（`@modelcontextprotocol/ext-apps` + `esbuild`）构建离线单文件 `.agents/plugins/gantry-sdd/ui/panel.html`，严格对齐 Style A v4 六屏设计（纯英文 UI 外壳 × 用户语言内容、AGY 浅/深色变量） | User UI sign-off & CD-03/CD-05 | G1 | 决定侧栏可读性、引导感、实时同步体验与宿主视觉融合度 |
| R5 | `sdd_sync.py` 自动分发并清理 `.agents/plugins/gantry-sdd/`、隔离上游 `tools/` 与 `docs/design/` 与根 `.gitignore`；AGY `GetAllPlugins` 实机可发现该仓库插件且全量单测绿灯 | User conversation & CD-01 | G1 | 验证“作为仓库能力随 SDD 分发”与 AGY 真实可运行性 |
| R6 | 提交脱敏后的 `docs/design/sdd-agy-sidepane-v4.fig` 基线并更新 `docs/harnesses.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`（零个人信息，Gitea/GitHub 均可安全推送） | User conversation & CD-04 | G1 | 固化公开仓库长期设计资产与文档指引，防止个人数据外泄 |
| R7 | 验证或记录同时打开多个 SDD 仓库窗口时 AGY 仓库级 MCP 插件的隔离边界 | Architectural risk audit | G2 | 单仓主流程已满足日常使用，双窗并发可先验证记录、遇阻再升级 |

## 4. Baseline Ledger

Verified Baselines committed on this Iteration's feature branch (cross-check real commits via `baseline.py list 001`).

| Baseline | Commit | Plans | Summary | Status |
|---|---|---|---|---|
| None | - | - | No Baseline created yet | - |

## 5. Approval

- Current wave: Wave 1 (`P01`), Wave 2 (`P02`), Wave 3 (`P03`)
- Status: Approved
- Approved by: User
- Approval date: 2026-12-26
- Locked baselines: None
- Notes: Substantive edits to an unlocked wave's Requirement Baseline, Scope, Decision, Task, or Validation reset Status to Pending; `Baselined (bN)` waves remain locked.
