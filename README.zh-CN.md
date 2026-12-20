# Gantry-SDD

**为 AI Coding Agent 架设的刚性工程龙门架——人类控制面、确定性阶段门禁、离线可视化方案评审台与仓库级原子 Trace 审计。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/Python-3.10%2B%20纯标准库-2ea44f.svg)](docs/sync-and-upgrade.md)
[![Harnesses](https://img.shields.io/badge/Harnesses-AGY%20%7C%20Codex%20%7C%20Pi%20%7C%20Copilot-6f42c1.svg)](docs/harnesses.md)

[English](README.md) | 简体中文

---

## 为什么要有 Gantry-SDD？

今天的大模型已经具备极强的代码生成推力，但在真实工程仓库里，团队往往在两个极端之间反复碰壁：

- **纯 Vibe Coding 很快失控**：本来只是随口排查一个 Bug，Agent 顺手就把代码改了；跨会话开发遗忘早期约束、改坏旧功能；甚至在过期代码上自信地汇报“测试全部通过”。
- **纯 Prompt 模板式 SDD 又重又虚**：写出一堆上千行、根本没人想读的 Markdown 文档；验证与交付阶段让大模型反复烧 Token 抄文件清单和日志；核心纪律全靠“祈祷模型自觉遵守”，没有真正的硬约束。

**Gantry-SDD 的核心主张很简单**：把大模型当成高推力火箭发动机，不要只在箭体上贴“请注意安全”的纸条，而要在仓库外围架起一座**刚性工程龙门架（Gantry）**：

- **语义理解、架构权衡与关键拍板**，留给人类与大模型；
- **分支绑定、代码/方案 SHA256 指纹验鲜、多波次基线与安全回滚、真实命令/文件证据采集、交付收据生成**，全部下沉为**零第三方依赖、零 LLM Token 的确定性 Python 脚本**。

```mermaid
flowchart LR
    subgraph CP["人类控制面 · Control Plane"]
        C1["默认严格只读的需求探索"]
        C2["plan-view.html 可视化评审"]
        C3["显式审批与决策拍板"]
        C4["纯人话 Stage 完成汇报"]
    end

    subgraph SHELL["确定性工程壳 · 0 LLM Tokens"]
        S1["sdd_stage.py · 阶段编排"]
        S2["code_snapshot · SHA256 验鲜锁"]
        S3["baseline.py · b1..bN 安全回滚"]
        S4["sdd_trace.py · 原子事实账本"]
    end

    subgraph EXEC["Agent 执行面 · Execution"]
        E1["显式调用的阶段 Skills"]
        E2["plans/0N-*.md 执行规格"]
        E3["可选 $sdd-agents 委派"]
        E4["独立特性分支与单写者隔离"]
    end

    CP -- "审批放行" --> SHELL
    SHELL -- "受控执行" --> EXEC
    EXEC -- "改动与命令事实" --> SHELL
    SHELL -- "证据与人话汇报" --> CP
```

完整设计背景与取舍详见 [设计哲学 (docs/philosophy.md)](docs/philosophy.md)。

---

## 四大核心能力

1. **默认严格只读 + 双速执行通道**  
   日常讨论需求、排查 Bug、方案对比期间严格只读，绝不偷改代码或触发部署。中大型需求走显式分阶段闭环（`$sdd-plan` → `$sdd-implementation` → `$sdd-verify` → `$sdd-baseline` → `$sdd-delivery`）；3 文件以内、低风险的小改动走交互确认或显式触发的 `$sdd-direct` 快通道，自动沉淀 `.sdd/direct/YYYY-MM-DD-<slug>.md` 记录。
2. **双层 Plan + 冻结版离线可视化评审台**  
   `plan-index.md` 面向人类审阅（背景、架构、波次路线、决策与风险），`plans/0N-*.md` 面向 Agent 执行。通过 `render_plan_view.py` 一键渲染成纯离线单文件 `plan-view.html`——支持亮/暗双主题、可缩放平移与组件到文件联动下钻的 C4 架构图、带 `[NEW]/[MOD]/[DEL]` 标注的代码目录大纲、Task 绑定检查项与 Trace 卡片，且 **UI 模板完全冻结，Agent 零 Token 写 HTML/CSS**。
3. **零 Token 确定性工程流水线**  
   纯 Python 标准库脚本接管所有机械活：自动绑定非受保护特性分支（`feat/sdd-<NNN-slug>`）；对工作区代码与 Plan 计算 SHA256 指纹，任何改动立刻令旧 `Passed` 失效；支持 `b1..bN` 多波次基线提交与安全回滚（本地未推自动归档备份，已推分支自动走非破坏性 `git revert`）；`delivery.md` 交付收据全自动生成。
4. **仓库级原子 Trace 审计层**  
   通过各 Harness 生命周期 Hook 自动采集真实文件改动、命令及退出码、子 Agent 链路与人工外改工作区水印（`external_edit`），落地至 gitignored 的 `.sdd/.trace/`，按迭代编译为可追踪的 `evidence-ledger.jsonl`，并提供有界 CLI 查询（`summary` / `blame` / `timeline` / `query` / `show`），杜绝“口头验证通过”。

---

## 30 秒快速上手

一次安装全局 `sdd-sync` 命令（仅需 Python 3.10+ 与 Git，零第三方依赖）：

```bash
git clone https://github.com/isKEKE/Gantry-SDD.git
python Gantry-SDD/.agents/scripts/sdd_sync.py --install-global
```

在任意目标 Git 仓库根目录执行一键同步（不会覆盖目标仓库已有的 `.memory/`、`.sdd/`、自定义技能或定制过的 `AGENTS.md`）：

```bash
cd /path/to/your-project
sdd-sync
```

日常使用节奏：

```text
# 1. 在普通对话里自由讨论需求、排查根因（严格只读，零误改风险）
# 2. 收敛后显式选择通道：
$sdd-direct 修复 SSE 断线重连后 Last-Event-ID 过期   # 边界清晰的小改（<= 3 文件）
$sdd-plan 根据刚才的讨论创建迭代计划                   # 生成双层 Plan + plan-view.html
$sdd-plan approve 001                                  # 审批放行当前波次
$sdd-run 001                                           # 实现 -> 验证 -> 范围修复自动闭环
$sdd-baseline 001                                      # 将已验证波次锁定为基线 b1
$sdd-delivery 001                                      # 自动生成交付收据、提交并推送特性分支
```

> 如果你在内网或私有 Git（如 Gitea / GitLab）维护自己的镜像源，只需在个人环境配置 `$SDD_SYNC_SOURCE` 或 `~/.config/sdd-sync/config.json`，仓库本身无需写入任何私有地址。详见 [同步与私有源配置指南](docs/sync-and-upgrade.md)。

---

## 多 Harness 适配矩阵

核心规范与确定性 Python CLI 与宿主解耦，薄适配层对接各主流 Coding Agent 工具：

| 工具 / Harness | 支持程度 | 接入方式 |
|---|---|---|
| **Antigravity (AGY)** | 原生 Hook + Skills | `.agents/hooks.json`（`SessionStart`/`Stop` 校验与原子 Trace）+ `.agents/skills/` |
| **Codex CLI** | 原生 Hook + Skills | `.codex/hooks.json` + `.codex/config.toml` + `agents/openai.yaml`（禁止隐式触发） |
| **Pi Coding Agent** | 原生扩展 + Skills | `.pi/extensions/sdd-checks.ts`（`agent_settled` 检查与 Trace）+ `/skill:sdd-*` |
| **GitHub Copilot** | 仓库级指令 | `.github/copilot-instructions.md` + 通用 Python CLI |
| **Claude Code / Cursor 等** | 通用核心兼容 | 读取 `AGENTS.md` 与 `.agents/skills/`，直接调用 `sdd_stage.py` / `baseline.py` / `sdd_trace.py` |

---

## 文档导航

- **[设计哲学 (docs/philosophy.md)](docs/philosophy.md)** — 为什么要造 Gantry-SDD、控制面/执行面解耦、零 Token 确定性工程与防幻觉 Trace 原理。
- **[工作流与阶段手册 (docs/workflow.md)](docs/workflow.md)** — 完整阶段边界、多基线回滚、`$sdd-direct`、`$sdd-run`、`$sdd-agents`、`$sdd-root` 与 `.memory/` 规范。
- **[Harness 适配与原子 Trace (docs/harnesses.md)](docs/harnesses.md)** — AGY / Codex / Pi / Copilot Hook 机制、`sdd_trace.py` 有界查询 CLI 与 `plan-view.html` 渲染说明。
- **[一键同步、升级与私有源配置 (docs/sync-and-upgrade.md)](docs/sync-and-upgrade.md)** — `sdd-sync` 安装、升级保护、过期文件清理，以及通过环境变量/配置文件切割私有源的最佳实践。

---

## 仓库自检与测试

```bash
python .agents/scripts/check_repository.py
python -m unittest discover -s tests -v
```

若本机安装了 Pi，可额外执行原生兼容性校验：

```bash
node tests/check_pi_compat.mjs <path-to-installed-pi-coding-agent>
```

## 开源协议

基于 [MIT License](LICENSE) 开源。
