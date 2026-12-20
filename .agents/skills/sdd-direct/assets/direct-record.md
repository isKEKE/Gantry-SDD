# Direct Change Record — <short title>

> Language: Keep headings, field labels, status enums, file paths, symbols, commands, and standard technical terms in English. Fill Problem & Change, file descriptions, and risk notes in concise **Simplified Chinese**, unless the user explicitly requests another language.

## 1. Metadata

- Record ID: `<YYYY-MM-DD-short-slug>`
- Date: `<YYYY-MM-DD>`
- Authorization: `<Explicit $sdd-direct | User confirmed via interactive prompt>`
- Branch: `<current-branch>`
- Base HEAD: `<short-sha or UNBORN>`
- Commit status: `<Uncommitted | commit-sha>`
- External / deployment impact: `None | <target host/service and whether live state drifted from Git HEAD>`

## 2. Problem & Change

- **Problem / Trigger**: `<1-2 concise Chinese sentences: symptom, root cause, or request context>`
- **Actual Change**: `<1-2 concise Chinese sentences: exact fix or adjustment applied>`
- **Out of Scope**: `<concise Chinese exclusions or None>`

## 3. Changed Files

| Op | File | Summary |
|---|---|---|
| MOD | `path/to/file` | `<one-sentence Chinese summary>` |

## 4. Verification Evidence

- Scope note: `Direct check only — not formal $sdd-verify`
- Commands & results:
  - `<command>` -> `<actual pass/fail result and key output>`
- Unverified / manual checks: `None | <remaining verification gap>`

## 5. Risks & Follow-ups

- Risks: `None | <concise Chinese risk and mitigation>`
- Follow-ups: `None | <e.g., pending commit/push, branch cleanup, or upgrade to $sdd-plan>`
