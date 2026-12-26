# Plan 1 — Global Plugin Relocation, Workspace Hook & Stateless Multi-Repo MCP Server (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P01
- Iteration: `002-agy-global-multirepo-plugin`
- Wave / Target Baseline: Wave 1 (`b1`)
- Status: Approved
- Depends on: None
- Requirement IDs: R1, R2

## 2. Goal & Scope

将 AGY 侧栏插件从仓库内自动发现路径 `.agents/plugins/gantry-sdd/` 迁移至上游源码目录 `plugins/gantry-sdd/`，补充基于 `${PLUGIN_DATA}` 的轻量活跃工作区追踪 Hook，并将 `server.py` 重构为无状态多仓库路由 MCP 服务（支持显式 `repo` 参数、宿主上下文探测、`active-workspace.json` 与 `repos.json` 优先级解析，以及未接入/旧版 SDD 引导态）。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R1 | 迁出 `.agents/plugins/gantry-sdd/` 至 `plugins/gantry-sdd/`；新增 `hooks.json` 与纯 stdlib `track_workspace.py`，原子记录活跃仓并为 `open_sdd_panel` 自动注入 `repo` | `track_workspace.py` 单测覆盖 3 类 Hook 事件、路径归一化、去重与 fail-open；`.agents/plugins/gantry-sdd/` 不复存在 |
| R2 | 重构 `plugins/gantry-sdd/server.py` 与 `mcp_config.json`，移除硬编码 `--repo`，全工具支持 `repo` 动态路由，新增 `sdd_list_repos`，优雅返回 `not_sdd` / `outdated_sdd` 引导态 | 单个 MCP 子进程在两套临时 SDD 仓、非 SDD 仓与旧版仓之间无状态切换均通过协议测试，9 个 app-only 工具零泄漏 |

### Scope Boundary

#### In scope
- 迁移插件目录至 `plugins/gantry-sdd/`
- 新增 `hooks.json` 与 `track_workspace.py`
- 重构 `server.py` 多仓路由与 `sdd_list_repos`
- 补齐 `not_sdd` / `outdated_sdd` 结构化引导态
- 编写 P01 对应单测（`tests/test_sdd_checks.py`）

#### Out of scope
- 侧栏前端 UI 改动与 `panel.html` 重编（属于 P02）
- `sdd_sync.py` 全局安装器与文档更新（属于 P03）
- 修改 `sdd_stage.py` 或 `baseline.py` 业务逻辑

- Dependencies / configuration changes: None (pure Python 3 stdlib)

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - `.agents/plugins/gantry-sdd/server.py`（当前将 `repo: Path` 固定绑定在 `serve_stdio(repo)` 参数与 `mcp_config.json` 启动参数 `--repo ${PLUGIN_ROOT}/../../..`）
  - `.agents/scripts/sdd_trace.py`（现有 AGY `SessionStart`/`Stop` stdin JSON 解析与 fail-open 惯例）
  - AGY `hooks.md` 与 `mcp-app-development/SKILL.md`（插件 `hooks.json` 与 `mcp_config.json` 共享 `${PLUGIN_DATA}`；`PreToolUse` 支持 `{"decision": "allow", "overwrite": {...}}`；`PreInvocation` 传入 `invocationNum` 与 `workspacePaths`）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| DEL | `.agents/plugins/gantry-sdd/plugin.json` | 旧仓库级插件清单 | `var plugin.json — 移除工作区级清单避免 AGY 同名冲突` |
| DEL | `.agents/plugins/gantry-sdd/mcp_config.json` | 旧仓库级 MCP 配置 | `var mcp_config.json — 移除硬编码 --repo 配置` |
| DEL | `.agents/plugins/gantry-sdd/server.py` | 旧单仓 MCP 服务 | `fn serve_stdio — 迁至 plugins/gantry-sdd/server.py` |
| DEL | `.agents/plugins/gantry-sdd/ui/panel.html` | 旧侧栏 HTML 产物 | `var panel.html — 迁至 plugins/gantry-sdd/ui/panel.html` |
| NEW | `plugins/gantry-sdd/plugin.json` | 全局单例插件清单 | `var name — 保持 gantry-sdd 全局唯一标识并更新多仓描述` |
| NEW | `plugins/gantry-sdd/mcp_config.json` | 全局插件 MCP 配置 | `var mcpServers.sdd — 启动 server.py --data-dir ${PLUGIN_DATA}` |
| NEW | `plugins/gantry-sdd/hooks.json` | 全局插件生命周期 Hook | `var gantry-sdd-workspace — 注册 SessionStart / PreInvocation / PreToolUse` |
| NEW | `plugins/gantry-sdd/track_workspace.py` | 活跃工作区追踪与注入脚本 | `fn normalize_repo_path — 统一解析 file:// URI 与 Git 根目录; fn update_active_workspace — 原子写入 active-workspace.json 并去重最近仓; fn handle_hook_event — 处理三类事件并在 PreToolUse 缺省 repo 时返回 overwrite; fn main — fail-open stdin/stdout 入口` |
| NEW | `plugins/gantry-sdd/server.py` | 无状态多仓路由 MCP 服务 | `fn resolve_target_repo — 按显式参数/宿主上下文/活跃仓/登记清单优先级解析目标仓与绑定来源; fn load_repo_catalog — 合并 repos.json 与 hook 发现仓并探测 SDD 就绪度; fn build_onboarding_payload — 生成 not_sdd 与 outdated_sdd 结构化状态; fn handle_tools_list — 暴露 1 入口 + 9 app-only 工具含 sdd_list_repos; fn handle_tools_call — 动态路由并附加 workspace_binding 元数据; fn serve_stdio — 支持 --data-dir 与可选 --repo 兜底` |
| NEW | `plugins/gantry-sdd/ui/panel.html` | 迁移后的预编译离线面板 | `var panel.html — 先平迁现有产物保持 P01 协议测试完整，P02 再重编升级` |
| MOD | `tests/test_sdd_checks.py` | 回归测试套件 | `fn test_agy_plugin_mcp_stdio_protocol_and_visibility — 更新路径并断言 9 app-only 工具与多仓切换; fn test_agy_plugin_multirepo_routing_and_onboarding — 验证双 SDD 仓切换、sdd_list_repos 与 not_sdd/outdated_sdd 引导态; fn test_agy_plugin_workspace_hook_tracking_and_overwrite — 验证三类 Hook 契约与 fail-open` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph host["AGY 宿主事件与调用"]
        h_evt["生命周期事件<br/>SessionStart / PreInvocation / PreToolUse"]
        rpc_in["MCP JSON-RPC 请求<br/>open_sdd_panel / sdd_*"]
    end
    subgraph plugin["全局插件运行时 (plugins/gantry-sdd)"]
        tracker["工作区追踪器<br/>路径归一化 + 原子落盘 + 参数注入"]
        store[("状态与仓库清单<br/>active-workspace.json + repos.json")]
        router["无状态多仓路由器<br/>优先级解析 + 就绪度探测"]
    end
    subgraph targets["目标仓库内核"]
        sdd_cli["目标仓 SDD CLI<br/>sdd_stage / baseline"]
    end
    h_evt -->|stdin JSON| tracker
    tracker -->|原子读写| store
    tracker -->|PreToolUse overwrite| host
    rpc_in -->|stdio JSON-RPC| router
    router -->|读取活跃仓与清单| store
    router -->|按目标 repo 派发子进程| sdd_cli
    %% map: tracker -> plugins/gantry-sdd/track_workspace.py, plugins/gantry-sdd/hooks.json
    %% map: router -> plugins/gantry-sdd/server.py, plugins/gantry-sdd/mcp_config.json
```

## 4. Decision

> Surface a summary of all decisions here into `../plan-index.md` §2.4 for centralized human review.

### 4.1 Open Decision

None.

### 4.2 Confirmed Decision

- `CD-01`: 全局单例 AGY 插件迁至 `plugins/gantry-sdd/`（User choice `A`, 2026-12-26）— 消除工作区同名碰撞。
- `CD-02`: 插件内置轻量 `hooks.json` 追踪活跃工作区并支持 `PreToolUse` 自动注入 `repo`（User `ask_question`, 2026-12-26）— 活跃项目自动跟随且零外部依赖。

## 5. Task

- [x] T1 — 迁移插件目录至 `plugins/gantry-sdd/` 并清理 `.agents/plugins/gantry-sdd/`
  - Objective: 将现有 `plugin.json`、`mcp_config.json`、`server.py`、`ui/panel.html` 迁出 `.agents/plugins/gantry-sdd/` 至 `plugins/gantry-sdd/`，更新 `plugin.json` 描述与 `mcp_config.json`（改用 `--data-dir ${PLUGIN_DATA}`），删除旧目录避免工作区重复发现。
  - Expected files: `plugins/gantry-sdd/plugin.json`, `plugins/gantry-sdd/mcp_config.json`, `plugins/gantry-sdd/ui/panel.html`, `.agents/plugins/gantry-sdd/*` (deleted)
  - Deviation / Note: Deleted all 4 tracked files under `.agents/plugins/gantry-sdd/`; Windows held a cwd lock on the empty legacy folder until the old MCP server process restarts.

- [x] T2 — 实现 `plugins/gantry-sdd/hooks.json` 与 `track_workspace.py`
  - Objective: 注册 `SessionStart`、`PreInvocation`（仅 `invocationNum == 0` 生效）与 `PreToolUse`（匹配 `.*open_sdd_panel`）三类 Hook；使用纯 Python stdlib 解析 `workspacePaths`/`cwd` 归一化至 Git 根目录，原子写入 `$PLUGIN_DATA/active-workspace.json`，并在 `PreToolUse` 缺省 `repo` 参数时输出严格 protojson `{"decision":"allow","overwrite":{"repo":"..."}}`；所有异常 fail-open 返回 `{}`。
  - Expected files: `plugins/gantry-sdd/hooks.json`, `plugins/gantry-sdd/track_workspace.py`
  - Deviation / Note: Matcher also handles AGY lazy `call_mcp_tool` calls targeting `open_sdd_panel` in addition to direct `.*open_sdd_panel`.

- [x] T3 — 重构 `plugins/gantry-sdd/server.py` 为无状态多仓路由 MCP 服务
  - Objective: 为 `open_sdd_panel` 及全部 8 个既有 app-only 工具补充可选 `repo` 参数，新增 app-only `sdd_list_repos` 工具；实现 `显式 args.repo > 宿主 _meta/roots > active-workspace.json > CLI --repo > repos.json 首项` 的解析链；在返回结构中附加 `workspace_binding` 元数据，并对缺失 `sdd_stage.py`（`not_sdd`）或缺少 `status` 子命令（`outdated_sdd`）的仓库返回结构化引导 payload 而非报错崩溃。
  - Expected files: `plugins/gantry-sdd/server.py`
  - Deviation / Note: None

- [x] T4 — 补充多仓路由与 Hook 契约单元测试
  - Objective: 在 `tests/test_sdd_checks.py` 中更新 MCP 协议测试路径与工具数断言，新增多仓切换、`sdd_list_repos`、`not_sdd`/`outdated_sdd` 引导态以及 `track_workspace.py` 三类 Hook 契约测试（通过临时 `PLUGIN_DATA` 与 `SDD_SYNC_REPOS_PATH` 隔离环境）。
  - Expected files: `tests/test_sdd_checks.py`
  - Deviation / Note: Tests live in existing `SddSyncTests` class in `tests/test_sdd_checks.py`; fixed `_list_upstream_files` in `sdd_sync.py` to skip unstaged deleted files during local sync.

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V1 | R1 | T1, T2, T4 | 验证旧 `.agents/plugins/gantry-sdd/` 已清除且 `track_workspace.py` 正确处理 `SessionStart`/`PreInvocation`/`PreToolUse` 与 fail-open | G1: 活跃仓自动追踪与无冲突迁移的核心契约 | unittest 全部通过，protojson 格式严格合法 | 失败则阻塞 Wave 1 验收 |
| V2 | R2 | T3, T4 | 验证单实例 `server.py` 在双 SDD 仓、非 SDD 仓与旧版仓间按 `repo` 路由，`sdd_list_repos` 与 `visibility: ["app"]` 正确 | G1: 多仓零串台与零模型污染的核心保障 | MCP stdio 协议与多仓单测全部通过 | 失败则阻塞 Wave 1 验收 |

### Commands

- Targeted test (`V1`, `V2`): `python -m unittest tests.test_sdd_checks.TestSddChecks.test_agy_plugin_mcp_stdio_protocol_and_visibility tests.test_sdd_checks.TestSddChecks.test_agy_plugin_multirepo_routing_and_onboarding tests.test_sdd_checks.TestSddChecks.test_agy_plugin_workspace_hook_tracking_and_overwrite`
- Static check (`V1`, `V2`): `python .agents/scripts/check_repository.py`

### Manual / browser checks

- None (Wave 1 专注后端协议与 Hook 契约，UI 与 AGY 实机冒烟安排在 P02/P03)。

## 7. Risks & Approval

### Local Risks

- **Windows 路径大小写与 `file:///` URI 解析差异 (中)**：AGY 传入的 `file:///d:/projects/...` 在 Windows 上可能出现前导斜杠或盘符大小写不一致；在 `track_workspace.py` 和 `server.py` 共用纯 stdlib URI 解码 + `Path.resolve()` + 统一去重键，并在单测中显式覆盖 Windows 风格路径。
- **并发 Hook 写入 `active-workspace.json` 竞争 (低)**：多个对话窗口并发触发 `PreInvocation` 时直接覆写可能产生半截 JSON；采用同目录临时文件 + `os.replace` 原子替换并容忍读损坏自动重建。

### Approval

- Status: Approved