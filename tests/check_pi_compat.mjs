// Optional integration check using an already installed Pi SDK; no model calls.
// node tests/check_pi_compat.mjs /path/to/pi-coding-agent
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const repo = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const sdk = process.argv[2];
if (!sdk) throw new Error("Pass the path to an already installed pi-coding-agent package");
const { loadSkillsFromDir, formatSkillsForPrompt } = await import(pathToFileURL(join(sdk, "dist/core/skills.js")));
const { loadExtensions } = await import(pathToFileURL(join(sdk, "dist/core/extensions/loader.js")));
const loaded = loadSkillsFromDir({ dir: join(repo, ".agents/skills"), source: "project" });
assert.deepEqual(loaded.diagnostics, []);
assert.equal(loaded.skills.length, 10);
assert.ok(loaded.skills.some((skill) => skill.name === "sdd-root"));
assert.ok(loaded.skills.some((skill) => skill.name === "sdd-baseline"));
assert.ok(loaded.skills.some((skill) => skill.name === "sdd-direct"));
assert.equal(formatSkillsForPrompt(loaded.skills), "");
for (const skill of loaded.skills) {
  assert.equal(skill.disableModelInvocation, true, skill.name);
  assert.match(readFileSync(skill.filePath, "utf8"), new RegExp(`name: ${skill.name}`));
  assert.match(readFileSync(join(dirname(skill.filePath), "agents/openai.yaml"), "utf8"),
    /allow_implicit_invocation: false/);
}

const temp = mkdtempSync(join(tmpdir(), "sdd pi checks "));
assert.equal(dirname(resolve(temp)), resolve(tmpdir()));
try {
  cpSync(join(repo, ".codex/hooks"), join(temp, ".codex/hooks"), { recursive: true });
  cpSync(join(repo, ".agents/scripts"), join(temp, ".agents/scripts"), { recursive: true });
  mkdirSync(join(temp, "src"));
  execFileSync("git", ["init", "-q"], { cwd: temp });
  const extensionPath = join(repo, ".pi/extensions/sdd-checks.ts");
  const result = await loadExtensions([extensionPath], join(temp, "src"));
  assert.deepEqual(result.errors, []);
  assert.equal(result.extensions.length, 1);
  const extension = result.extensions[0];
  assert.deepEqual([...extension.handlers.keys()], ["agent_settled"]);
  assert.equal(extension.commands.size, 0);
  assert.equal(extension.tools.size, 0);
  const handler = extension.handlers.get("agent_settled")[0];
  const notices = [];
  const ctx = { cwd: join(temp, "src"), hasUI: true, ui: { notify: (...args) => notices.push(args) } };
  await handler({ type: "agent_settled" }, ctx);
  assert.deepEqual(notices, []);
  mkdirSync(join(temp, ".sdd/not-an-iteration"), { recursive: true });
  await handler({ type: "agent_settled" }, ctx);
  assert.equal(notices.length, 1);
  assert.match(notices[0][0], /invalid Iteration name/);
  assert.equal(notices[0][1], "warning");
  writeFileSync(join(temp, "business.py"), "pass\n");
  rmSync(join(temp, ".sdd/not-an-iteration"), { recursive: true });
  await handler({ type: "agent_settled" }, ctx);
  assert.match(notices[1][0], /business.py/);
  console.log(`Pi SDK: all ${loaded.skills.length} skills explicit-only; extension loaded; clean/error/warning paths passed from a nested directory.`);
} finally {
  rmSync(temp, { recursive: true, force: true });
}
