# Goal Execution Across Harnesses

Read this reference when an SDD request is running under an active native Goal.
The repository defines scope, authority, stage results, and evidence; the
harness owns Goal persistence, continuation, limits, and lifecycle APIs.

## Choose the completion boundary

| Explicit request | Goal boundary |
|---|---|
| `/goal $sdd-implementation 001` | Implementation acceptance and backfill; no automatic Verify |
| `/goal $sdd-verify 001` | Complete the authorized verification and record its truthful conclusion; no repair |
| `/goal $sdd-run 001` | Current Iteration verification Passed after any authorized repair loops |

The active Goal's full objective remains authoritative. If the actual objective
includes additional work beyond the invoked skill, do not silently narrow it
to a row in this table or mark it complete at a local boundary. Clarify any
conflict in authority before attempting work beyond the authorized SDD scope.

A standalone Verify can finish with Failed: its objective was to determine and
record the result. The same Failed result inside a run is an intermediate
finding and must not complete the run's Goal. Stopping or needing Human input
is not success for a Goal whose objective requires Passed.

## Use the host's actual capabilities

- Reuse the current Goal; never start or replace one merely because a stage
  was invoked. Create a Goal only when explicitly requested and when a native
  creation interface is actually available. Do not invent tool names or claim
  a Goal is active based on objective text alone.
- For Codex, use the provided native Goal tools and their current contracts.
  Completion requires evidence for the whole objective. Pause/resume, blocker
  audit rules, and limits remain subject to the host and user instructions.
- For Pi with `@narumitw/pi-goal`, the user can start `/goal` with a short
  objective naming the skill, such as
  `/goal Run Iteration 001 using the sdd-run skill`.
  Read the discovered `SKILL.md` before executing it; `$skill` inside objective
  text is not Pi's documented forced skill-loading command. Pi documents
  `/skill:sdd-run 001` for standalone explicit skill loading; nesting that
  command inside `/goal` is not assumed to expand it.
- With an active Pi Goal, use the actually exposed completion/wait/blocker
  tools and exact current Goal ID. Printing a completion sentence does not
  change Goal state. A sibling-extension managed-run RPC exists in pi-goal,
  but this starter does not install a bridge or enable that default-off API.
- A harness without Goal support can still execute `sdd-run` in the foreground.
  At an interruption, save evidence and the next step; require an explicit
  follow-up to resume rather than claiming automatic background continuation.

## Return, wait, and stop truthfully

Subordinate stages return to `sdd-run` without completing its Goal. At the run
boundary, first reconcile actual changes, Task backfill, the current Verify
conclusion, and remaining requirements with the full Goal objective.

When Human input or an external condition is necessary, save progress and ask
for the specific missing decision through the available interaction surface.
Use a native wait/suspension mechanism only when its preconditions are met.
For example, pi-goal's `goal_wait` requires an arranged external wake source;
ordinary clarification is not sufficient for `goal_blocked`, which has its own
repeated-impasse audit. Do not manufacture retries to satisfy a blocker count,
pause a Goal without user authority, or claim success to stop continuation.
If the host cannot represent a needed wait using the available authorized
interfaces, explain that limitation and request the user's pause/clear action;
do not report the Goal as stopped while it remains active.

Preserve configured limits across stage transitions and repair attempts. Token
exhaustion, usage limits, or stopped dispatch are operational outcomes, not
evidence of product failure or verification success. Do not reset limits,
change providers, or start replacement Goals to evade them.

On a harness/session handoff, stop the old writer and explicitly invoke the
intended stage or run in the new session. Reconstruct progress from repository
artifacts and current state; native Goal IDs, counters, and histories are not
portable. Never run two writers against the same Iteration concurrently.

## Sources

- [Codex Goals](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex)
- [Pi Skills](https://pi.dev/docs/latest/skills)
- [pi-goal commands, lifecycle tools, and managed-run RPC](https://pi.dev/packages/@narumitw/pi-goal)
