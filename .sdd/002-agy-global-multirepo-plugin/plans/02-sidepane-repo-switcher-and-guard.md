# Plan 2 — Side-Pane Repo Switcher, Onboarding State & Cross-Repo Guard (Agent Execution Spec)

> Language: Keep headings, field labels, status enums, file paths, symbol kinds/names, CLI commands, and standard technical terms in English. Fill business descriptions, Mermaid labels, decisions, task objectives, and acceptance descriptions in concise **Simplified Chinese** (rendered directly into `plan-view.html`), unless the user explicitly requests another language.

Exact execution contract for Agent Implementation and reverse Verification; human-first overview, change tree, surfaced decisions, and verification walkthrough live in `../plan-index.md`.

## 1. Metadata

- Plan ID: P02
- Iteration: `002-agy-global-multirepo-plugin`
- Wave / Target Baseline: Wave 2 (`b2`)
- Status: Approved
- Depends on: P01
- Requirement IDs: R3, R6

## 2. Goal & Scope

升级上游 `tools/agy-sidepane/` 前端源码与构建目标（输出至 `plugins/gantry-sdd/ui/panel.html`），在保持 Style A v4 视觉与离线零外链约束的前提下，补齐顶栏仓库切换器、非固定态活跃仓自动跟随（固定态提供轻提示切换条）、未接入/旧版 SDD 仓库引导视图，以及跨仓 `sendMessage` 防脑裂确认护栏。

### Requirement Mapping

| Requirement ID | Outcome in this Plan | Acceptance signal |
|---|---|---|
| R3 | 构建输出 `plugins/gantry-sdd/ui/panel.html`；实现顶栏仓库切换、自动跟随、未接入/旧版引导卡及跨仓发送确认条 | 离线 CSP 单测全绿；无头浏览器深浅色截图验证 4 类新增交互态布局无裁切、无外链 |
| R6 | 当 `workspace_binding.source` 无法确证与当前空会话同仓或用户手动固定了其他仓时，在发指令前给出显式目标仓确认 | 确认条阻止静默跨仓发送，确认或切仓后可正常派发命令 |

### Scope Boundary

#### In scope
- 调整 `build.mjs` 输出路径至 `plugins/gantry-sdd/ui/panel.html`
- `main.ts` 多仓状态机、自动跟随与 `repo` 透传
- `views.ts` 仓库切换器、`not_sdd`/`outdated_sdd` 引导卡与防脑裂确认条
- `styles.css` 适配新增控件（严格使用 AGY 宿主变量）
- 无头浏览器深浅色视觉验收与离线 CSP 单测更新

#### Out of scope
- 改变 Style A v4 既有 4 阶段主视图布局与配色体系
- 引入新 npm 运行依赖或外部 CDN 资源
- 修改后端 Python 内核逻辑（已在 P01 完成）

- Dependencies / configuration changes: None (reuses existing `tools/agy-sidepane/package.json`)

## 3. Impact Surface

- Inspected repository evidence / similar implementation:
  - `tools/agy-sidepane/build.mjs`（当前 `OUT_FILE` 指向 `.agents/plugins/gantry-sdd/ui/panel.html`）
  - `tools/agy-sidepane/src/main.ts`（`refreshState`、`dispatchAction`、`sendPromptToChat`、`connectApp` 与 `__SDD_PREVIEW__` 预览钩子）
  - `tools/agy-sidepane/src/views.ts`（`StatusPayload`、`UiState`、`renderTopHeader`、`renderSwitcherDrawer`、`renderApp`）
  - `tools/agy-sidepane/src/styles.css`（全量映射 `--color-background-*` / `--color-text-*` / `--color-border-*`）

### 3.1 File & Symbol Map

| Op | File | Module / Role | Symbols (`kind name — description`, separated by `;`) |
|---|---|---|---|
| MOD | `tools/agy-sidepane/build.mjs` | 单文件构建脚本 | `var OUT_FILE — 指向 plugins/gantry-sdd/ui/panel.html 并维持 2 MiB 与零外链 CSP 断言` |
| MOD | `tools/agy-sidepane/src/views.ts` | 视图与类型定义 | `interface RepoCatalogItem — 仓库清单项（path/name/sdd_ready/branch）; interface WorkspaceBinding — 绑定来源与活跃 Hook 仓信息; interface UiState — 新增 selectedRepoPath / repoPinnedByUser / repoPickerOpen / pendingChatDispatch 字段; fn renderTopHeader — 顶部增加轻量仓库上下文切换入口; fn renderRepoPicker — 渲染已登记与活跃仓切换面板及手动路径输入; fn renderActiveRepoHintBanner — 手动固定其他仓且活跃对话切仓时提示一键切换; fn renderOnboardingView — 渲染 not_sdd 与 outdated_sdd 引导卡; fn renderDispatchGuardBanner — 跨仓风险时渲染目标仓确认条; fn renderApp — 串联新视图态与护栏` |
| MOD | `tools/agy-sidepane/src/main.ts` | 前端交互状态机 | `fn callWithRepo — 为所有 sdd_* 工具统一附带当前 selectedRepoPath; fn loadRepoCatalog — 调用 sdd_list_repos 刷新可选仓库; fn switchRepo — 切换目标仓并清空迭代/勾选缓存; fn refreshState — 轮询时在非固定态自动跟随 active_hook_repo; fn requestSendPrompt — 判定同仓置信度，存在跨仓风险时挂起 pendingChatDispatch 等待一键确认` |
| MOD | `tools/agy-sidepane/src/styles.css` | 宿主变量样式表 | `ui .repo-pill / .repo-picker / .sync-hint-banner / .guard-banner — 紧凑无滚动条截断样式，完整支持亮暗双主题` |
| MOD | `plugins/gantry-sdd/ui/panel.html` | 预编译离线单文件 UI | `var panel.html — 由 npm run build 重新编译入库` |
| MOD | `tests/test_sdd_checks.py` | 离线 UI 断言测试 | `fn test_agy_panel_html_offline_csp_invariants — 指向 plugins/gantry-sdd/ui/panel.html 并校验离线与双主题约束` |

### 3.2 Component Architecture

```mermaid
flowchart LR
    subgraph mcp["全局多仓 MCP 服务"]
        status["状态与绑定元数据<br/>sdd_status / workspace_binding"]
        catalog["仓库目录接口<br/>sdd_list_repos"]
    end
    subgraph ui["侧栏离线单文件 UI (tools/agy-sidepane)"]
        ctrl["多仓状态控制器<br/>自动跟随 + 手动固定 + repo 透传"]
        picker["仓库切换与引导视图<br/>Repo Switcher + not_sdd/outdated_sdd"]
        guard["跨仓指令防脑裂护栏<br/>sendMessage 目标仓确认"]
    end
    subgraph host["AGY 对话与侧栏宿主"]
        chat["当前对话会话<br/>app.sendMessage"]
    end
    status -->|周期状态与 active_hook_repo| ctrl
    catalog -->|已登记/活跃仓列表| picker
    ctrl -->|渲染与切仓| picker
    ctrl -->|派发前校验同仓状态| guard
    guard -->|用户确认或已绑定| chat
    %% map: ctrl -> tools/agy-sidepane/src/main.ts
    %% map: picker -> tools/agy-sidepane/src/views.ts, tools/agy-sidepane/src/styles.css
    %% map: guard -> tools/agy-sidepane/src/main.ts, tools/agy-sidepane/src/views.ts
```

## 4. Decision

> Surface a summary of all decisions here into `../plan-index.md` §2.4 for centralized human review.

### 4.1 Open Decision

None.

### 4.2 Confirmed Decision

- `CD-02`: 顶栏一键切仓 + 非固定态自动跟随活跃仓 + 跨仓 `sendMessage` 防脑裂确认护栏（User `ask_question`, 2026-12-26）。

## 5. Task

- [x] T1 — 更新 `tools/agy-sidepane/build.mjs` 输出路径至 `plugins/gantry-sdd/ui/panel.html`
  - Objective: 将单文件 HTML 产物路径从 `.agents/plugins/gantry-sdd/ui/panel.html` 切换为 `plugins/gantry-sdd/ui/panel.html`，保持离线零外链与 2 MiB 体积校验。
  - Expected files: `tools/agy-sidepane/build.mjs`
  - Deviation / Note: None

- [x] T2 — 扩展 `views.ts` 与 `styles.css` 支持仓库切换器、引导态与跨仓防护条
  - Objective: 在不破坏 Style A v4 极简密度的前提下，实现顶栏仓库切换入口与抽屉（展示仓库名、路径摘要、SDD 状态标签及手动路径输入框）、固定态下活跃对话切仓提示条、`not_sdd`/`outdated_sdd` 引导视图（含 `sdd-sync` 命令与切往已有 SDD 仓入口），以及跨仓发送确认横幅。
  - Expected files: `tools/agy-sidepane/src/views.ts`, `tools/agy-sidepane/src/styles.css`
  - Deviation / Note: None

- [x] T3 — 升级 `main.ts` 多仓路由透传、自动跟随与防脑裂拦截逻辑
  - Objective: 让所有 `sdd_*` 工具调用透传当前 `selectedRepoPath`；实现 `sdd_list_repos` 加载、切仓后状态复位、非固定态轮询自动跟随 `active_hook_repo`（固定态仅提示不强切）；在 `sendPromptToChat` 前校验 `workspace_binding.source` 与 `repoPinnedByUser`，存在跨仓不确定性时通过内联确认条放行；同步扩展 `__SDD_PREVIEW__` 支持离线视觉检查新状态。
  - Expected files: `tools/agy-sidepane/src/main.ts`
  - Deviation / Note: None

- [x] T4 — 编译 `plugins/gantry-sdd/ui/panel.html` 并完成离线 CSP 单测与深浅色无头视觉验收
  - Objective: 运行构建脚本生成最新 `plugins/gantry-sdd/ui/panel.html`，更新 `test_agy_panel_html_offline_csp_invariants`，并通过本地无头浏览器在深/浅主题下截图核查仓库切换器、`not_sdd` 引导态与跨仓确认条的排版无裁切。
  - Expected files: `plugins/gantry-sdd/ui/panel.html`, `tests/test_sdd_checks.py`
  - Deviation / Note: Headless Chrome Playwright visual QA passed in Dark/Light themes at 360x720 with zero overflow or external requests; fixed Light-mode confirm button contrast and repo-name truncation spotted in screenshots.

## 6. Validation

### Traceability

| Check ID | Requirement ID | Task ID | Check | Tier and reason | Expected evidence | Delivery impact / escalation condition |
|---|---|---|---|---|---|---|
| V3 | R3 | T1, T2, T3, T4 | 构建产出 `plugins/gantry-sdd/ui/panel.html`，离线 CSP 与双主题断言通过，且深浅色无头截图验证新界面无裁切 | G1: 保证零白屏与多仓切换交互可用 | `npm run build` 退出 0，`test_agy_panel_html_offline_csp_invariants` 通过，无头视觉截图审查通过 | 失败则阻塞 Wave 2 验收 |
| V6 | R6 | T2, T3, T4 | 空会话未绑定或手动固定其他仓时，点击发送指令弹出目标仓确认条而非静默发送 | G2: 宿主未透传空窗路径时的防脑裂兜底机制 | 预览态交互验证确认条拦截与放行行为正确 | 确认条失效则升级阻断交付 |

### Commands

- Build command (`V3`): `npm --prefix tools/agy-sidepane run build`
- Type check (`V3`): `npm --prefix tools/agy-sidepane exec tsc -- --noEmit`
- Targeted test (`V3`): `python -m unittest tests.test_sdd_checks.TestSddChecks.test_agy_panel_html_offline_csp_invariants`

### Manual / browser checks

- `V3` / `V6` — 通过本地无头浏览器加载 `plugins/gantry-sdd/ui/panel.html?preview=1` 并注入 `__SDD_PREVIEW__`，分别截图检查 Dark/Light 主题下的「仓库切换抽屉」「`not_sdd` / `outdated_sdd` 引导态」「固定态活跃仓提示条」与「跨仓发送二次确认条」。

## 7. Risks & Approval

### Local Risks

- **窄侧栏（~320px）顶栏信息拥挤与文本溢出 (中)**：同时展示仓库名、迭代名与分支名易挤爆顶栏；保持顶栏单行主标题 + 紧致仓库切换胶囊（带 `truncate` 与 tooltip），将完整仓库路径下沉到切换抽屉内部展示。
- **轮询自动跟随打断正在填写的表单输入 (中)**：若用户在空表单输入 `slug` 或勾选文件时后台 Hook 触发切仓，直接替换状态会丢输入；在 `state.busyAction || state.slugInput.trim() || state.repoPickerOpen || state.switcherOpen` 时暂停自动切仓，改展示顶部轻提示条。

### Approval

- Status: Approved