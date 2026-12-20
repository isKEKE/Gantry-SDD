# Gantry-SDD Design Philosophy

Gantry-SDD was built from a practical frustration with both extremes of AI-assisted software engineering:

- **Unstructured vibe coding** breaks down as soon as a repository outgrows one session. Casual questions accidentally trigger edits, parallel refactors step on each other, and agents report "everything works" after editing files they never re-tested.
- **Pure-prompt SDD frameworks** try to fix chaos with Markdown essays and checklists. In practice, they burn tens of thousands of tokens asking an LLM to copy file trees, maintain status headers, and summarize command logs—while still relying on model obedience rather than verifiable engineering invariants.

Gantry-SDD treats the coding agent as a **high-thrust, non-deterministic engine** and builds a **rigid external engineering gantry** around the repository.

---

## 1. The Gantry Principle: Separate Semantics from Mechanics

LLMs excel at ambiguous, semantic work: exploring an unfamiliar codebase, diagnosing root causes, comparing architecture trade-offs, writing idiomatic code, and judging whether an implementation satisfies a requirement's intent.

LLMs are notoriously unreliable—and expensive—at mechanical bookkeeping: computing whether code changed since the last test run, preserving unrelated working-tree edits, formatting commit trailers, verifying branch protection, or faithfully remembering which commands actually exited `0`.

Gantry-SDD draws a hard boundary between three planes:

1. **Human Control Plane**: Exploration, architectural review, open-decision approval, risk acceptance, and plain-language defect/status recaps.
2. **Deterministic Engineering Shell (0 LLM Tokens)**: Pure Python stdlib scripts (`sdd_stage.py`, `code_snapshot.py`, `baseline.py`, `sdd_trace.py`, `render_plan_view.py`, `sdd_sync.py`) that enforce branch guards, SHA256 freshness, safe rollback, atomic evidence harvesting, and zero-token `delivery.md` generation.
3. **Agent Execution Plane**: Explicit, scoped skills (`.agents/skills/sdd-*`) and concrete execution specs (`plans/0N-*.md`) that tell the agent *what* to implement or verify without letting it invent process rules on the fly.

---

## 2. Read-Only by Default: Decouple Thinking from Mutation

One of the highest-leverage safety rules in Gantry-SDD is that **ordinary conversation is strictly read-only**.

When you ask "Why does SSE reconnect drop events?" or "Compare Redis vs SQLite for this queue," the agent may read files, run read-only diagnostics, and map out options—but it will **never** mutate code, run deployments, or scaffold SDD artifacts until you explicitly cross a boundary:

- **`$sdd-direct`** for small, bounded, low-risk fixes (`<= 3` files, no schema/contract/dependency changes), either invoked directly or confirmed through an explicit interactive proposal disclosing files, branch, and commit impact.
- **`$sdd-plan`** for non-trivial changes that deserve architectural alignment before a single line of code is written.

This eliminates the "I only asked a question and the agent rewrote four files" failure mode without turning trivial one-line fixes into bureaucracy.

---

## 3. Two-Layer Plans & Frozen Visual Review

Humans and coding agents need fundamentally different documents:

- Humans need **structural comprehension in 2 minutes**: What is the problem? What are the boundaries? How do components interact? Which files are added/modified/deleted? Which decisions need my sign-off?
- Agents need **unambiguous execution contracts**: exact file paths, target symbols, requirement-to-task-to-check mappings (`R -> T -> V`), and strict scope boundaries.

Putting both audiences into one giant Markdown wall fails everyone. Gantry-SDD splits every Iteration into:

- **`plan-index.md` (Human Review Brief)**: Narrative, C4 system architecture diagram (`subgraph` boundaries and protocols), wave roadmap, annotated change tree, open decisions, risks, and plain-language verification criteria.
- **`plans/0N-*.md` (Agent Execution Spec)**: Component architecture with `%% map:` links to real files, symbol-level change intent, task checklists, and verification matrix.

Crucially, the HTML review workbench (`plan-view-template.html`) is **frozen**. `render_plan_view.py` parses the Markdown (or structured JSON) into an offline, single-file Light/Dark interactive dashboard (`plan-view.html`) with pan/zoom architecture diagrams, component-to-file hover drill-down, IDE file-tree outlines, and evidence previews. **The agent never burns tokens designing or regenerating HTML/CSS**, and Markdown remains the single source of truth.

---

## 4. Trust Cryptographic & Atomic Evidence, Not Self-Reports

Two subtle failure modes plague autonomous coding loops:

1. **Stale green checks**: Tests pass, then the agent makes "one tiny cleanup edit" and declares victory without re-verifying.
2. **Evidence hallucination & blind spots**: Under long context or compaction, agents forget failed commands, omit manual workspace edits made by the human, or summarize checks loosely.

Gantry-SDD counters both mechanically:

- **Code & Plan SHA256 Freshness (`code_snapshot.py`)**: `verify-prep` hashes `HEAD`, all tracked and non-ignored untracked working files (excluding SDD reports and `.memory/`), and the active Plan files. `verify-finalize`, `baseline.py`, and `deliver-prep` all re-verify the fingerprint. Touching a single source byte invalidates any prior `Passed` verdict automatically.
- **Repo-Local Atomic Trace Layer (`sdd_trace.py`)**: Harness hooks (`SessionStart` / `Stop` / `agent_settled`) passively harvest real file mutations, command exit codes, sub-agent links, compaction checkpoints, and out-of-band human edits (via working-tree watermarks) into gitignored `.sdd/.trace/`, redacting credentials while preserving real paths. Compiling `.sdd/<NNN>/evidence-ledger.jsonl` gives both humans and fresh-context verifiers an objective, bounded audit trail (`summary`, `blame`, `timeline`, `query`, `show`) without dumping raw transcripts into the context window.

---

## 5. Multi-Baseline Feature Branches & Non-Destructive Rollback

Large features rarely land cleanly in one shot. Forcing an entire multi-wave project into one uncheckpointed working tree makes iteration stressful and rollback risky.

Gantry-SDD binds every Iteration to a dedicated non-protected feature branch (`feat/sdd-<NNN-short-title>`) and introduces **`$sdd-baseline`**:

- Once Wave 1 (`P01`) passes fresh verification, `$sdd-baseline` creates a verified checkpoint commit (`b1`) with structured Git trailers and locks `P01` as `Baselined (b1)` in `baselines.md`—while keeping the Iteration open.
- `$sdd-plan` can then append Wave 2 (`P02`) without forcing humans to re-review locked Wave 1 work.
- If Wave 2 drifts or fails, `baseline.py rollback <NNN> --to b1` backs up any discarded diff under `.git/sdd-backups/`, archives unpushed local HEADs under `refs/sdd-archive/...` before resetting, and automatically switches to non-destructive `git revert` if commits were already pushed. Protected branches (`main`, `master`, `develop`, `release*`, `production`) are unconditionally blocked.

---

## 6. Explicit Invocation & Human Control Plane Output

Gantry-SDD never guesses when to advance stages. Approving a plan does not secretly start coding; passing tests does not secretly commit or push. Every stage skill disables implicit model invocation (`disable-model-invocation: true` / `allow_implicit_invocation: false`).

When you *do* want continuous hands-off convergence inside an approved wave, you explicitly opt in via `$sdd-run <NNN>` (Implementation -> Verify -> in-scope repair -> Verify), and optionally pair `$sdd-agents` when you want isolated `Worker` / fresh-context `Verifier` sub-agents.

Equally important is **conversational ergonomics**:

- During **exploration, requirement discovery, and debugging**, explanations stay deep and thorough so the human builds a real mental model.
- On **SDD stage completions**, chat output stays strictly on the Human Control Plane: 1-sentence outcome, any real defects/unverified checks/decisions explained in plain language, and the concrete next action—never walls of SHA hashes, raw file dumps, or bookkeeping receipts.

---

## 7. Bounded Shared Memory & Downstream Isolation

Cross-session continuity lives in exactly two small, tracked Markdown files:

- `.memory/context.md` — bounded rolling handoff state (strictly capped at 8 recent activity entries; resolved blockers deleted immediately).
- `.memory/project-map.md` — current factual tech stack and directory map (never planned or speculative files).

Clean `.template` files live inside `.agents/skills/sdd-memory/assets/`. When `sdd-sync` installs or upgrades Gantry-SDD in downstream repositories, it updates only framework files—never overwriting target `.memory/`, `.sdd/` history, custom skills, or customized `AGENTS.md` files.
