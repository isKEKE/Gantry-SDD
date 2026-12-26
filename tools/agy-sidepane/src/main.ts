import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";
import {
  basenameOfPath,
  buildCompactFileTree,
  collectTreeDirKeys,
  getLiveStageId,
  normalizeComparePath,
  renderApp,
  type RepoCatalogItem,
  type StageStep,
  type StatusPayload,
  type UiState,
} from "./views";

const POLL_MS = 2500;

const state: UiState = {
  data: null,
  loading: true,
  busyAction: null,
  toast: null,
  switcherOpen: false,
  switcherFilter: "",
  forceIdleCreate: false,
  slugInput: "",
  launchTarget: "new",
  useSubagents: false,
  selectedWaves: {},
  selectedFiles: {},
  collapsedDirs: {},
  openAccordions: {},
  confirmRollback: false,
  canSendMessage: false,
  selectedIterationId: null,
  inspectStage: null,
  selectedRepoPath: null,
  repoPinnedByUser: false,
  repoPickerOpen: false,
  repoPickerFilter: "",
  manualRepoInput: "",
  repoCatalog: [],
  activeHookRepoPath: "",
  boundViaChatTool: false,
  dismissedHintForRepo: null,
  pendingChatDispatch: null,
};

let appInstance: App | null = null;
let pollTimer: number | null = null;
let inFlightStatus = false;

function rootEl(): HTMLElement {
  return document.getElementById("app")!;
}

function render(): void {
  const activeEl = document.activeElement as HTMLInputElement | null;
  const focusKey = activeEl?.dataset?.input || "";
  const selStart = activeEl?.selectionStart ?? null;
  const selEnd = activeEl?.selectionEnd ?? null;

  rootEl().innerHTML = renderApp(state);

  if (focusKey) {
    const restored = rootEl().querySelector<HTMLInputElement>(`[data-input="${focusKey}"]`);
    if (restored) {
      restored.focus();
      if (selStart !== null && selEnd !== null) {
        restored.setSelectionRange(selStart, selEnd);
      }
    }
  }
}

function showToast(tone: "ok" | "err" | "info", text: string): void {
  state.toast = { tone, text };
  render();
}

function sameRepo(a: string | null | undefined, b: string | null | undefined): boolean {
  const ka = normalizeComparePath(a);
  const kb = normalizeComparePath(b);
  return Boolean(ka && kb && ka === kb);
}

function isUserInteracting(): boolean {
  return Boolean(
    state.busyAction ||
    state.slugInput.trim() ||
    state.repoPickerOpen ||
    state.switcherOpen ||
    state.pendingChatDispatch
  );
}

function resetIterationSelections(): void {
  state.selectedIterationId = null;
  state.selectedWaves = {};
  state.selectedFiles = {};
  state.collapsedDirs = {};
  state.confirmRollback = false;
  state.inspectStage = null;
  state.forceIdleCreate = false;
  state.pendingChatDispatch = null;
}

function syncSelectionsFromPayload(payload: StatusPayload): void {
  const binding = payload.workspace_binding;
  if (binding?.active_hook_repo) {
    state.activeHookRepoPath = binding.active_hook_repo;
  }
  if (!state.selectedRepoPath && payload.repo?.root) {
    state.selectedRepoPath = payload.repo.root;
  }
  const active = payload.active_iteration;
  if (!active) return;
  for (const w of active.waves) {
    if (state.selectedWaves[w.plan_id] === undefined) {
      state.selectedWaves[w.plan_id] = true;
    }
  }
  for (const f of active.files) {
    if (state.selectedFiles[f.path] === undefined) {
      state.selectedFiles[f.path] = f.default_selected;
    }
  }
}

function extractStructured<T = Record<string, unknown>>(result: unknown): T | null {
  if (!result || typeof result !== "object") return null;
  const r = result as { structuredContent?: unknown; content?: Array<{ type?: string; text?: string }> };
  if (r.structuredContent && typeof r.structuredContent === "object") {
    return r.structuredContent as T;
  }
  const firstText = r.content?.find((c) => c.type === "text" && typeof c.text === "string")?.text;
  if (firstText) {
    try {
      return JSON.parse(firstText) as T;
    } catch {
      return null;
    }
  }
  return null;
}

export async function callWithRepo(
  name: string,
  args: Record<string, unknown> = {},
  includeRepo = true
): Promise<unknown> {
  if (!appInstance) {
    throw new Error("MCP host not connected");
  }
  const merged: Record<string, unknown> = { ...args };
  if (includeRepo && !merged.repo) {
    const target = state.selectedRepoPath || state.data?.repo?.root || "";
    if (target) {
      merged.repo = target;
    }
  }
  return appInstance.callServerTool({ name, arguments: merged });
}

export async function loadRepoCatalog(): Promise<void> {
  if (!appInstance) return;
  try {
    const res = await appInstance.callServerTool({ name: "sdd_list_repos", arguments: {} });
    const parsed = extractStructured<{
      ok?: boolean;
      active_hook_repo?: string;
      repos?: RepoCatalogItem[];
    }>(res);
    if (parsed?.ok && Array.isArray(parsed.repos)) {
      state.repoCatalog = parsed.repos;
      if (parsed.active_hook_repo) {
        state.activeHookRepoPath = parsed.active_hook_repo;
      }
      render();
    }
  } catch {
    // Catalog load is best-effort
  }
}

export async function switchRepo(repoPath: string, pinned: boolean): Promise<void> {
  const clean = repoPath.trim();
  if (!clean) return;
  state.selectedRepoPath = clean;
  state.repoPinnedByUser = pinned;
  state.repoPickerOpen = false;
  state.switcherOpen = false;
  state.manualRepoInput = "";
  state.dismissedHintForRepo = null;
  resetIterationSelections();
  if (!appInstance) {
    showToast("info", `Switched repo (preview): ${basenameOfPath(clean)}`);
    return;
  }
  await refreshState(false);
}

export async function refreshState(silent = false): Promise<void> {
  if (!appInstance || inFlightStatus) return;
  inFlightStatus = true;
  if (!silent) {
    state.loading = true;
    render();
  }
  try {
    const args: Record<string, unknown> = {};
    if (state.selectedIterationId) {
      args.iteration = state.selectedIterationId;
    }
    const passExplicitRepo = Boolean(state.selectedRepoPath && (state.repoPinnedByUser || isUserInteracting()));
    if (passExplicitRepo && state.selectedRepoPath) {
      args.repo = state.selectedRepoPath;
    }
    const res = await appInstance.callServerTool({ name: "sdd_status", arguments: args });
    const parsed = extractStructured<StatusPayload & { ok?: boolean; error?: string }>(res);
    if (parsed && parsed.schema_version) {
      const prevRoot = state.data?.repo?.root || "";
      const nextRoot = parsed.repo?.root || "";
      const hookRepo = parsed.workspace_binding?.active_hook_repo || "";

      if (hookRepo) {
        state.activeHookRepoPath = hookRepo;
      }

      // If repo auto-switched while not pinned, clear stale per-repo iteration/file selections
      if (prevRoot && nextRoot && !sameRepo(prevRoot, nextRoot)) {
        resetIterationSelections();
      }
      state.data = parsed;
      if (!state.repoPinnedByUser && nextRoot) {
        state.selectedRepoPath = nextRoot;
      }
      syncSelectionsFromPayload(parsed);
    } else if (!silent) {
      showToast("err", parsed?.error || "Failed to read SDD status");
    }
  } catch (err) {
    if (!silent) {
      showToast("err", err instanceof Error ? err.message : String(err));
    }
  } finally {
    inFlightStatus = false;
    state.loading = false;
    render();
  }
}

async function sendPromptToChat(text: string, targetNew: boolean): Promise<void> {
  if (!appInstance || !state.canSendMessage) {
    showToast("info", `Run in chat: ${text}`);
    return;
  }
  const params: Record<string, unknown> = {
    role: "user",
    content: [{ type: "text", text }],
  };
  if (targetNew) {
    params._meta = {
      "com.google.antigravity/message": { target: "new" },
    };
  }
  const res = await appInstance.sendMessage(params as Parameters<App["sendMessage"]>[0]);
  if ((res as { isError?: boolean })?.isError) {
    showToast("err", "Host declined sending message to chat.");
  } else {
    showToast("ok", targetNew ? `Launched new session: ${text}` : `Sent to chat: ${text}`);
  }
}

export async function requestSendPrompt(text: string, targetNew: boolean): Promise<void> {
  const data = state.data;
  const binding = data?.workspace_binding;
  const targetRepoPath = data?.repo?.root || state.selectedRepoPath || "";
  const targetRepoName = data?.repo?.name || basenameOfPath(targetRepoPath) || "current repo";
  const activeHookPath = state.activeHookRepoPath || binding?.active_hook_repo || "";
  const activeHookName = basenameOfPath(activeHookPath);

  const mismatchWithHook = Boolean(activeHookPath && targetRepoPath && !sameRepo(activeHookPath, targetRepoPath));
  const trustedSources = new Set(["explicit_arg", "host_context", "cli_fallback"]);
  const unverifiedSource = Boolean(
    binding && !trustedSources.has(binding.source) && !state.boundViaChatTool
  );

  let reason = "";
  if (mismatchWithHook) {
    reason = `Panel is viewing "${targetRepoName}", while your active chat is in "${activeHookName}". Confirm before dispatching to avoid cross-repo split-brain.`;
  } else if (state.repoPinnedByUser && !binding?.matches_active_hook) {
    reason = `Panel is manually pinned to "${targetRepoName}" and the active chat workspace is unverified. Confirm before sending.`;
  } else if (unverifiedSource) {
    reason = `Panel opened without an explicit chat workspace binding (${binding?.source || "fallback"}). Confirm your active chat is in "${targetRepoName}" before sending.`;
  }

  if (reason) {
    state.pendingChatDispatch = {
      text,
      targetNew,
      targetRepoName,
      targetRepoPath,
      activeHookRepoName: activeHookName,
      reason,
    };
    render();
    return;
  }

  await sendPromptToChat(text, targetNew);
}

export async function openFileInPane(relPath: string): Promise<void> {
  if (!appInstance || !state.data?.repo?.root) return;
  const root = state.data.repo.root.replace(/\\/g, "/").replace(/\/+$/, "");
  const cleanRel = relPath.replace(/\\/g, "/").replace(/^\/+/, "");
  const uri = root.startsWith("/") ? `file://${root}/${cleanRel}` : `file:///${root}/${cleanRel}`;
  try {
    const schema = { parse: (v: unknown) => v as { isError?: boolean } };
    const result = await appInstance.request(
      {
        method: "com.google.antigravity/toggle-aux-pane",
        params: { tabType: "fileView", uri },
      } as never,
      schema as never
    );
    if ((result as { isError?: boolean })?.isError) {
      showToast("info", `File: ${relPath}`);
    }
  } catch {
    showToast("info", `File: ${relPath}`);
  }
}

function getSelectedWaveIds(): { ids: string[]; all: boolean } {
  const active = state.data?.active_iteration;
  if (!active) return { ids: [], all: true };
  const unlocked = active.waves.filter((w) => !w.locked);
  const ids = unlocked.filter((w) => state.selectedWaves[w.plan_id] !== false).map((w) => w.plan_id);
  return { ids, all: unlocked.length > 0 && ids.length === unlocked.length };
}

function getSelectedFilePaths(): string[] {
  const active = state.data?.active_iteration;
  if (!active) return [];
  return active.files
    .filter((f) => (state.selectedFiles[f.path] !== undefined ? state.selectedFiles[f.path] : f.default_selected))
    .map((f) => f.path);
}

export async function dispatchAction(action: string, el: HTMLElement): Promise<void> {
  if (action === "dismiss-toast") {
    state.toast = null;
    render();
    return;
  }

  if (action === "toggle-repo-picker") {
    state.repoPickerOpen = !state.repoPickerOpen;
    if (state.repoPickerOpen) {
      state.switcherOpen = false;
      state.confirmRollback = false;
      render();
      void loadRepoCatalog();
    } else {
      render();
    }
    return;
  }

  if (action === "select-repo") {
    const target = el.dataset.repo || "";
    if (target) {
      const isActiveHook = sameRepo(target, state.activeHookRepoPath);
      await switchRepo(target, !isActiveHook);
    }
    return;
  }

  if (action === "open-manual-repo") {
    const target = state.manualRepoInput.trim();
    if (target) {
      const isActiveHook = sameRepo(target, state.activeHookRepoPath);
      await switchRepo(target, !isActiveHook);
    }
    return;
  }

  if (action === "follow-active-repo") {
    const activeHook = state.activeHookRepoPath || state.data?.workspace_binding?.active_hook_repo || "";
    state.pendingChatDispatch = null;
    state.dismissedHintForRepo = null;
    if (activeHook) {
      await switchRepo(activeHook, false);
    } else {
      state.repoPinnedByUser = false;
      state.selectedRepoPath = null;
      await refreshState(false);
    }
    return;
  }

  if (action === "dismiss-repo-hint") {
    state.dismissedHintForRepo = state.activeHookRepoPath || state.data?.workspace_binding?.active_hook_repo || null;
    render();
    return;
  }

  if (action === "confirm-chat-dispatch") {
    const pending = state.pendingChatDispatch;
    state.pendingChatDispatch = null;
    render();
    if (pending) {
      await sendPromptToChat(pending.text, pending.targetNew);
    }
    return;
  }

  if (action === "cancel-chat-dispatch") {
    state.pendingChatDispatch = null;
    render();
    return;
  }

  if (action === "toggle-switcher") {
    state.switcherOpen = !state.switcherOpen;
    if (state.switcherOpen) {
      state.repoPickerOpen = false;
    }
    state.confirmRollback = false;
    render();
    return;
  }

  if (action === "open-new-iteration") {
    state.switcherOpen = false;
    state.forceIdleCreate = true;
    state.inspectStage = null;
    render();
    return;
  }

  if (action === "select-iteration") {
    const it = el.dataset.iteration || null;
    state.selectedIterationId = it;
    state.switcherOpen = false;
    state.forceIdleCreate = false;
    state.selectedWaves = {};
    state.selectedFiles = {};
    state.collapsedDirs = {};
    state.confirmRollback = false;
    state.inspectStage = null;
    await refreshState(false);
    return;
  }

  if (action === "inspect-stage") {
    const stageId = (el.dataset.stage || "") as StageStep["id"];
    const active = state.data?.active_iteration;
    if (active && stageId) {
      const liveId = getLiveStageId(active.stages);
      state.inspectStage = stageId === liveId ? null : stageId;
      render();
    }
    return;
  }

  if (action === "exit-inspect") {
    state.inspectStage = null;
    render();
    return;
  }

  if (action === "toggle-accordion") {
    const key = el.dataset.key || "";
    if (key) {
      state.openAccordions[key] = !state.openAccordions[key];
      render();
    }
    return;
  }

  if (action === "toggle-wave") {
    const pid = el.dataset.plan || "";
    if (pid) {
      state.selectedWaves[pid] = state.selectedWaves[pid] === false;
      render();
    }
    return;
  }

  if (action === "toggle-all-waves") {
    const active = state.data?.active_iteration;
    if (active) {
      const unlocked = active.waves.filter((w) => !w.locked);
      const allOn = unlocked.every((w) => state.selectedWaves[w.plan_id] !== false);
      for (const w of unlocked) {
        state.selectedWaves[w.plan_id] = !allOn;
      }
      render();
    }
    return;
  }

  if (action === "set-launch-target") {
    const target = el.dataset.target === "current" ? "current" : "new";
    state.launchTarget = target;
    render();
    return;
  }

  if (action === "toggle-subagents") {
    state.useSubagents = !state.useSubagents;
    render();
    return;
  }

  if (action === "toggle-file") {
    const p = el.dataset.path || "";
    if (p) {
      const f = state.data?.active_iteration?.files.find((item) => item.path === p);
      const cur = state.selectedFiles[p] !== undefined ? state.selectedFiles[p] : Boolean(f?.default_selected);
      state.selectedFiles[p] = !cur;
      render();
    }
    return;
  }

  if (action === "toggle-dir") {
    const dir = el.dataset.dir || "";
    if (dir) {
      const currentlyCollapsed = el.dataset.collapsed === "1";
      state.collapsedDirs[dir] = !currentlyCollapsed;
      render();
    }
    return;
  }

  if (action === "toggle-dir-select") {
    const dir = el.dataset.dir || "";
    const files = state.data?.active_iteration?.files || [];
    if (dir && files.length) {
      const prefix = dir.endsWith("/") ? dir : `${dir}/`;
      const matching = files.filter((f) => f.path.replace(/\\/g, "/").startsWith(prefix));
      if (matching.length) {
        const allSelected = matching.every((f) =>
          state.selectedFiles[f.path] !== undefined ? state.selectedFiles[f.path] : f.default_selected
        );
        for (const f of matching) {
          state.selectedFiles[f.path] = !allSelected;
        }
        render();
      }
    }
    return;
  }

  if (action === "expand-all-dirs" || action === "collapse-all-dirs") {
    const files = state.data?.active_iteration?.files || [];
    const inScope = files.filter((f) => f.category !== "untracked_extra");
    const extra = files.filter((f) => f.category === "untracked_extra");
    const allKeys = [
      ...collectTreeDirKeys(buildCompactFileTree(inScope)),
      ...collectTreeDirKeys(buildCompactFileTree(extra)),
    ];
    const nextVal = action === "collapse-all-dirs";
    for (const k of allKeys) {
      state.collapsedDirs[k] = nextVal;
    }
    render();
    return;
  }

  if (action === "open-file") {
    const p = el.dataset.path || "";
    if (p) await openFileInPane(p);
    return;
  }

  if (action === "refresh") {
    await refreshState(false);
    return;
  }

  if (action === "send-cmd") {
    const cmd = el.dataset.cmd || "";
    if (cmd) {
      await requestSendPrompt(cmd, false);
    }
    return;
  }

  if (!appInstance) {
    showToast("info", `Preview mode: ${action}`);
    return;
  }

  const active = state.data?.active_iteration;

  if (action === "plan-open") {
    const it = el.dataset.iteration || active?.id;
    if (!it) return;
    try {
      const res = await callWithRepo("sdd_plan_open", { iteration: it });
      const data = extractStructured<{ ok?: boolean; error?: string; path?: string }>(res);
      if (data?.ok) {
        showToast("ok", `Opened ${data.path || "plan-view.html"} in browser`);
      } else {
        showToast("err", data?.error || "Failed to open Plan View");
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    }
    return;
  }

  if (action === "plan-init") {
    const slug = state.slugInput.trim();
    if (!slug) return;
    state.busyAction = "plan-init";
    render();
    try {
      const res = await callWithRepo("sdd_plan_init", { slug });
      const data = extractStructured<{ ok?: boolean; error?: string; iteration?: string; branch?: string }>(res);
      if (data?.ok) {
        state.slugInput = "";
        state.forceIdleCreate = false;
        state.selectedIterationId = data.iteration || null;
        showToast("ok", `Created ${data.iteration} on ${data.branch}`);
        await refreshState(true);
      } else {
        showToast("err", data?.error || "Failed to initialize iteration");
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    } finally {
      state.busyAction = null;
      render();
    }
    return;
  }

  if (action === "approve-only" || action === "approve-and-run") {
    if (!active) return;
    const { ids, all } = getSelectedWaveIds();
    if (!ids.length) return;
    state.busyAction = action;
    render();
    try {
      const res = await callWithRepo("sdd_plan_approve", {
        iteration: active.id,
        waves: ids,
        all,
      });
      const data = extractStructured<{ ok?: boolean; error?: string; approved_plans?: string[] }>(res);
      if (!data?.ok) {
        showToast("err", data?.error || "Approval failed");
      } else {
        if (action === "approve-and-run") {
          const prefix = state.useSubagents ? "$sdd-agents " : "";
          const scopeArg = all ? " all" : ` ${ids.join(" ")}`;
          await requestSendPrompt(`${prefix}$sdd-run ${active.num}${scopeArg}`, state.launchTarget === "new");
        } else {
          showToast("ok", `Approved ${(data.approved_plans || ids).join(", ")}`);
        }
        await refreshState(true);
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    } finally {
      state.busyAction = null;
      render();
    }
    return;
  }

  if (action === "deliver-push" || action === "deliver-commit") {
    if (!active) return;
    const files = getSelectedFilePaths();
    if (!files.length) return;
    state.busyAction = action;
    render();
    try {
      const isPush = action === "deliver-push";
      const res = await callWithRepo("sdd_deliver_exec", {
        iteration: active.id,
        files,
        push: isPush,
        commit_only: !isPush,
        summary: `deliver ${active.title}`,
      });
      const data = extractStructured<{ ok?: boolean; error?: string; short_commit?: string; pushed?: boolean }>(res);
      if (data?.ok) {
        state.selectedIterationId = null;
        showToast("ok", data.pushed ? `Delivered & pushed ${data.short_commit}` : `Committed ${data.short_commit} locally`);
        await refreshState(true);
      } else {
        showToast("err", data?.error || "Delivery failed");
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    } finally {
      state.busyAction = null;
      render();
    }
    return;
  }

  if (action === "baseline-create") {
    if (!active) return;
    const files = getSelectedFilePaths();
    state.busyAction = "baseline-create";
    render();
    try {
      const res = await callWithRepo("sdd_baseline_create", {
        iteration: active.id,
        files,
        summary: `checkpoint ${active.next_baseline_id} for ${active.title}`,
      });
      const data = extractStructured<{ ok?: boolean; error?: string; output?: string }>(res);
      if (data?.ok) {
        showToast("ok", `Saved baseline ${active.next_baseline_id}`);
        await refreshState(true);
      } else {
        showToast("err", data?.error || data?.output || "Baseline creation failed");
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    } finally {
      state.busyAction = null;
      render();
    }
    return;
  }

  if (action === "baseline-rollback") {
    if (!active) return;
    if (!state.confirmRollback) {
      state.confirmRollback = true;
      render();
      return;
    }
    const target = el.dataset.target || "base";
    state.busyAction = "baseline-rollback";
    state.confirmRollback = false;
    render();
    try {
      const res = await callWithRepo("sdd_baseline_rollback", {
        iteration: active.id,
        to: target,
        mode: "auto",
        discard_working: true,
      });
      const data = extractStructured<{ ok?: boolean; error?: string; output?: string }>(res);
      if (data?.ok) {
        showToast("ok", `Rolled back to ${target} (backup saved under .git/sdd-backups/)`);
        await refreshState(true);
      } else {
        showToast("err", data?.error || data?.output || "Rollback failed");
      }
    } catch (err) {
      showToast("err", err instanceof Error ? err.message : String(err));
    } finally {
      state.busyAction = null;
      render();
    }
    return;
  }
}

function bindEvents(): void {
  const root = rootEl();
  root.addEventListener("click", (evt) => {
    const target = (evt.target as HTMLElement | null)?.closest<HTMLElement>("[data-action]");
    if (!target) return;
    const action = target.dataset.action;
    if (action) {
      void dispatchAction(action, target);
    }
  });

  root.addEventListener("input", (evt) => {
    const target = evt.target as HTMLInputElement | null;
    if (!target?.dataset?.input) return;
    if (target.dataset.input === "slug") {
      state.slugInput = target.value;
      render();
    } else if (target.dataset.input === "switcher-filter") {
      state.switcherFilter = target.value;
      render();
    } else if (target.dataset.input === "repo-picker-filter") {
      state.repoPickerFilter = target.value;
      render();
    } else if (target.dataset.input === "manual-repo-path") {
      state.manualRepoInput = target.value;
      render();
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && appInstance) {
      void refreshState(true);
    }
  });

  window.addEventListener("focus", () => {
    if (appInstance) {
      void refreshState(true);
    }
  });
}

function startPolling(): void {
  if (pollTimer !== null) window.clearInterval(pollTimer);
  pollTimer = window.setInterval(() => {
    if (!document.hidden && !state.busyAction && !state.switcherOpen && !state.repoPickerOpen) {
      void refreshState(true);
    }
  }, POLL_MS);
}

function applyTheme(ctx: { theme?: "light" | "dark"; styles?: { variables?: Record<string, string | undefined> } } | null | undefined): void {
  if (!ctx) return;
  if (ctx.theme) {
    applyDocumentTheme(ctx.theme);
    document.documentElement.dataset.theme = ctx.theme;
  }
  if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables as Parameters<typeof applyHostStyleVariables>[0]);
  }
}

export async function connectApp(): Promise<void> {
  bindEvents();
  render();

  // Standalone local visual QA hook (active only when previewed outside MCP host)
  (window as unknown as Record<string, unknown>).__SDD_PREVIEW__ = (
    payload: StatusPayload,
    theme: "light" | "dark" = "dark",
    opts: Partial<UiState> = {}
  ) => {
    document.documentElement.dataset.theme = theme;
    state.data = payload;
    state.loading = false;
    state.canSendMessage = true;
    state.switcherOpen = Boolean(opts.switcherOpen);
    state.repoPickerOpen = Boolean(opts.repoPickerOpen);
    state.repoPinnedByUser = Boolean(opts.repoPinnedByUser);
    state.selectedRepoPath = opts.selectedRepoPath ?? payload.repo?.root ?? null;
    state.repoCatalog = opts.repoCatalog ?? [];
    state.activeHookRepoPath = opts.activeHookRepoPath ?? payload.workspace_binding?.active_hook_repo ?? "";
    state.dismissedHintForRepo = opts.dismissedHintForRepo ?? null;
    state.pendingChatDispatch = opts.pendingChatDispatch ?? null;
    state.forceIdleCreate = Boolean(opts.forceIdleCreate);
    state.slugInput = opts.slugInput ?? "";
    state.selectedWaves = {};
    state.selectedFiles = {};
    state.collapsedDirs = {};
    state.inspectStage = opts.inspectStage ?? null;
    syncSelectionsFromPayload(payload);
    render();
  };

  // Skip MCP handshake when loaded directly or in local visual QA preview
  if (
    window.parent === window ||
    window.location.protocol === "file:" ||
    window.location.search.includes("preview=1")
  ) {
    state.loading = false;
    render();
    return;
  }

  const app = new App({ name: "Gantry SDD", version: "2.0.0" }, {});
  appInstance = app;

  app.ontoolinput = () => {
    state.loading = true;
    render();
  };

  app.ontoolresult = (result) => {
    const parsed = extractStructured<StatusPayload>(result);
    if (parsed && parsed.schema_version) {
      state.data = parsed;
      state.loading = false;
      state.boundViaChatTool = parsed.workspace_binding?.source === "explicit_arg";
      if (parsed.repo?.root) {
        state.selectedRepoPath = parsed.repo.root;
      }
      syncSelectionsFromPayload(parsed);
      render();
      void loadRepoCatalog();
    }
  };

  app.onhostcontextchanged = (ctx) => {
    applyTheme(ctx as Parameters<typeof applyTheme>[0]);
  };

  try {
    await app.connect();
    const caps = app.getHostCapabilities();
    state.canSendMessage = Boolean((caps as { message?: unknown } | undefined)?.message);
    applyTheme(app.getHostContext() as Parameters<typeof applyTheme>[0]);
    if (!state.data) {
      await refreshState(false);
    } else {
      render();
    }
    void loadRepoCatalog();
    startPolling();
  } catch (err) {
    state.loading = false;
    showToast("err", err instanceof Error ? err.message : String(err));
  }
}

void connectApp();
