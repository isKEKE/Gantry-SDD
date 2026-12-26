# Plan 3 — Global Plugin Installer in sdd-sync, Legacy Pruning & Docs Alignment (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P03
- Iteration: `002-agy-global-multirepo-plugin`
- Wave / Target Baseline: Wave 3 (`b3`)
- Status: Approved
- Depends on: P02
- Requirement IDs: R4, R5

## 2. Goal & Scope

升级 `.agents/scripts/sdd_sync.py` 适配全局单例 AGY 插件生命周期（`--install-global` 一并安装/更新全局插件、新增独立 `--install-agy-plugin`、`--self-update` 顺带刷新已装插件、常规同步自动登记 `~/.config/sdd-sync/repos.json` 并清理历史遗留 `.agents/plugins/gantry-sdd/`），同步更新全仓库文档、完成全量自动化测试及 AGY 本机实机多仓切换验证。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R4 | `sdd_sync.py` 支持全局插件安装/刷新、仓库清单登记与下游旧插件清理，且严格保留第三方自定义插件 | `sdd-sync` 相关回归测试全绿（使用临时环境变量隔离宿主全局路径） |
| R5 | 双语 README 与 `docs/` 完整反映全局单例多仓架构，脱敏扫描零命中，全量单测与 AGY 实机 `GetAllPlugins` 多仓冒烟通过 | `python -m unittest tests.test_sdd_checks` 全绿；本机安装后 `GetAllPlugins` 仅呈现全局 `gantry-sdd` 且可跨仓查看 |

### Scope Boundary

#### In scope
- `sdd_sync.py` 全局插件安装/更新与 `repos.json` 登记
- 下游常规同步强制清理遗留 `.agents/plugins/gantry-sdd/`
- 更新 `docs/harnesses.md`、`docs/sync-and-upgrade.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`
- 补齐并更新 `tests/test_sdd_checks.py` 全量测试
- 本机安装全局插件并完成 AGY 实机发现与多仓验证

#### Out of scope
- 修改 `docs/design/sdd-agy-sidepane-v4.fig` 二进制设计稿（可留待大改版再同步）
- 自动修改用户 `~/.gemini/config/config.json`（严格遵守 AGY 插件纪律）
- 自动推送远程分支（留待 `$sdd-delivery` 阶段执行）

- Dependencies / configuration changes: None

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - `.agents/scripts/sdd_sync.py`（现有 `DEFAULT_CONFIG_PATH`、`_install_global_shims`、`_collect_stale_files`、`_sync_from_checkout`、`--install-global` / `--self-update`）
  - `docs/harnesses.md`、`docs/sync-and-upgrade.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`
  - `tests/test_sdd_checks.py`（现有 `test_sync_distributes_agy_plugin_and_prunes_stale_plugin_files` 需更新为验证“清理旧版仓库插件 + 不分发插件 + 登记 `repos.json`”）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| MOD | `.agents/scripts/sdd_sync.py` | 下游同步与全局安装 CLI | `var DEFAULT_REPOS_PATH — 默认 ~/.config/sdd-sync/repos.json（支持 SDD_SYNC_REPOS_PATH 覆盖）; var DEFAULT_AGY_PLUGIN_DIR — 默认 ~/.gemini/config/plugins/gantry-sdd（支持 GANTRY_SDD_AGY_PLUGIN_DIR 覆盖）; var AGY_PLUGIN_FILES — 明确白名单 6 个全局插件运行时文件; fn _register_synced_repo — 原子登记同步仓库至 repos.json 并清理失效路径; fn _install_agy_plugin — 从源码目录复制全局插件文件并清理目标目录残留文件; fn _collect_stale_files — 始终把下游遗留的 .agents/plugins/gantry-sdd/** 纳入待清理集合，同时绝不触碰其他第三方插件; fn _build_parser — 新增 --install-agy-plugin 参数; fn main — 打通 --install-global / --install-agy-plugin / --self-update 分支` |
| MOD | `docs/harnesses.md` | 宿主适配文档 | `var Antigravity (AGY) — 更新为全局单例插件、Hook 活跃仓追踪、多仓切换与防脑裂说明` |
| MOD | `docs/sync-and-upgrade.md` | 同步与升级指南 | `var Global AGY Plugin — 补充 --install-global / --install-agy-plugin、repos.json 清单与旧插件自动清理说明` |
| MOD | `docs/workflow.md` | 工作流指南 | `var Side-Pane Control Plane — 同步全局侧栏入口与多项目切仓说明` |
| MOD | `README.md` | 英文主页文档 | `var Harnesses — 更新 AGY 侧栏行描述为全局单例多仓插件` |
| MOD | `README.zh-CN.md` | 中文主页文档 | `var 工具适配 — 更新 AGY 侧栏行描述为全局单例多仓插件` |
| MOD | `tests/test_sdd_checks.py` | 回归测试套件 | `fn test_sync_prunes_legacy_repo_agy_plugin_and_registers_repo — 替代旧测试，验证清理遗留 .agents/plugins/gantry-sdd/、保留自定义插件、不泄漏 plugins/tools 与登记 repos.json; fn test_sync_installs_and_updates_global_agy_plugin — 验证 --install-global、--install-agy-plugin 与 --self-update 隔离安装` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph cli["sdd-sync 分发与安装面"]
        sync_cmd["常规仓库同步<br/>sdd-sync target"]
        global_cmd["全局安装与自更新<br/>--install-global / --install-agy-plugin / --self-update"]
    end
    subgraph target_repo["业务仓库工作区"]
        framework["SDD 骨架文件<br/>.agents/scripts + skills + hooks"]
        legacy["遗留仓库插件清理<br/>删除 .agents/plugins/gantry-sdd/"]
    end
    subgraph user_home["用户本机全局目录"]
        bin["全局 CLI 垫片<br/>~/.local/bin/sdd-sync"]
        plugin_dir["全局单例插件<br/>~/.gemini/config/plugins/gantry-sdd/"]
        repos_reg[("已同步仓库清单<br/>~/.config/sdd-sync/repos.json")]
    end
    sync_cmd -->|写入框架并剔除插件| framework
    sync_cmd -->|自动清理旧冲突目录| legacy
    sync_cmd -->|原子登记仓库坐标| repos_reg
    global_cmd -->|安装或刷新 CLI| bin
    global_cmd -->|安装或刷新全局插件| plugin_dir
    %% map: sync_cmd -> .agents/scripts/sdd_sync.py
    %% map: global_cmd -> .agents/scripts/sdd_sync.py
```

## 4. Decision

> Surface a summary of all decisions here into `../plan-index.md` §2.4 for centralized human review.

### 4.1 Open Decision

None.

### 4.2 Confirmed Decision

- `CD-03`: `--install-global` 一并安装/更新全局 CLI 与 AGY 全局插件，同时提供独立 `--install-agy-plugin`；`--self-update` 顺带刷新已安装的全局插件；常规同步仅登记 `repos.json` 与清理旧版 `.agents/plugins/gantry-sdd/`（User `ask_question`, 2026-12-26）。

## 5. Task

- [x] T1 — 升级 `.agents/scripts/sdd_sync.py` 支持全局 AGY 插件安装、刷新、仓库登记与旧插件清理
  - Objective: 实现 `_register_synced_repo`（写入 `~/.config/sdd-sync/repos.json`，支持 `SDD_SYNC_REPOS_PATH` 覆盖）与 `_install_agy_plugin`（安装 `plugins/gantry-sdd/` 6 个运行时文件到 `~/.gemini/config/plugins/gantry-sdd/`，支持 `GANTRY_SDD_AGY_PLUGIN_DIR` 覆盖）；接入 `--install-global`、`--install-agy-plugin` 与 `--self-update`；在 `_collect_stale_files` 中确保始终清理下游遗留 `.agents/plugins/gantry-sdd/` 而不动任何其他自定义插件。
  - Expected files: `.agents/scripts/sdd_sync.py`
  - Deviation / Note: Also supports `SDD_SYNC_BIN_DIR` override for isolated CLI shim testing and skips unstaged deleted tracked files during local dirty-tree sync.

- [x] T2 — 同步更新双语 README 与 `docs/` 文档
  - Objective: 更新 `docs/harnesses.md`、`docs/sync-and-upgrade.md`、`docs/workflow.md`、`README.md`、`README.zh-CN.md`，准确说明 AGY 全局单例插件安装命令、多仓自动跟随与防脑裂机制，以及从旧版仓库级插件迁移的清理行为，确保零个人隐私或内网信息。
  - Expected files: `docs/harnesses.md`, `docs/sync-and-upgrade.md`, `docs/workflow.md`, `README.md`, `README.zh-CN.md`
  - Deviation / Note: None

- [x] T3 — 补齐 `sdd-sync` 全局安装与旧插件清理单测并跑通全量回归
  - Objective: 更新并新增 `tests/test_sdd_checks.py` 用例，覆盖遗留 `.agents/plugins/gantry-sdd/` 清理、第三方插件保留、`repos.json` 登记以及 `--install-global` / `--install-agy-plugin` / `--self-update`；跑通全量 `python -m unittest tests.test_sdd_checks` 与 `check_repository.py`。
  - Expected files: `tests/test_sdd_checks.py`
  - Deviation / Note: Added default per-test isolation (`SDD_SYNC_REPOS_PATH`, `GANTRY_SDD_AGY_PLUGIN_DIR`, `SDD_SYNC_BIN_DIR`) in `SddSyncTests.setUp` so tests never touch user home configs.

- [x] T4 — 执行公开仓库脱敏检查与本机 AGY 实机全局插件冒烟验证
  - Objective: 对变更文件执行关键词脱敏静态检查；在本机通过 `--install-agy-plugin` 安装到 `~/.gemini/config/plugins/gantry-sdd/`，调用 AGY `GetAllPlugins` 确认仅存在单个全局 `gantry-sdd` 插件（工作区零冲突），并通过实际多仓切换验证无串台。
  - Expected files: None (runtime verification only)
  - Deviation / Note: Sanitization scan returned 0 matches; live AGY `GetAllPlugins` confirmed single `isGlobal: true` `gantry-sdd` plugin (`hooks: true`, `mcp: ["gantry-sdd_sdd"]`) across both tested workspaces. Live side-pane UI click-through after MCP server refresh noted for human confirmation.

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V4 | R4 | T1, T3 | 验证 `sdd_sync.py` 全局插件安装/更新、`repos.json` 登记、清理遗留 `.agents/plugins/gantry-sdd/` 及保留自定义插件 | G1: 保证全机单例安装与旧仓零冲突平滑升级 | 新增及既有同步单测全部绿灯 | 失败则阻塞交付 |
| V5 | R5 | T2, T3, T4 | 全量单测、仓库检查、公开脱敏检查及本机 AGY `GetAllPlugins` 实机全局发现与多仓切换冒烟 | G1: 端到端闭环验证交付质量与公开仓合规 | `unittest` 全绿、0 敏感词命中、`GetAllPlugins` 仅发现单个全局 `gantry-sdd` | 失败则阻塞交付 |

### Commands

- Full regression (`V4`, `V5`): `python -m unittest tests.test_sdd_checks`
- Static repo check (`V5`): `python .agents/scripts/check_repository.py`
- Targeted sync tests (`V4`): `python -m unittest tests.test_sdd_checks.TestSddChecks.test_sync_prunes_legacy_repo_agy_plugin_and_registers_repo tests.test_sdd_checks.TestSddChecks.test_sync_installs_and_updates_global_agy_plugin`

### Manual / browser checks

- `V5` — 运行 `python .agents/scripts/sdd_sync.py --install-agy-plugin --local` 后查询 AGY `GetAllPlugins`（分别传入 `Gantry-SDD` 与 `secondary-repo` 工作区），确认仅存在 1 个 `isGlobal: true` 的 `gantry-sdd` 插件，刷新 MCP Server 后在侧栏验证切仓与防脑裂交互。

## 7. Risks & Approval

### Local Risks

- **`--install-agy-plugin` 从远程拉取时如何找到 `plugins/gantry-sdd/` (中)**：当用户在任意目录运行全局 `sdd-sync --install-agy-plugin`（不在 Gantry-SDD 源码目录内）时，需复用 `sdd_sync.py` 既有的远程克隆 / `--local` 解析逻辑拉取上游后再拷贝 `plugins/gantry-sdd/`，避免只支持本地源码路径。
- **测试污染本机 `~/.gemini/config/plugins/` 或 `~/.config/sdd-sync/repos.json` (高)**：所有单元测试必须通过 `GANTRY_SDD_AGY_PLUGIN_DIR`、`SDD_SYNC_REPOS_PATH` 及 `HOME`/`USERPROFILE` 临时目录严格隔离，绝不触碰开发者真实配置。

### Approval

- Status: Approved