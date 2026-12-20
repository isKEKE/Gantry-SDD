# Direct Change Record — Replace README ASCII Diagrams with Mermaid

> Language: Keep headings, field labels, status enums, file paths, symbols, commands, and standard technical terms in English. Fill Problem & Change, file descriptions, and risk notes in concise **Simplified Chinese**, unless the user explicitly requests another language.

## 1. Metadata

- Record ID: `2026-12-20-readme-mermaid-diagram`
- Date: `2026-12-20`
- Authorization: `User confirmed via interactive prompt`
- Branch: `main`
- Base HEAD: `4c49b0f`
- Commit status: `Committed on main`
- External / deployment impact: `None`

## 2. Problem & Change

- **Problem / Trigger**: `README.zh-CN.md` 与 `README.md` 顶部使用 `text` 代码块加 Unicode 字符画绘制三层架构图，在 GitHub 网页端因中英文等宽字体比例不一致导致边框和箭头严重错位、视觉简陋。
- **Actual Change**: 将两份 README 中的 ASCII 字符框统一替换为 GitHub 原生 `mermaid` `flowchart LR` 三层架构流程图（人类控制面 ↔ 确定性工程壳 ↔ Agent 执行面），保留完整双向语义流向且不硬编码亮/暗色值，自动适配 GitHub 双主题。
- **Out of Scope**: 未改动其他文档（`docs/` 下无字符画架构图）、未执行 Git 提交/推送，亦未修改 GitHub 远端仓库 About 描述。

## 3. Changed Files

| Op | File | Summary |
|---|---|---|
| MOD | `README.zh-CN.md` | 将三层架构 ASCII 字符画替换为原生中文 Mermaid `flowchart LR` 架构图。 |
| MOD | `README.md` | 将三层架构 ASCII 字符画替换为原生英文 Mermaid `flowchart LR` 架构图。 |

## 4. Verification Evidence

- Scope note: `Direct check only — not formal $sdd-verify`
- Commands & results:
  - `python .agents/scripts/check_repository.py` -> Passed (exit code 0, zero errors/warnings).
  - `git diff --stat README.md README.zh-CN.md` -> Verified 2 files changed (`54 insertions(+), 16 deletions(-)`).
- Unverified / manual checks: GitHub 网页端实际 Mermaid 亮/暗双主题渲染效果需推送后在 GitHub 页面目视确认。

## 5. Risks & Follow-ups

- Risks: `None`（仅文档 Mermaid 语法替换；GitHub 亮/暗双主题渲染效果在推送后目视确认）。
- Follow-ups: 推送至 GitHub 后检查 README 渲染效果，并在 GitHub 仓库页面补充 About 简介。
