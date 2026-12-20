import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
  // Notification and atomic trace only: never start a stage, agent, Goal, or continuation.
  pi.on("agent_settled", async (event, ctx) => {
    try {
      const root = await pi.exec("git", ["rev-parse", "--show-toplevel"], {
        cwd: ctx.cwd, timeout: 5000,
      });
      if (root.code !== 0) throw new Error(root.stderr || "Cannot locate repository");
      const repoRoot = root.stdout.trim();
      const py = process.platform === "win32" ? "python" : "python3";

      const result = await pi.exec(py, [
        join(repoRoot, ".agents/scripts/check_repository.py"),
      ], { cwd: repoRoot, timeout: 30000 });
      const message = (result.stdout + result.stderr).trim();
      if (result.code !== 0 || message) {
        const text = message || `SDD checks exited with ${result.code}`;
        if (ctx.hasUI) ctx.ui.notify(text, "warning");
        else console.error(text);
      }

      // V1 repo-local atomic trace harvest (fail-open, never interrupts user turn).
      try {
        const traceArgs = [join(repoRoot, ".agents/scripts/sdd_trace.py"), "--pi-stop"];
        const evAny = (event || {}) as Record<string, unknown>;
        const ctxAny = (ctx || {}) as Record<string, unknown>;
        const sid = evAny.sessionId ?? ctxAny.sessionId;
        const tpath = evAny.transcriptPath ?? ctxAny.transcriptPath;
        if (typeof sid === "string" && sid) traceArgs.push("--session-id", sid);
        if (typeof tpath === "string" && tpath) traceArgs.push("--transcript-path", tpath);
        await pi.exec(py, traceArgs, { cwd: repoRoot, timeout: 15000 });
      } catch {
        // Fail open: trace harvest errors must never pollute agent_settled notices.
      }
    } catch (error) {
      const text = `SDD checks could not run: ${String(error)}`;
      if (ctx.hasUI) ctx.ui.notify(text, "warning");
      else console.error(text);
    }
  });
}
