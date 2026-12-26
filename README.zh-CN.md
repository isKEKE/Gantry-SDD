<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg" />
  <img alt="Gantry-SDD — 为 AI Coding Agent 架设的刚性工程龙门架" src="docs/assets/hero-dark.svg" width="100%" />
</picture>

<br />

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-dc2626?style=flat-square&labelColor=0f172a)](LICENSE)
[![Python 3.10+ 纯标准库](https://img.shields.io/badge/Python-3.10%2B%20%E7%BA%AF%E6%A0%87%E5%87%86%E5%BA%93-38bdf8?style=flat-square&labelColor=0f172a)](docs/sync-and-upgrade.md)
[![零 Token 确定性门禁](https://img.shields.io/badge/%E9%98%B6%E6%AE%B5%E9%97%A8%E7%A6%81-0%20LLM%20Tokens-10b981?style=flat-square&labelColor=0f172a)](#系统架构)
[![多 Harness 适配](https://img.shields.io/badge/Harnesses-AGY%20%7C%20Codex%20%7C%20Pi%20%7C%20Copilot-818cf8?style=flat-square&labelColor=0f172a)](#多-harness-适配矩阵)

<br />

[English](README.md) · **简体中文**

[为什么选择](#为什么选择-gantry-sdd) · [核心能力](#核心能力) · [系统架构](#系统架构) · [快速开始](#快速开始) · [工具适配](#多-harness-适配矩阵) · [完整文档](#完整文档)

</div>

---

## 为什么选择 Gantry-SDD？

今天的大模型已经具备极强的代码生成推力，但在真实工程仓库里，团队往往在两个极端之间反复碰壁：

- **纯 Vibe Coding 很快失控。** 本来只是随口排查一个 Bug，Agent 顺手就把代码改了；跨会话开发遗忘早期约束、改坏旧功能；甚至在过期代码上自信地汇报“测试全部通过”。
- **纯 Prompt 模板式 SDD 又重又虚。** 写出一堆上千行、根本没人想读的 Markdown 文档；验证与交付阶段让大模型反复烧 Token 抄文件清单和日志；核心纪律全靠“祈祷模型自觉遵守”，没有真正的硬约束。

<table>
<tr>
<th width="50%">没有 Gantry-SDD · 纯 Vibe / 软 Prompt</th>
<th width="50%">接入 Gantry-SDD · 刚性工程龙门架</th>
</tr>
<tr>
<td>
<sub>你随口问：<code>“SSE 重启后为什么会断流？”</code></sub><br /><br />
Agent 边聊边顺手改了 6 个文件，忘了之前分支里的硬约束，最后顺手修了一行也没重跑测试，直接贴出一大段自我感觉良好的日志宣布“全部通过”。
</td>
<td>
<sub>你随口问：<code>“SSE 重启后为什么会断流？”</code></sub><br /><br />
普通对话严格只读，绝不偷改代码；收敛后你显式选择 <code>$sdd-direct</code>（小改快通道）或 <code>$sdd-plan</code>（离线可视化评审 + 审批放行），再由零 Token Python 脚本强制验鲜 SHA256、采集原子 Trace 并保护回滚。
</td>
</tr>
</table>

| 能力对比 | 纯 Vibe Coding | 纯 Prompt 模板式 SDD | **Gantry-SDD** |
| :--- | :---: | :---: | :---: |
| 默认严格只读的需求与根因探索 | 否 | 少有硬限制 | **是（对话只读硬门禁）** |
| 人类友好的可视化方案评审台 | 否 | 上千行 Markdown | **是（冻结离线 `plan-view.html`）** |
| 防陈旧验证（改码即失效） | 无 | 靠模型自觉 | **是（SHA256 代码+方案双指纹锁）** |
| 多波次安全基线与一键回滚 | 手动 Git | 少有内建 | **是（`b1..bN` + 受保护分支硬锁）** |
| 客观执行证据与外改检测 | 口头宣称 | 模型手抄日志 | **是（Hook 采集原子账本）** |
| 阶段编排与交付收据 Token 消耗 | 不适用 | 持续烧 Token | **零 Token（纯 Python 3.10+ 标准库）** |

> [!IMPORTANT]
> **核心设计原则：** 把大模型当成高推力火箭发动机，而不是自己的安检员。语义理解、架构权衡与关键拍板留给人类和大模型；状态锁、SHA256 验鲜、多波次基线回滚、真实证据采集与交付收据全部下沉为零依赖、零 LLM Token 的确定性 Python 脚本。

---

## 核心能力

<table>
<tr>
<td width="50%" valign="top">

**默认严格只读 + 双速执行通道**  
日常讨论需求、排查 Bug、方案对比期间严格只读，绝不偷改代码或触发部署。中大型需求走显式分阶段闭环（`$sdd-plan` → `$sdd-implementation` → `$sdd-verify` → `$sdd-baseline` → `$sdd-delivery`）；3 文件以内、低风险的小改动走交互确认或显式触发的 `$sdd-direct` 快通道。  
→ [工作流与阶段手册](docs/workflow.md)

</td>
<td width="50%" valign="top">

**双层 Plan + 冻结版离线可视化评审台**  
`plan-index.md` 面向人类审阅（背景、架构、波次路线、决策与风险），`plans/0N-*.md` 面向 Agent 执行。`render_plan_view.py` 一键渲染成纯离线单文件 `plan-view.html`——支持亮/暗双主题、可缩放平移与组件到文件联动下钻的 C4 架构图、带 `[NEW]/[MOD]/[DEL]` 标注的代码目录大纲与证据灯箱，**Agent 零 Token 写 HTML/CSS**。  
→ [设计哲学](docs/philosophy.md)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**零 Token 确定性工程流水线**  
纯 Python 标准库脚本接管所有机械活：自动绑定非受保护特性分支（`feat/sdd-<NNN-slug>`）；对工作区代码与 Plan 计算 SHA256 指纹，任何改动立刻令旧 `Passed` 失效；支持 `b1..bN` 多波次基线提交与安全回滚（未推自动归档备份，已推走非破坏性 `git revert`）；`delivery.md` 交付收据全自动生成。  
→ [工作流与阶段手册](docs/workflow.md)

</td>
<td width="50%" valign="top">

**仓库级原子 Trace 审计与有界查询 CLI**  
通过各 Harness 生命周期 Hook 自动采集真实文件改动、命令及退出码、子 Agent 链路与人工外改工作区水印（`external_edit`），落地至 `.sdd/.trace/`，按迭代编译为确定性 `evidence-ledger.jsonl`，并提供有界 CLI 查询（`summary` / `blame` / `timeline` / `query` / `show`），彻底杜绝“口头验证通过”。  
→ [Harness 适配与原子 Trace](docs/harnesses.md)

</td>
</tr>
</table>

---

## 系统架构

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/arch-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/arch-light.svg" />
  <img alt="Gantry-SDD v2.3 系统架构图" src="docs/assets/arch-dark.svg" width="100%" />
</picture>
</div>

| 核心层级 | 职责 | 技术实现 |
| :--- | :--- | :--- |
| **1. 人类控制面** | 只读探索、可视化方案审阅、显式拍板与纯人话阶段汇报 | `plan-index.md` + 离线 `plan-view.html` + Stage 完成输出契约 |
| **2. 确定性工程壳（0 Token）** | 机械阶段编排、SHA256 防陈旧锁、安全基线与自动交付收据 | `sdd_stage.py`、`code_snapshot.py`、`baseline.py`、`render_plan_view.py`、`check_repository.py` |
| **3. 原子 Trace 与 Git 真相源** | 防幻觉客观执行账本与跨会话仓库记忆交接 | `sdd_trace.py`（`SessionStart`/`Stop` Hook）+ `evidence-ledger.jsonl` + `.memory/` |
| **4. Agent 执行面与多端适配** | 显式调用阶段 Skills、可选 Worker/Verifier 委派与多工具接入 | `.agents/skills/sdd-*`、`$sdd-agents`、AGY/Codex/Pi 适配器、`sdd-sync` |

完整设计背景见 [设计哲学 (docs/philosophy.md)](docs/philosophy.md)，完整端到端流程图见 [工作流与阶段手册 (docs/workflow.md)](docs/workflow.md)。

---

## 快速开始

一次安装全局 `sdd-sync` 命令与全局多仓 AGY 侧栏插件（仅需 Python 3.10+ 与 Git，零第三方依赖）：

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
# 2. 收敛后显式选择执行通道：
$sdd-direct 修复 SSE 断线重连后 Last-Event-ID 过期   # 边界清晰的小改（<= 3 文件）
$sdd-plan 根据刚才的讨论创建迭代计划                   # 生成双层 Plan + 离线 plan-view.html
$sdd-plan approve 001                                  # 审批放行当前波次
$sdd-run 001                                           # 实现 -> 验证 -> 范围修复自动闭环
$sdd-baseline 001                                      # 将已验证波次锁定为基线 b1
$sdd-delivery 001                                      # 自动生成 delivery.md、提交并推送特性分支
```

> 如果你在内网或私有 Git（如 Gitea / GitLab）维护自己的镜像源，只需在个人环境配置 `$SDD_SYNC_SOURCE` 或 `~/.config/sdd-sync/config.json`，仓库本身无需写入任何私有地址。详见 [同步与私有源配置指南](docs/sync-and-upgrade.md)。

---

## 多 Harness 适配矩阵

核心规范与确定性 Python CLI 与宿主解耦，薄适配层对接各主流 Coding Agent 工具：

| 工具 / Harness | 支持程度 | 接入方式 |
| :--- | :---: | :--- |
| **Antigravity (AGY)** | 原生 Hook + Skills + 全局侧栏插件 | `.agents/hooks.json`（`SessionStart`/`Stop` 校验与 Trace）+ `.agents/skills/` + 全局单例多仓 MCP App 侧栏控制面（`~/.gemini/config/plugins/gantry-sdd/`，经 `sdd-sync --install-global` 或 `--install-agy-plugin` 安装，零运行依赖） |
| **Codex CLI** | 原生 Hook + Skills | `.codex/hooks.json` + `.codex/config.toml` + `agents/openai.yaml`（禁止隐式触发） |
| **Pi Coding Agent** | 原生扩展 + Skills | `.pi/extensions/sdd-checks.ts`（`agent_settled` 检查与 Trace）+ `/skill:sdd-*` |
| **GitHub Copilot** | 仓库级指令 | `.github/copilot-instructions.md` + 通用 Python CLI |
| **Claude Code / Cursor 等** | 通用核心兼容 | 读取 `AGENTS.md` 与 `.agents/skills/`，直接调用 `sdd_stage.py` / `baseline.py` / `sdd_trace.py` |

<details>
<summary><strong>展开查看核心确定性 CLI 与原子 Trace 查询命令</strong></summary>

<br />

```bash
# 零 Token 确定性阶段流水线与机械操作
python .agents/scripts/sdd_stage.py status --json
python .agents/scripts/sdd_stage.py plan-init 001-feature --json
python .agents/scripts/sdd_stage.py plan-render 001
python .agents/scripts/sdd_stage.py plan-open 001
python .agents/scripts/sdd_stage.py plan-approve 001 --all --json
python .agents/scripts/sdd_stage.py verify-prep 001
python .agents/scripts/sdd_stage.py verify-finalize 001 --result Passed --execution Complete
python .agents/scripts/sdd_stage.py deliver-prep 001
python .agents/scripts/sdd_stage.py deliver-exec 001 --files src/app.py --push --json

# 有界原子 Trace 查询（禁止直接将原始 .sdd/.trace/ JSONL 灌入上下文）
python .agents/scripts/sdd_trace.py summary 001
python .agents/scripts/sdd_trace.py blame path/to/file.py --iteration 001
python .agents/scripts/sdd_trace.py timeline 001 --kind cmd --limit 20
```

</details>

---

## 完整文档

全部设计哲学、阶段规范、Harness 适配与同步升级指南均位于 [`docs/`](docs/)：

| 文档 | 内容说明 |
| :--- | :--- |
| **[设计哲学 (docs/philosophy.md)](docs/philosophy.md)** | 为什么要造 Gantry-SDD、控制面/执行面解耦、零 Token 确定性工程与防幻觉 Trace 原理 |
| **[工作流与阶段手册 (docs/workflow.md)](docs/workflow.md)** | 端到端总流程图、完整阶段边界、多基线回滚、`$sdd-direct`、`$sdd-run`、`$sdd-agents` 与 `$sdd-root` |
| **[Harness 适配与原子 Trace (docs/harnesses.md)](docs/harnesses.md)** | AGY / Codex / Pi / Copilot Hook 机制、`sdd_trace.py` 有界查询 CLI 与 `plan-view.html` 渲染说明 |
| **[一键同步、升级与私有源配置 (docs/sync-and-upgrade.md)](docs/sync-and-upgrade.md)** | `sdd-sync` 安装、升级保护、过期文件清理，以及通过环境变量/配置文件切割私有源的最佳实践 |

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

采用 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) 协议（源码可用：对除 Anthropic, PBC 及其关联方、爬虫与训练管线外的所有人提供 MIT 风格许可）。
