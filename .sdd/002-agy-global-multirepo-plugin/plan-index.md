# Plan Index — Human Review Brief

> Language: Keep section headings, field labels, status enums, file paths, symbol names, CLI commands, and standard technical terms in English. Fill all human-reviewed business prose, Mermaid labels, change-tree summaries, decisions, risks, and verification walkthroughs in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Target 2–5 minutes for human review and decision-making. Exact symbols, Task checklists, backfill placeholders, and full R/T/V traceability matrices belong in `plans/0N-*.md`.

## 1. Metadata & Branch

- Iteration: `002-agy-global-multirepo-plugin`
- Plan mode: Full
- Created at: 2026-12-26T01:49:24+08:00
- Status: Approved
- Owner: Main agent
- Branch: `feat/sdd-002-agy-global-multirepo-plugin`
- Base branch: `main`
- Base commit: `a47fe10`
- Active wave: Wave 1 (`P01`), Wave 2 (`P02`), Wave 3 (`P03`)

## 2. Human Review Brief

### 2.1 Problem, Requirements & Solution

- **Problem**: AGY 的 Language Server 在全应用共享同一个 MCP 进程池且插件名/Server 名全局唯一，导致 001 落地的仓库级 `.agents/plugins/gantry-sdd/` 在多项目切换时永久锁死在最先启动的仓库，不仅串台显示其他项目记录，还存在“侧栏改 A 仓、对话发 B 仓”的脑裂风险。
- **Core Requirements**:
  1. 将 AGY 侧栏插件迁出业务仓库改为全局单例（`~/.gemini/config/plugins/gantry-sdd/`），彻底消除多仓同名碰撞。
  2. 通过插件自带轻量 Hook + 无状态多仓路由 MCP 服务，自动追踪活跃会话仓库，并在侧栏提供一键切仓、未接入/旧版 SDD 引导态与跨仓发送防护。
  3. 升级 `sdd-sync` 支持全局插件安装/更新、已同步仓库清单登记与下游旧版 `.agents/plugins/gantry-sdd/` 自动清理。
- **Solution**: 顺应 AGY 平台全局 MCP 单例模型，将插件源码迁至上游 `plugins/gantry-sdd/` 并统一装入用户全局插件目录；借由全局 `hooks.json` 与 `server.py` 共享 `${PLUGIN_DATA}` 自动感知活跃工作区，叠加 `repos.json` 显式切换与跨仓指令确认护栏，做到单进程零冲突与零业务仓库插件冗余。

#### In scope
- 迁出插件源码至 `plugins/gantry-sdd/`
- 全局插件活跃仓 Hook 追踪与自动注入
- 无状态多仓路由 MCP 服务与 `sdd_list_repos`
- 侧栏仓库切换器、引导态与防脑裂护栏
- `sdd-sync` 全局插件安装与旧插件清理
- 双语文档更新、回归单测与 AGY 实机验证

#### Out of scope
- 修改下游 SDD 阶段门禁与追溯格式
- 改动 `sdd_stage.py` 既有单仓 JSON 协议
- 实现 Pi / Codex / Claude 侧栏 UI
- 自动扫描全盘非登记 Git 目录
- 自动推送或改写远程 Git 历史

### 2.2 Architecture & Roadmap

核心取舍是从“每仓库拷贝一份同名插件”转为“全机唯一全局插件 + 按需动态路由到目标仓库内核”：业务仓库只保留零依赖的 SDD 脚本与技能，全局插件通过 `${PLUGIN_DATA}` 打通 Hook 活跃工作区感知与 MCP 工具路由，再由侧栏 UI 承担切仓与防跨仓误发交互。

```mermaid
flowchart LR
    subgraph agy["AGY 全局宿主层"]
        chat["当前项目对话<br/>工作区上下文"]
        pane["全局侧栏面板<br/>aux_pane · 切仓与防脑裂"]
    end
    subgraph gplugin["全局单例插件 (~/.gemini/config/plugins/gantry-sdd)"]
        hook["活跃仓追踪 Hook<br/>SessionStart / PreInvocation / PreToolUse"]
        state[("共享状态存储<br/>PLUGIN_DATA + repos.json")]
        mcp["无状态多仓 MCP 路由<br/>动态按 repo 派发"]
    end
    subgraph repos["本地多仓库内核 (0 外部依赖)"]
        repoA["仓库 A 内核<br/>sdd_stage / baseline"]
        repoB["仓库 B 内核<br/>sdd_stage / baseline"]
    end
    chat -->|触发事件携带 workspacePaths| hook
    hook -->|写入活跃仓与自动注入 repo| state
    pane -->|app.callServerTool 携带 repo| mcp
    pane -->|确认同仓后 sendMessage| chat
    mcp -->|读取默认仓与仓库清单| state
    mcp -->|按目标路径调用子进程| repoA
    mcp -->|按目标路径调用子进程| repoB
```

#### Plan Catalog (Waves & Baselines)

| Wave / Target Baseline | Plan ID | Outcome | Depends on | Status | Spec Link |
|---|---|---|---|---|---|
| Wave 1 (`b1`) | P01 | 迁出插件至 `plugins/gantry-sdd/`，落地活跃仓追踪 Hook、无状态多仓路由 `server.py` 与 `sdd_list_repos` 及协议单测 | None | Approved | `plans/01-global-plugin-and-multirepo-mcp.md` |
| Wave 2 (`b2`) | P02 | 升级 `tools/agy-sidepane/` 构建单文件 `plugins/gantry-sdd/ui/panel.html`，补齐顶栏切仓、自动跟随、`not_sdd`/`outdated_sdd` 引导态与跨仓发送防护 | P01 | Approved | `plans/02-sidepane-repo-switcher-and-guard.md` |
| Wave 3 (`b3`) | P03 | 升级 `sdd_sync.py` 全局插件安装/升级、仓库清单登记与下游旧插件清理，更新双语文档并完成回归与 AGY 实机多仓验证 | P02 | Approved | `plans/03-sync-global-installer-and-docs.md` |

> Status lifecycle: `Planned` → `Approved` → `Baselined (bN)` (verified and committed on the feature branch; locked against re-review when appending later waves).

### 2.3 Change Tree & Blast Radius

- **Blast Radius**: Files `+7 NEW / ~11 MOD / -4 DEL` | New dependencies: `None (pure Python 3 stdlib + existing upstream esbuild/@modelcontextprotocol/ext-apps toolchain)` | Public API / migration impact: `Removes workspace-scoped .agents/plugins/gantry-sdd/ in favor of global ~/.gemini/config/plugins/gantry-sdd/; sdd-sync auto-prunes legacy downstream plugin dirs while keeping custom plugins untouched`

```text
.agents/
├── plugins/gantry-sdd/
│   ├── [DEL] plugin.json / mcp_config.json / server.py / ui/panel.html  — 移出 .agents/ 消除工作区同名冲突
└── scripts/
    └── [MOD] sdd_sync.py                                                 — 全局插件安装/升级、repos.json 登记与旧插件清理
plugins/
└── gantry-sdd/
    ├── [NEW] plugin.json                                                 — 全局单例 AGY 插件清单
    ├── [NEW] mcp_config.json                                             — 传入 --data-dir ${PLUGIN_DATA}，去除写死 --repo
    ├── [NEW] hooks.json                                                  — 注册 SessionStart / PreInvocation / PreToolUse 追踪
    ├── [NEW] track_workspace.py                                          — 纯 stdlib 活跃工作区记录与 open_sdd_panel 自动注入
    ├── [NEW] server.py                                                   — 无状态多仓路由 MCP 服务 + sdd_list_repos + 引导态
    └── ui/
        └── [NEW] panel.html                                              — 预编译离线单文件多仓侧栏 UI
tools/
└── agy-sidepane/
    ├── [MOD] build.mjs                                                   — 输出路径切换至 plugins/gantry-sdd/ui/panel.html
    └── src/
        ├── [MOD] main.ts                                                 — 多仓状态管理、自动跟随、切仓与跨仓确认逻辑
        ├── [MOD] views.ts                                                — 顶栏仓库切换器、活跃仓提示条与未接入/旧版引导卡
        └── [MOD] styles.css                                              — 仓库切换器、提示条与确认护栏样式
docs/
├── [MOD] harnesses.md                                                    — 更新为 AGY 全局单例插件与多仓绑定架构说明
├── [MOD] sync-and-upgrade.md                                             — 补充 --install-agy-plugin、repos.json 与旧插件清理
└── [MOD] workflow.md                                                     — 更新侧栏安装入口与多项目切换用法
[MOD] README.md / README.zh-CN.md                                         — 同步全局侧栏插件架构与安装命令
tests/
└── [MOD] test_sdd_checks.py                                              — 新增多仓路由、Hook 契约、UI 离线约束与全局安装回归
```

### 2.4 Decisions & Key Risks

#### Open Decisions

| Decision ID | Decision Question | Options & Main Impact | Recommendation | Blocking Approval? |
|---|---|---|---|---|
| None | 全部架构方向、空窗口绑定策略与 `sdd-sync` 安装入口均已确认 | - | - | No |

#### Confirmed Decisions

| Decision ID | Confirmed Choice | Source / Date | Reason |
|---|---|---|---|
| CD-01 | 改为全局单例 AGY 插件（源码迁至 `plugins/gantry-sdd/`，安装至 `~/.gemini/config/plugins/gantry-sdd/`）+ 无状态多仓路由 | User choice (`A`) / 2026-12-26 | 顺应 AGY 全局共享 MCP 池与唯一插件名机制，根治多项目同名覆盖与固定 `--repo` 串台 |
| CD-02 | 自动追踪最近活跃 SDD 仓 + 顶栏一键切仓 + 跨仓发指令防护（含全局轻量 `hooks.json`） | User `ask_question` / 2026-12-26 | 有对话的项目自动跟随零心智负担；空窗口手动点 `+` 可一键切仓，且对跨仓 `sendMessage` 设护栏杜绝脑裂 |
| CD-03 | `--install-global` 一并安装/更新全局 CLI 与 AGY 插件，并提供独立 `--install-agy-plugin`；`--self-update` 顺带刷新已装插件；常规 `sdd-sync` 只同步仓库骨架、登记 `repos.json` 并清理旧版 `.agents/plugins/gantry-sdd/` | User `ask_question` / 2026-12-26 | 兼顾首次一键装齐与日常单仓同步的最小影响面，不擅自改动未启用全局插件用户的全局目录 |

#### Top Risks

- **全局 Hook 性能与失败隔离风险 (中)**：`PreInvocation` 会在模型每次调用前触发；通过仅在 `invocationNum == 0` 时原子更新 JSON 且全程 fail-open（任何异常静默输出 `{}` 退出 0），确保零阻塞与毫秒级开销。
- **空会话手动点 `+` 时的跨仓脑裂风险 (高)**：全新空窗口尚未触发任何 Hook 时无法百分百确证左侧聊天所在目录；通过 `workspace_binding` 显式标记绑定来源，并在无法确证同仓或用户手动固定了其他仓时对 `sendMessage` 展示内联二次确认条，防止误发阶段指令。
- **Windows / POSIX 路径规范化与跨仓编码风险 (中)**：AGY Hook 传入的 `workspacePaths` 可能含 `file://` URI、反斜杠或大小写盘符差异；在 `track_workspace.py` 与 `server.py` 统一归一化为 canonical resolved path 并用标准大小写比较去重。
- **旧版仓库级插件残留冲突风险 (中)**：已在旧版同步过 `.agents/plugins/gantry-sdd/` 的仓库若不清理，仍会在打开时与全局插件碰撞；通过 `sdd-sync` 强制清理历史 `.agents/plugins/gantry-sdd/`（即使不在旧 manifest 中）并在文档提示刷新 AGY MCP Server。

### 2.5 How to Verify OK

- **G1 Must Pass (Delivery Gate)**:
  - `V1` (`R1`): 向 `plugins/gantry-sdd/track_workspace.py` 喂入模拟 AGY `SessionStart`、`PreInvocation`（`invocationNum=0` vs `1`）与 `PreToolUse`（`open_sdd_panel`）JSON → 精准原子更新 `${PLUGIN_DATA}/active-workspace.json`，仅在缺省 `repo` 时返回严格 protojson `overwrite`，异常输入 fail-open 返回 `{}`。
  - `V2` (`R2`): 启动 `plugins/gantry-sdd/server.py --data-dir <tmp>` 并同时挂载两个临时 SDD 仓库 + 一个非 SDD 仓库 + 一个旧版缺 `status` 的仓库 → 同一单实例 MCP 进程可按 `repo` 动态切换并准确返回各自状态、执行 `plan-init`，`sdd_list_repos` 返回去重清单，非 SDD / 旧版仓库返回结构化引导态而非崩溃，全部操作工具保持 `visibility: ["app"]`。
  - `V3` (`R3`): 运行 `tools/agy-sidepane` 构建产出 `plugins/gantry-sdd/ui/panel.html` 并做离线 CSP 断言 + 浏览器深浅色无头视觉验收 → 零外链与 `localStorage`，清晰渲染顶栏仓库切换器、活跃仓切换提示条、`not_sdd`/`outdated_sdd` 引导卡与跨仓发送确认护栏。
  - `V4` (`R4`): 运行 `sdd_sync.py --install-global`、`--install-agy-plugin`、`--self-update` 与常规同步（使用临时环境变量隔离真实用户目录）→ 精准安装 6 个运行时插件文件，常规同步登记 `repos.json`、清除遗留 `.agents/plugins/gantry-sdd/`、保留第三方自定义插件且不泄漏 `plugins/` 与 `tools/`。
  - `V5` (`R5`): 运行全量 `python -m unittest tests.test_sdd_checks`、脱敏扫描及本机 AGY 实机验证（安装至 `~/.gemini/config/plugins/gantry-sdd/`，验证 `GetAllPlugins` 仅存在单个全局 `gantry-sdd` 插件且可在 `Gantry-SDD` 与其他 SDD 仓库间无冲突切换）。
- **G2 Current Risks (Conditionally Acceptable)**:
  - `V6` (`R6`): AGY 全新空窗口点 `+` 唤起时宿主不透传工作区路径 → 接受默认展示最近活跃 SDD 仓 + 1-Click 切仓 + 发送指令前防脑裂确认；若未来 AGY 宿主支持 MCP `roots` / `hostContext.workspaceUri`，已预留协议解析位可自动升级为免切仓精准绑定。
- **G3 Future Scenarios (Deferred)**:
  - 其余宿主（Pi / Codex / Claude）的多仓聚合视图 → 维持各自仓库内轻量适配路线，待需要时另行立项。

## 3. Requirement Baseline

| Requirement ID | Requirement | Source | Verification tier | Reason for tier |
|---|---|---|---|---|
| R1 | 将 AGY 侧栏插件迁出 `.agents/plugins/` 至 `plugins/gantry-sdd/`，并通过纯 Python stdlib `hooks.json` + `track_workspace.py` 实现活跃会话工作区追踪（`SessionStart`/`PreInvocation` 写 `${PLUGIN_DATA}/active-workspace.json`，`PreToolUse` 自动为 `open_sdd_panel` 注入 `repo`） | User conversation & CD-01/CD-02 | G1 | 消除工作区级插件同名碰撞并实现活跃对话自动跟随的核心基础 |
| R2 | 重构 `plugins/gantry-sdd/server.py` 为无状态多仓路由 MCP 服务：支持全工具可选 `repo` 参数、宿主 `roots`/`_meta` 探测与优先级解析，新增 app-only `sdd_list_repos` 工具，并对未接入（`not_sdd`）或旧版（`outdated_sdd`）仓库返回结构化引导态 | User conversation & CD-01/CD-02 | G1 | 决定单进程能否安全服务多项目并避免跨仓串台或异常崩溃 |
| R3 | 升级 `tools/agy-sidepane/` 并编译离线单文件 `plugins/gantry-sdd/ui/panel.html`：提供顶栏仓库切换器、非固定态自动跟随活跃仓（固定态给出切回提示条）、未接入/旧版引导卡片，以及跨仓 `sendMessage` 确认护栏 | User conversation & CD-02 | G1 | 直接决定多仓切换体验与消除“侧栏改 A 仓、对话发 B 仓”脑裂风险 |
| R4 | 升级 `.agents/scripts/sdd_sync.py`：`--install-global` 一并安装/更新全局 CLI 与 `~/.gemini/config/plugins/gantry-sdd/`，新增独立 `--install-agy-plugin`，`--self-update` 刷新已装插件；常规同步登记 `~/.config/sdd-sync/repos.json`、自动清理遗留 `.agents/plugins/gantry-sdd/` 并保留自定义插件 | User `ask_question` & CD-03 | G1 | 保证全机唯一安装体验与老仓库平滑无损迁移 |
| R5 | 更新双语 README 与 `docs/harnesses.md`、`docs/sync-and-upgrade.md`、`docs/workflow.md`，通过公开仓库脱敏校验、全量 `tests/test_sdd_checks.py` 回归及 AGY 实机全局插件发现与多仓切换验证 | User conversation & repo contract | G1 | 确保文档、测试与真实 AGY 运行时状态完全一致 |
| R6 | 处理 AGY 全新空窗口点 `+` 打开侧栏时宿主未透传工作区 URI 的边界（预留 MCP `roots`/`_meta` 探测 + 顶栏切仓 + 防脑裂护栏） | AGY platform audit | G2 | 属于宿主平台当前未公开上下文的客观边界，已用显式切仓与防误发闭环兜底 |

## 4. Baseline Ledger

Verified Baselines committed on this Iteration's feature branch (cross-check real commits via `baseline.py list 002`).

| Baseline | Commit | Plans | Summary | Status |
|---|---|---|---|---|
| None | - | - | No Baseline created yet (recorded by `$sdd-baseline` after Wave 1 Verify passes) | - |

## 5. Approval

- Current wave: Wave 1 (`P01`), Wave 2 (`P02`), Wave 3 (`P03`)
- Status: Approved
- Approved by: User
- Approval date: 2026-12-26
- Locked baselines: None
- Notes: Substantive edits to an unlocked wave's Requirement Baseline, Scope, Decision, Task, or Validation reset Status to Pending; `Baselined (bN)` waves remain locked.
