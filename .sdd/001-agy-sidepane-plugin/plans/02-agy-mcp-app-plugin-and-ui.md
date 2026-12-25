# Plan 2 — Repo-Scoped AGY MCP App Plugin & Style A v4 UI (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P02
- Iteration: `001-agy-sidepane-plugin`
- Wave / Target Baseline: Wave 2 (`b2`)
- Status: Approved
- Depends on: P01
- Requirement IDs: R3, R4, R5, R7

## 2. Goal & Scope

在 `.agents/plugins/gantry-sdd/` 落地仓库级 AGY MCP App 插件（纯 Python 3 stdlib Stdio 服务端 + 由 `tools/agy-sidepane/` 基于 `@modelcontextprotocol/ext-apps` 预编译的单文件离线 6 屏 UI `panel.html`），严格对齐已定稿的 Style A v4 视觉基线与「0 模型工具膨胀」原则，并在本机 AGY 实机完成插件发现与渲染验证。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R3 | `.agents/plugins/gantry-sdd/` 具备 `plugin.json`、`mcp_config.json` 与纯 Python stdlib `server.py`；仅注册 1 个 `aux_pane` 入口工具，其余操作全部 `visibility: ["app"]` | JSON-RPC Stdio 协议单测通过；`tools/list` 校验所有写/查动作对模型隐藏 |
| R4 | `tools/agy-sidepane/` 编译输出单文件离线 `.agents/plugins/gantry-sdd/ui/panel.html`，完整实现 Style A v4 六屏状态、浅/深色宿主变量映射、自动轮询同步、`New Session` / `Current Chat` 派发与外部浏览器打开 `Plan View` | 构建零报错；静态检查 0 外链 URL；本地无头浏览器对 6 屏（含暗/亮态）截图验收通过 |
| R5 | 本机 AGY `GetAllPlugins` RPC 对当前仓库路径发现仓库级 `gantry-sdd` 插件并识别其 MCP 配置 | `GetAllPlugins` 实机回显 `gantry-sdd` 且 `isGlobal=False`、`mcp=1` |
| R7 | 记录多仓库并发打开时的隔离表现（G2） | 若双窗实机存在宿主级 MCP 命名复用现象，明确记入文档边界 |

### Scope Boundary

#### In scope
- `.agents/plugins/gantry-sdd/plugin.json`、`mcp_config.json`、`server.py`
- `tools/agy-sidepane/`（`.gitignore`、`package.json`、`tsconfig.json`、`build.mjs`、`src/main.ts`、`src/views.ts`、`src/styles.css`）
- 预编译产物 `.agents/plugins/gantry-sdd/ui/panel.html`
- MCP 协议与 UI 契约自动化测试 + 本地无头浏览器 6 屏渲染自检 + AGY `GetAllPlugins` 实机冒烟

#### Out of scope
- 修改 `sdd_sync.py` 同步逻辑与仓库文档（归属 P03）
- 全局安装至 `~/.gemini/config/plugins/`
- 侧栏内嵌渲染 `plan-view.html` 或重造原生 `ask_question`

- Dependencies / configuration changes:
  - 仅上游构建目录 `tools/agy-sidepane/package.json` 新增 devDependencies：`@modelcontextprotocol/ext-apps`、`esbuild`、`typescript`（已获 CD-03 明确批准）。
  - 下游运行时 `.agents/plugins/gantry-sdd/` 零新增外部依赖（纯 Python 3 stdlib + 预编译静态单文件 HTML）。

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - AGY 内置规范 `mcp-app-development/SKILL.md`（SEP-1865 `ui://` 资源 MIME `text/html;profile=mcp-app`、`com.google.antigravity/ui` `entrypoints: [{"type": "aux_pane", "title": "Gantry SDD", "hideFloatingComposer": true}]`、`visibility: ["app"]`、`app.callServerTool`、`app.sendMessage` 含 `target: "new"`、`applyHostStyleVariables`）
  - AGY 内置规范 `agy-customizations/docs/plugins.md`（`.agents/plugins/<name>/plugin.json` + `mcp_config.json` + `${PLUGIN_ROOT}` 展开规则）
  - 视觉基线 `sdd-agy-sidepane-v4.fig`（Style A · v4 六屏：01 Idle Light / 02 Plan Review / 03 Live Run HUD / 04 Verified Deliver & Push / 05 Drift & Repair / 06 Switcher Drawer）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| NEW | `.agents/plugins/gantry-sdd/plugin.json` | AGY 仓库级插件清单 | `var name/displayName/description/version — 声明 gantry-sdd 插件元信息` |
| NEW | `.agents/plugins/gantry-sdd/mcp_config.json` | 插件 MCP 启动配置 | `var mcpServers.sdd — 以 python 启动 ${PLUGIN_ROOT}/server.py 并注入 --repo ${PLUGIN_ROOT}/../../..` |
| NEW | `.agents/plugins/gantry-sdd/server.py` | 纯 Python 3 stdlib MCP App 服务端 | `fn handle_initialize — 声明 tools 与 resources 能力`; `fn handle_tools_list — 暴露 1 个 aux_pane 入口工具 open_sdd_panel 与 8 个 visibility:["app"] 本地动作工具`; `fn handle_resources_read — 读取并返回 ui://gantry-sdd/panel.html (text/html;profile=mcp-app)`; `fn handle_tools_call — 分发 status/plan_init/plan_approve/deliver_exec/baseline_create/baseline_rollback/plan_open/open_sdd_panel 到本地 Python CLI 并返回 content + structuredContent`; `fn serve_stdio — 逐行处理 JSON-RPC 2.0 请求与 ping 心跳` |
| NEW | `.agents/plugins/gantry-sdd/ui/panel.html` | 预编译离线单文件 UI 产物 | `ui panel-root — 含内联 @modelcontextprotocol/ext-apps SDK、6 屏视图逻辑、内联 Lucide SVG 与宿主主题 CSS 变量` |
| NEW | `tools/agy-sidepane/package.json` | 上游构建清单 | `var devDependencies/scripts — 声明 @modelcontextprotocol/ext-apps、esbuild、typescript 与 build/check 脚本` |
| NEW | `tools/agy-sidepane/.gitignore` | 上游局部忽略规则 | `var ignore — 忽略 tools/agy-sidepane/node_modules/，避免污染根目录 .gitignore` |
| NEW | `tools/agy-sidepane/build.mjs` | 单文件 HTML 打包器 | `fn buildSingleFileHtml — esbuild 打包 TS 与 CSS 内联生成 .agents/plugins/gantry-sdd/ui/panel.html 并校验零外链与体积上限` |
| NEW | `tools/agy-sidepane/src/main.ts` | 前端 SDK 桥接与控制器 | `fn connectApp — 初始化 @modelcontextprotocol/ext-apps App 握手、主题监听与能力探测`; `fn refreshState — 调用 app-only sdd_status 并驱动 2.5s 获焦节流轮询`; `fn dispatchAction — 区分本地 0-Token callServerTool 与 sendMessage(当前会话/新会话)派发`; `fn openFileInPane — 可选调用 com.google.antigravity/toggle-aux-pane 预览文件` |
| NEW | `tools/agy-sidepane/src/views.ts` | Style A v4 六屏纯英文 Chrome 视图 | `fn renderTopHeader — 顶栏迭代下拉、分支守卫、Plan View 外开与刷新`; `fn renderStageRail — 真实 4 阶段进度条(Plan/Implement/Verify/Delivery)`; `fn renderIdleView — 01 空闲与新建特性分支`; `fn renderPlanReviewView — 02 波次勾选、New Session/Current Chat、Subagents 开关与 Approve & Run`; `fn renderLiveRunView — 03 实时任务进度条、聊天等待轻提示与最近命令脉搏`; `fn renderDeliverView — 04 勾选文件列表、Deliver & Push、Commit Only 与 Save Baseline`; `fn renderDriftView — 05 漂移文件、最近失败命令与 Fix & Re-verify / Rollback`; `fn renderSwitcherDrawer — 06 活跃迭代、Direct 修复与已交付历史切换` |
| NEW | `tools/agy-sidepane/src/styles.css` | 宿主主题自适应样式 | `var theme-tokens — 1:1 映射 AGY --color-background/text/border-* 并提供 Style A v4 暗/亮色精确回退` |
| MOD | `tests/test_sdd_checks.py` | MCP 服务端与产物单测 | `fn test_agy_plugin_mcp_stdio_protocol_and_visibility — 通过子进程测试 JSON-RPC 握手、app-only 工具可见性隔离、ui:// 资源 MIME 与 sdd_status 调用`; `fn test_agy_panel_html_offline_csp_invariants — 校验 panel.html 单文件无外链 CDN 且体积远低于 10 MiB` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph agy["AGY 宿主（aux_pane iframe + 对话）"]
        iframe["离线单文件侧栏界面<br/>@modelcontextprotocol/ext-apps"]
        conv["当前会话 / 新建后台会话<br/>sendMessage 接收端"]
    end
    subgraph plugin["仓库级插件（.agents/plugins/gantry-sdd/）"]
        manifest["插件清单与启动配置<br/>plugin.json + mcp_config.json"]
        server["纯标准库 MCP 服务端<br/>JSON-RPC 2.0 over stdio"]
        html["预编译单文件 UI 资源<br/>ui://gantry-sdd/panel.html"]
    end
    subgraph build["上游构建流水线（仅 Gantry-SDD 仓库）"]
        ts["TypeScript 源码 + 样式<br/>Style A v4 6 屏"]
        esb["单文件打包器<br/>esbuild 内联构建"]
    end
    subgraph py["本地确定性内核"]
        cli["sdd_stage.py / baseline.py"]
    end
    ts --> esb
    esb -->|生成预编译产物| html
    manifest -->|拉起子进程| server
    server -->|resources/read| html
    iframe <-->|postMessage JSON-RPC| server
    iframe -->|app.sendMessage| conv
    server -->|app-only 子进程调用| cli
    %% map: manifest -> .agents/plugins/gantry-sdd/plugin.json, .agents/plugins/gantry-sdd/mcp_config.json
    %% map: server -> .agents/plugins/gantry-sdd/server.py
    %% map: html -> .agents/plugins/gantry-sdd/ui/panel.html
    %% map: ts -> tools/agy-sidepane/src/main.ts, tools/agy-sidepane/src/views.ts, tools/agy-sidepane/src/styles.css
    %% map: esb -> tools/agy-sidepane/build.mjs
    %% map: cli -> .agents/scripts/sdd_stage.py
```

## 4. Decision

### 4.1 Open Decision

- None（关键决策均已确认，见 `../plan-index.md` §2.4）。

### 4.2 Confirmed Decision

- **CD-01**（2026-12-25）：仓库级插件位于 `.agents/plugins/gantry-sdd/`，通过 `${PLUGIN_ROOT}` 定位当前仓库根目录。
- **CD-03**（2026-12-25）：上游 `tools/agy-sidepane/` 用官方 `@modelcontextprotocol/ext-apps` + `esbuild` 打包单文件 `panel.html` 入库；服务端 `server.py` 纯 Python 3 stdlib 零第三方包。
- **CD-05**（2026-12-25）：严格对齐 Style A v4（纯英文 UI 外壳 × 用户语言内容、0 Emoji 全内联线性 SVG 图标、真实 4 阶段、`Plan View ↗` 默认浏览器直开）。

## 5. Task

- [x] T1 — 搭建 `.agents/plugins/gantry-sdd/` 清单与纯 Python stdlib MCP App 服务端
  - Objective: 编写 `plugin.json`、`mcp_config.json`（兼容 Windows `python` / POSIX `python3` 解析策略，优先在 `mcp_config.json` 使用 `python` 并确保跨平台文档说明）与 `server.py`，实现完整 JSON-RPC 2.0 Stdio 协议、注册 `ui://gantry-sdd/panel.html`（`text/html;profile=mcp-app`、`prefersBorder: false`）、仅 1 个 `aux_pane` 入口工具 `open_sdd_panel`（支持空参 `{}` 调用与 `hideFloatingComposer: true`）以及全部 `visibility: ["app"]` 动作工具（`sdd_status`、`sdd_plan_init`、`sdd_plan_approve`、`sdd_deliver_exec`、`sdd_baseline_create`、`sdd_baseline_rollback`、`sdd_plan_open`）。
  - Expected files: `.agents/plugins/gantry-sdd/plugin.json`, `.agents/plugins/gantry-sdd/mcp_config.json`, `.agents/plugins/gantry-sdd/server.py`
  - Deviation / Note: None

- [x] T2 — 搭建上游 `tools/agy-sidepane/` 构建工程并实现 Style A v4 六屏 UI
  - Objective: 初始化 `tools/agy-sidepane/`（`.gitignore`、`package.json`、`tsconfig.json`、`build.mjs`），用 `@modelcontextprotocol/ext-apps` 实现 `main.ts`（连接握手、AGY 浅/深色主题变量同步、获焦+节流轮询、本地动作与 `sendMessage` 含 `target: "new"` 派发、点击 `Plan View` 调 `sdd_plan_open`、点击变更文件可选调 `toggle-aux-pane`）与 `views.ts` / `styles.css`（像素级还原 Style A v4 全部 6 屏与内联 SVG 图标，纯英文 UI Chrome × 用户内容），打包输出 `.agents/plugins/gantry-sdd/ui/panel.html`。
  - Expected files: `tools/agy-sidepane/.gitignore`, `tools/agy-sidepane/package.json`, `tools/agy-sidepane/tsconfig.json`, `tools/agy-sidepane/build.mjs`, `tools/agy-sidepane/src/main.ts`, `tools/agy-sidepane/src/views.ts`, `tools/agy-sidepane/src/styles.css`, `.agents/plugins/gantry-sdd/ui/panel.html`
  - Deviation / Note: None

- [x] T3 — 编写 MCP 协议、离线 CSP 单测并完成无头浏览器 6 屏与 AGY 实机发现验收
  - Objective: 在 `tests/test_sdd_checks.py` 新增 Stdio MCP 协议握手、工具 `visibility` 隔离、`resources/read` MIME 与 `panel.html` 离线零外链校验单测；通过模拟数据在无头浏览器中渲染全部 6 屏（含 Light/Dark）截图自检排版；向本机 AGY Language Server 发起 `GetAllPlugins` RPC 验证仓库级插件被正确识别。
  - Expected files: `tests/test_sdd_checks.py`
  - Deviation / Note: None

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R3 | T1, T3 | MCP Stdio 子进程握手、`tools/list` 可见性隔离（仅 1 个入口工具对模型可见，所有动作工具为 `["app"]`）、`resources/read` 与 `tools/call` 实测通过 | G1: 协议或元数据写错会导致 AGY 静默丢弃 `aux_pane` 面板 | `unittest` 真实子进程 JSON-RPC 往返全部通过 | 失败阻断 P02 验收 |
| V2 | R4 | T2, T3 | `npm run build` 成功产出单文件 `panel.html`，静态校验 0 外链 CDN / 0 `localStorage` 强依赖，且 6 屏无头渲染截图与 Style A v4 一致 | G1: AGY CSP 会直接拦死任何外链，排版错位会直接影响可用性 | 构建退出码 0、单测通过、无头 400×720 截图无溢出错位 | 失败阻断 P02 验收 |
| V3 | R5 | T1, T3 | 本机 AGY `GetAllPlugins`（传当前仓库 `file:///<repo-root>`）实机识别 `gantry-sdd` 仓库插件 | G1: 验证仓库级 `.agents/plugins/` 在当前 AGY 版本真实可用 | RPC 返回包含 `name: gantry-sdd`、`isGlobal: false`、`mcp: 1` | 若 AGY 限制仓库插件挂载，触发计划修订与用户决策 |
| V4 | R7 | T3 | 评估/记录双仓库并发窗口行为 | G2: 单窗已满足主场景，双窗边界需如实记录 | 验证记录写入 `verify.md` 与 P03 文档 | 若遇严重跨仓串扰升级为 G1 |

### Commands

- Build UI (`V2`): `npm --prefix tools/agy-sidepane run build`
- Targeted tests (`V1`, `V2`): `python -m unittest tests.test_sdd_checks -k "agy_plugin or panel_html" -v`
- Full regression suite (`V1`–`V3`): `python -m unittest tests.test_sdd_checks -v`
- AGY live discovery probe (`V3`): PowerShell `Invoke-RestMethod` calling `GetAllPlugins` with `workspaceUris: ["file:///<repo-root>"]`

### Manual / browser checks

- `V2M` — 在无头浏览器注入 6 态 Mock JSON（含 Light/Dark），于 `400×720` 视口截图核对布局、按钮溢出、图标与中英文混排。
- `V3M` — 人工在 AGY 侧栏 `+` 菜单启用并打开 `Gantry SDD` 面板，确认实时状态、切换刷新与点击 `Plan View ↗` 打开默认浏览器正常（如因插件首次需要 UI 启用，记录清晰指引供人一键验证）。

## 7. Risks & Approval

### Local Risks

- **Windows vs POSIX Python 命令名差异 (中)**：`mcp_config.json` 若写死 `python` 在部分仅装 `python3` 的 macOS/Linux 上会找不到解释器；通过薄包装或 `docs/harnesses.md` 注明，并优先验证本机 Windows/WSL 行为。
- **`hideFloatingComposer` 或 `target: "new"` 宿主能力降级 (低)**：严格按 `mcp-app-development` 规范先检查 `app.getHostCapabilities()`，在不支持 `message` 能力的表面（如 global view）自动隐藏派发按钮并降级为复制命令提示。
- **iframe 隔离无持久化存储 (低)**：不在 `localStorage` 保存核心状态，全部通过 `sdd_status` 从磁盘实时读取，仅保留内存级轻量 UI 展开态。

### Approval

- Status: Approved
- Approved by: User
- Approval date: 2026-12-26
- Baseline commit: Pending
- Notes: Authorized for continuous `$sdd-run 001 all` (P01–P03) by User on 2026-12-26 (main agent execution). Substantive edits to Goal, Scope, Decision, Task, or Validation reset Status to Pending; lock as `Baselined (bN)` once committed into a Baseline.
