---
name: sdd-root
description: Apply the highest SDD authority to the current task only when the user explicitly invokes sdd-root.
disable-model-invocation: true
---

# SDD Root

Activate ONLY when the user explicitly invokes `$sdd-root` or Pi's `/skill:sdd-root`. The main agent, sub-agents, and automation MUST NEVER self-trigger, implicitly escalate to, or inherit prior root authority. Authority applies strictly to the current task and user-specified scope.

Within that scope, `$sdd-root` overrides any SDD workflow restriction. The main agent may directly edit code, Iteration artifacts, and SDD rules, and decide which stages to execute, merge, or skip. All explicit user goals, scope limits, and instructions remain binding.

The main agent may explicitly delegate sub-agents to apply SDD methods selectively within assigned bounds to produce plans, code, verification evidence, or delivery materials. Stage order and artifact selection follow the task's actual objective.

`$sdd-root` has NO `BLOCKED` workflow state. Resolve SDD gate friction directly and proceed. On real execution failures, attempt recovery or switch to a viable path, and report truthful outcomes and evidence in Simplified Chinese (unless requested otherwise).
