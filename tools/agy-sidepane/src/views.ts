export interface StageStep {
  id: "plan" | "implement" | "verify" | "delivery";
  label: string;
  state: "done" | "active" | "pending" | "failed" | "drift";
}

export interface TaskItem {
  id: string;
  title: string;
  done: boolean;
  expected_files: string[];
}

export interface WaveItem {
  plan_id: string;
  file: string;
  title: string;
  wave: string;
  status: string;
  locked: boolean;
  depends_on: string;
  requirements: string[];
  tasks: TaskItem[];
  tasks_done: number;
  tasks_total: number;
}

export interface OpenDecision {
  id: string;
  question: string;
  recommendation: string;
  blocking: boolean;
}

export interface FileItem {
  path: string;
  git_status: string;
  tracked: boolean;
  category: string;
  in_expected: boolean;
  default_selected: boolean;
}

export interface TraceCommand {
  id: string;
  exit: number | null;
  cmd: string;
}

export interface BaselineItem {
  id: string;
  short_commit: string;
  plans: string;
  date: string;
  subject: string;
  kind: string;
}

export interface VerifyG1Item {
  id: string;
  check_id: string;
  done: boolean;
  status: string;
  detail: string;
}

export interface ActiveIteration {
  id: string;
  num: string;
  title: string;
  status: string;
  plan_mode: string;
  branch: string;
  base_branch: string;
  base_commit: string;
  branch_guard_ok: boolean;
  branch_guard_error: string;
  plan_view_exists: boolean;
  plan_index_path: string;
  problem_summary: string;
  stages: StageStep[];
  waves: WaveItem[];
  tasks_summary: { done: number; total: number };
  open_decisions: OpenDecision[];
  blocking_decisions_count: number;
  verify: {
    exists: boolean;
    path?: string;
    overall: string;
    execution: string;
    snapshot_fresh: boolean;
    snapshot_error: string;
    drift_files: string[];
    issues_summary: string;
    unverified_summary: string;
    unverified_items?: string[];
    verdict_summary: string;
    g1_checklist?: VerifyG1Item[];
  };
  baselines: BaselineItem[];
  next_baseline_id: string;
  delivery: { exists: boolean; delivered: boolean };
  trace: {
    present: boolean;
    total_events: number;
    recent_commands: TraceCommand[];
    last_failed_command: TraceCommand | null;
  };
  files: FileItem[];
}

export interface HistoryIteration {
  id: string;
  num: string;
  title: string;
  status: string;
  branch: string;
  verify_result: string;
  tasks_done: number;
  tasks_total: number;
  delivered: boolean;
  has_plan_view: boolean;
}

export interface DirectRecord {
  slug: string;
  file: string;
  date: string;
  title: string;
}

export interface RepoCatalogItem {
  path: string;
  name: string;
  sdd_ready: boolean;
  sdd_status: "ready" | "not_sdd" | "outdated_sdd" | string;
  branch: string;
  is_active_hook: boolean;
  sources?: string[];
  last_seen?: string;
}

export interface WorkspaceBinding {
  repo: string;
  source: "explicit_arg" | "host_context" | "active_hook" | "cli_fallback" | "registry_default" | "none" | string;
  confidence: "exact" | "hook" | "fallback" | "none" | string;
  active_hook_repo: string;
  active_hook_updated_at: string;
  matches_active_hook: boolean;
  sdd_status: string;
}

export interface OnboardingInfo {
  reason: string;
  title: string;
  description: string;
  sync_command: string;
  available_sdd_repos: Array<{
    path: string;
    name: string;
    branch: string;
    is_active_hook?: boolean;
  }>;
}

export interface PendingChatDispatch {
  text: string;
  targetNew: boolean;
  targetRepoName: string;
  targetRepoPath: string;
  activeHookRepoName: string;
  reason: string;
}

export interface StatusPayload {
  schema_version: number;
  generated_at: string;
  repo: {
    name: string;
    root: string;
    branch: string;
    head: string;
    is_protected_branch: boolean;
    has_remote: boolean;
    upstream: string;
  };
  view_state: "idle" | "plan_review" | "running" | "verified" | "drift_or_failed" | "not_sdd" | "outdated_sdd";
  stages: StageStep[];
  allowed_actions: string[];
  active_iteration: ActiveIteration | null;
  history: {
    iterations: HistoryIteration[];
    direct_records: DirectRecord[];
  };
  workspace_binding?: WorkspaceBinding;
  onboarding?: OnboardingInfo;
}

export interface UiState {
  data: StatusPayload | null;
  loading: boolean;
  busyAction: string | null;
  toast: { tone: "ok" | "err" | "info"; text: string } | null;
  switcherOpen: boolean;
  switcherFilter: string;
  forceIdleCreate: boolean;
  slugInput: string;
  launchTarget: "new" | "current";
  useSubagents: boolean;
  selectedWaves: Record<string, boolean>;
  selectedFiles: Record<string, boolean>;
  collapsedDirs: Record<string, boolean>;
  openAccordions: Record<string, boolean>;
  confirmRollback: boolean;
  canSendMessage: boolean;
  selectedIterationId: string | null;
  inspectStage: StageStep["id"] | null;
  selectedRepoPath: string | null;
  repoPinnedByUser: boolean;
  repoPickerOpen: boolean;
  repoPickerFilter: string;
  manualRepoInput: string;
  repoCatalog: RepoCatalogItem[];
  activeHookRepoPath: string;
  boundViaChatTool: boolean;
  dismissedHintForRepo: string | null;
  pendingChatDispatch: PendingChatDispatch | null;
}

export function esc(input: unknown): string {
  return String(input ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function cleanMd(input: unknown): string {
  return esc(String(input ?? "").replace(/\*\*([^*]+)\*\*/g, "$1").replace(/`([^`]+)`/g, "$1"));
}

function svg(pathD: string, size = 13, extraClass = ""): string {
  return `<svg class="ico ${extraClass}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${pathD}</svg>`;
}

const ICONS = {
  chevronDown: (s = 12) => svg('<path d="m6 9 6 6 6-6"/>', s),
  chevronUp: (s = 12) => svg('<path d="m18 15-6-6-6 6"/>', s),
  chevronRight: (s = 13) => svg('<path d="m9 18 6-6-6-6"/>', s),
  gitBranch: (s = 11) => svg('<line x1="6" x2="6" y1="3" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/>', s),
  gitBranchPlus: (s = 14) => svg('<path d="M6 3v12"/><path d="M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M15 6a9 9 0 0 0-9 9"/><path d="M18 15v6"/><path d="M21 18h-6"/>', s),
  shieldAlert: (s = 12) => svg('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/><path d="M12 8v4"/><path d="M12 16h.01"/>', s),
  shieldCheck: (s = 13) => svg('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/><path d="m9 12 2 2 4-4"/>', s),
  externalLink: (s = 11) => svg('<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>', s),
  refresh: (s = 12, spin = false) => svg('<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>', s, spin ? "ico-spin" : ""),
  check: (s = 12) => svg('<path d="M20 6 9 17l-5-5"/>', s),
  checkCircle: (s = 14) => svg('<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>', s),
  xCircle: (s = 13) => svg('<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>', s),
  circle: (s = 14) => svg('<circle cx="12" cy="12" r="10"/>', s),
  checkSquare: (s = 14) => svg('<rect width="18" height="18" x="3" y="3" rx="2"/><path d="m9 12 2 2 4-4"/>', s),
  minusSquare: (s = 14) => svg('<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M8 12h8"/>', s),
  square: (s = 14) => svg('<rect width="18" height="18" x="3" y="3" rx="2"/>', s),
  folder: (s = 13) => svg('<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>', s),
  folderOpen: (s = 13) => svg('<path d="m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2"/>', s),
  fileText: (s = 12) => svg('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>', s),
  play: (s = 14) => svg('<polygon points="6 3 20 12 6 21 6 3"/>', s),
  sparkles: (s = 13) => svg('<path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/>', s),
  uploadCloud: (s = 15) => svg('<path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2"/><path d="M12 12v9"/><path d="m16 16-4-4-4 4"/>', s),
  gitCommit: (s = 13) => svg('<circle cx="12" cy="12" r="3"/><line x1="3" x2="9" y1="12" y2="12"/><line x1="15" x2="21" y1="12" y2="12"/>', s),
  bookmarkPlus: (s = 12) => svg('<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/><line x1="12" x2="12" y1="7" y2="13"/><line x1="15" x2="9" y1="10" y2="10"/>', s),
  bookmarkCheck: (s = 13) => svg('<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2Z"/><path d="m9 10 2 2 4-4"/>', s),
  wrench: (s = 14) => svg('<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>', s),
  rotateCcw: (s = 13) => svg('<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>', s),
  fileDiff: (s = 13) => svg('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M9 10h6"/><path d="M12 13V7"/><path d="M9 17h6"/>', s),
  terminal: (s = 13) => svg('<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/>', s),
  layers: (s = 13) => svg('<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>', s),
  search: (s = 13) => svg('<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>', s),
  plus: (s = 14) => svg('<path d="M5 12h14"/><path d="M12 5v14"/>', s),
  msgSquare: (s = 14) => svg('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>', s),
  lock: (s = 12) => svg('<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>', s),
  eye: (s = 12) => svg('<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/>', s),
  arrowRight: (s = 11) => svg('<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>', s),
  repo: (s = 12) => svg('<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20"/>', s),
  pin: (s = 11) => svg('<line x1="12" x2="12" y1="17" y2="22"/><path d="M5 17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1v4.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24Z"/>', s),
  alertTriangle: (s = 13) => svg('<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>', s),
};

export function normalizeComparePath(raw: string | null | undefined): string {
  const s = String(raw || "").trim().replace(/\\/g, "/");
  if (!s) return "";
  const trimmed = s.length > 3 ? s.replace(/\/+$/, "") : s;
  return /^[A-Za-z]:/.test(trimmed) ? trimmed.toLowerCase() : trimmed;
}

export function basenameOfPath(raw: string | null | undefined): string {
  const clean = String(raw || "").trim().replace(/\\/g, "/").replace(/\/+$/, "");
  if (!clean) return "";
  const parts = clean.split("/");
  return parts[parts.length - 1] || clean;
}

export function renderTopHeader(state: UiState): string {
  const data = state.data!;
  const isOnboarding = data.view_state === "not_sdd" || data.view_state === "outdated_sdd";
  const active = state.forceIdleCreate || isOnboarding ? null : data.active_iteration;
  const title = active ? active.id : data.repo.name;
  const branchText = data.repo.is_protected_branch
    ? `${data.repo.branch || "detached"} · protected`
    : (data.repo.branch || "detached");
  const showPlanBtn = Boolean(active && !state.forceIdleCreate && !isOnboarding);
  const binding = data.workspace_binding;
  const repoTag = isOnboarding
    ? (data.view_state === "outdated_sdd" ? "Legacy" : "No SDD")
    : state.repoPinnedByUser
      ? "Pinned"
      : binding?.source === "active_hook" || binding?.matches_active_hook
        ? "Auto"
        : "Repo";
  const repoTagCls = isOnboarding
    ? "pill-warn"
    : state.repoPinnedByUser
      ? "pill-warn"
      : "pill-ok";

  const repoBar = `
  <div class="repo-bar">
    <button type="button" class="repo-pill ${state.repoPickerOpen ? "is-open" : ""}" data-action="toggle-repo-picker" title="${esc(data.repo.root || "Switch repository")}">
      <span class="${state.repoPickerOpen ? "text-accent" : "text-muted"}">${state.repoPinnedByUser ? ICONS.pin(11) : ICONS.repo(12)}</span>
      <span class="repo-pill-name truncate">${esc(data.repo.name || "Select repository")}</span>
      <span class="pill ${repoTagCls}" style="flex-shrink:0">${esc(repoTag)}</span>
      <span class="text-muted" style="flex-shrink:0">${state.repoPickerOpen ? ICONS.chevronUp(11) : ICONS.chevronDown(11)}</span>
    </button>
    <div class="top-actions">
      ${isOnboarding ? `
      <button type="button" class="hdr-btn hdr-btn-icon" data-action="refresh" title="Refresh status" ${state.loading ? "disabled" : ""}>
        ${ICONS.refresh(12, state.loading)}
      </button>` : ""}
    </div>
  </div>`;

  if (isOnboarding) {
    return repoBar;
  }

  return `
  ${repoBar}
  <header class="top-header">
    <button type="button" class="top-ctx-btn" data-action="toggle-switcher" title="Switch Iteration or Direct records">
      <span class="top-title-row">
        <span class="top-title">${esc(title)}</span>
        <span class="${state.switcherOpen ? "text-accent" : "text-muted"}">${state.switcherOpen ? ICONS.chevronUp(12) : ICONS.chevronDown(12)}</span>
      </span>
      <span class="top-branch-row ${data.repo.is_protected_branch ? "is-protected" : ""}">
        ${data.repo.is_protected_branch ? ICONS.shieldAlert(11) : ICONS.gitBranch(11)}
        <span class="top-branch-text">${esc(branchText)}</span>
      </span>
    </button>
    <div class="top-actions">
      ${showPlanBtn ? `
      <button type="button" class="hdr-btn" data-action="plan-open" data-iteration="${esc(active!.id)}" title="Open plan-view.html in default browser">
        <span>Plan View</span>
        <span class="text-muted">${ICONS.externalLink(11)}</span>
      </button>` : ""}
      <button type="button" class="hdr-btn hdr-btn-icon" data-action="refresh" title="Refresh status" ${state.loading ? "disabled" : ""}>
        ${ICONS.refresh(12, state.loading)}
      </button>
    </div>
  </header>`;
}

export function renderActiveRepoHintBanner(state: UiState): string {
  const data = state.data;
  if (!data || state.repoPickerOpen) return "";
  const activeHook = state.activeHookRepoPath || data.workspace_binding?.active_hook_repo || "";
  if (!activeHook) return "";
  const curKey = normalizeComparePath(data.repo.root);
  const hookKey = normalizeComparePath(activeHook);
  if (!hookKey || curKey === hookKey) return "";
  if (state.dismissedHintForRepo && normalizeComparePath(state.dismissedHintForRepo) === hookKey) {
    return "";
  }
  const hookName = basenameOfPath(activeHook);
  return `
  <div class="sync-hint-banner">
    <span class="sync-hint-left">
      <span class="status-dot dot-accent"></span>
      <span class="truncate">Active chat switched to <strong>${esc(hookName)}</strong></span>
    </span>
    <span class="sync-hint-actions">
      <button type="button" class="review-back-btn" data-action="follow-active-repo">
        <span>Switch</span>
        ${ICONS.arrowRight(10)}
      </button>
      <button type="button" class="sync-hint-close" data-action="dismiss-repo-hint" aria-label="Dismiss">&times;</button>
    </span>
  </div>`;
}

export function renderDispatchGuardBanner(state: UiState): string {
  const pending = state.pendingChatDispatch;
  if (!pending) return "";
  const hasOtherActive = Boolean(
    pending.activeHookRepoName &&
    normalizeComparePath(state.activeHookRepoPath) !== normalizeComparePath(pending.targetRepoPath)
  );
  return `
  <div class="guard-banner" role="alert">
    <div class="guard-head">
      <span class="text-warn">${ICONS.alertTriangle(13)}</span>
      <span class="guard-title">Confirm chat workspace before sending</span>
    </div>
    <p class="guard-desc">${esc(pending.reason)}</p>
    <div class="guard-cmd mono truncate" title="${esc(pending.text)}">${esc(pending.text)}</div>
    <div class="guard-actions">
      <button type="button" class="btn-secondary guard-btn-confirm" data-action="confirm-chat-dispatch">
        <span>Send to Chat</span>
      </button>
      ${hasOtherActive ? `
      <button type="button" class="btn-secondary" data-action="follow-active-repo">
        <span class="truncate">Switch to ${esc(pending.activeHookRepoName)}</span>
      </button>` : ""}
      <button type="button" class="mini-btn" data-action="cancel-chat-dispatch">Cancel</button>
    </div>
  </div>`;
}

export function renderRepoPicker(state: UiState): string {
  const data = state.data;
  const curKey = normalizeComparePath(data?.repo.root || state.selectedRepoPath);
  const hookKey = normalizeComparePath(state.activeHookRepoPath || data?.workspace_binding?.active_hook_repo);
  const q = state.repoPickerFilter.trim().toLowerCase();
  const filtered = state.repoCatalog.filter(
    (item) => !q || `${item.name} ${item.path} ${item.branch}`.toLowerCase().includes(q)
  );

  return `
  <div class="search-wrap">
    <div class="search-box">
      <span class="text-muted">${ICONS.search(13)}</span>
      <input
        class="search-input"
        type="text"
        data-input="repo-picker-filter"
        placeholder="Filter repositories..."
        value="${esc(state.repoPickerFilter)}"
      />
    </div>
  </div>

  <div class="sdd-scroll">
    <div class="history-block">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
        <span class="micro-label">REPOSITORIES (${filtered.length})</span>
        ${state.repoPinnedByUser && hookKey ? `
        <button type="button" class="tree-ctrl-btn" data-action="follow-active-repo">Follow active chat</button>` : ""}
      </div>

      ${filtered.length ? filtered.map((item) => {
        const isCurrent = normalizeComparePath(item.path) === curKey;
        const statusPill = item.sdd_ready
          ? '<span class="pill pill-ok">SDD</span>'
          : item.sdd_status === "outdated_sdd"
            ? '<span class="pill pill-warn">Legacy</span>'
            : '<span class="pill">No SDD</span>';
        return `
        <button type="button" class="${isCurrent ? "switcher-active-card" : "repo-row"}" data-action="select-repo" data-repo="${esc(item.path)}" title="${esc(item.path)}">
          <span class="hist-item-col">
            <span style="display:flex;align-items:center;gap:6px;min-width:0">
              <span class="status-dot ${item.sdd_ready ? "dot-ok" : "dot-warn"}"></span>
              <span class="truncate" style="font-size:12px;font-weight:600">${esc(item.name)}</span>
              ${statusPill}
              ${item.is_active_hook ? '<span class="pill">Active Chat</span>' : ""}
            </span>
            <span class="mono text-muted truncate" style="font-size:10px">${esc(item.branch ? `${item.branch} · ` : "")}${esc(item.path)}</span>
          </span>
          ${isCurrent ? `<span class="text-accent">${ICONS.check(14)}</span>` : ""}
        </button>`;
      }).join("") : '<div class="text-muted">No matching repositories registered yet.</div>'}
    </div>
  </div>

  <footer class="drawer-footer">
    <div class="micro-label" style="margin-bottom:6px">OPEN LOCAL PATH</div>
    <div class="repo-manual-row">
      <input
        class="field-input"
        style="height:32px;font-size:11px"
        type="text"
        data-input="manual-repo-path"
        placeholder="/path/to/repo"
        value="${esc(state.manualRepoInput)}"
      />
      <button type="button" class="hdr-btn" style="height:32px;padding:0 12px" data-action="open-manual-repo" ${!state.manualRepoInput.trim() ? "disabled" : ""}>
        Open
      </button>
    </div>
  </footer>`;
}

export function renderOnboardingView(state: UiState): string {
  const data = state.data!;
  const isOutdated = data.view_state === "outdated_sdd";
  const info = data.onboarding;
  const title = info?.title || (isOutdated ? "SDD scripts need an upgrade" : "Not a Gantry-SDD repository yet");
  const desc = info?.description || (isOutdated
    ? "Run `sdd-sync` in this repository to upgrade `.agents/scripts/sdd_stage.py`."
    : "Run `sdd-sync .` to initialize Gantry-SDD in this workspace, or switch to an SDD repository below.");
  const syncCmd = info?.sync_command || (isOutdated ? "sdd-sync" : "sdd-sync .");
  const avail = info?.available_sdd_repos || [];

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-row">
        <div class="headline-left">
          <span class="status-dot ${isOutdated ? "dot-warn" : "dot-accent"}"></span>
          <h2 class="headline-title">${esc(title)}</h2>
        </div>
        <span class="pill ${isOutdated ? "pill-warn" : ""}">${isOutdated ? "Legacy" : "No SDD"}</span>
      </div>
      <p class="headline-desc">${cleanMd(desc)}</p>
      ${data.repo.root ? `<div class="mono text-muted truncate" style="font-size:11px" title="${esc(data.repo.root)}">${esc(data.repo.root)}</div>` : ""}
    </div>

    <div class="card card-form">
      <span class="micro-label">${isOutdated ? "UPGRADE COMMAND" : "QUICK SETUP"}</span>
      <div class="onboarding-cmd mono">${esc(syncCmd)}</div>
      <div class="btn-row">
        <button type="button" class="btn-secondary" data-action="refresh">
          <span class="text-accent">${ICONS.refresh(12, state.loading)}</span>
          <span>Recheck</span>
        </button>
        <button type="button" class="btn-secondary" data-action="toggle-repo-picker">
          <span class="text-secondary">${ICONS.repo(12)}</span>
          <span>Switch Repo</span>
        </button>
      </div>
    </div>

    ${avail.length ? `
    <div class="card">
      <div class="card-head">
        <span class="micro-label">READY SDD REPOSITORIES</span>
        <span class="mono text-muted" style="font-size:11px">${avail.length}</span>
      </div>
      ${avail.map((r) => `
      <button type="button" class="list-row check-row" data-action="select-repo" data-repo="${esc(r.path)}" title="${esc(r.path)}">
        <span class="list-row-left">
          <span class="status-dot dot-ok"></span>
          <span class="truncate" style="font-size:12px;font-weight:500;flex-shrink:0;max-width:140px">${esc(r.name)}</span>
          ${r.branch ? `<span class="mono text-muted truncate" style="font-size:10px;min-width:0">${esc(r.branch)}</span>` : ""}
        </span>
        <span class="text-accent">${ICONS.arrowRight(11)}</span>
      </button>`).join("")}
    </div>` : ""}
  </section>`;
}

export function getLiveStageId(stages: StageStep[]): StageStep["id"] {
  const active = stages.find((s) => s.state === "active" || s.state === "drift" || s.state === "failed");
  if (active) return active.id;
  const doneList = stages.filter((s) => s.state === "done");
  if (doneList.length) return doneList[doneList.length - 1].id;
  return "plan";
}

export function renderStageRail(
  stages: StageStep[],
  viewState: StatusPayload["view_state"],
  viewingStage: StageStep["id"] | null
): string {
  const tone = viewState === "verified" ? "tone-ok" : viewState === "drift_or_failed" ? "tone-warn" : "";
  const liveId = getLiveStageId(stages);
  const currentView = viewingStage || liveId;

  return `
  <nav class="stage-rail" aria-label="SDD Stage Progress">
    ${stages.map((st, idx) => {
      const isDone = st.state === "done";
      const isActive = st.state === "active" || st.state === "drift" || st.state === "failed";
      const canInspect = st.state !== "pending";
      const isViewing = canInspect && currentView === st.id;
      const circleCls = isDone
        ? "stage-circle done"
        : st.state === "failed"
          ? "stage-circle failed"
          : st.state === "drift"
            ? "stage-circle drift"
            : isActive
              ? `stage-circle active ${tone}`
              : "stage-circle";
      const labelCls = isActive ? "stage-label active" : isDone ? "stage-label done" : "stage-label";
      const circleContent = isDone
        ? ICONS.check(11)
        : isActive
          ? '<span class="stage-dot"></span>'
          : esc(idx + 1);
      const line = idx < stages.length - 1
        ? `<div class="stage-line-wrap"><div class="stage-line ${isDone ? "done" : ""}"></div></div>`
        : "";
      const nodeInner = `<div class="${circleCls}">${circleContent}</div><span class="${labelCls}">${esc(st.label)}</span>`;
      const nodeHtml = canInspect
        ? `<button type="button" class="stage-node stage-node-btn ${isViewing ? "is-viewing" : ""}" data-action="inspect-stage" data-stage="${esc(st.id)}" title="${isDone ? `Review completed ${st.label} stage (read-only)` : `Return to live ${st.label} stage`}">${nodeInner}</button>`
        : `<div class="stage-node" title="${esc(st.label)} (not reached yet)">${nodeInner}</div>`;
      return `
      <div class="stage-step">
        ${nodeHtml}
        ${line}
      </div>`;
    }).join("")}
  </nav>`;
}

function renderAccordion(state: UiState, key: string, iconHtml: string, iconTone: string, label: string, meta: string, bodyHtml: string): string {
  const open = Boolean(state.openAccordions[key]);
  return `
  <div class="accordion">
    <button type="button" class="accordion-head" data-action="toggle-accordion" data-key="${esc(key)}">
      <span class="accordion-left">
        <span class="text-muted">${open ? ICONS.chevronDown(13) : ICONS.chevronRight(13)}</span>
        <span class="${iconTone}">${iconHtml}</span>
        <span class="truncate">${esc(label)}</span>
      </span>
      ${meta ? `<span class="mono text-muted" style="font-size:11px;flex-shrink:0">${esc(meta)}</span>` : ""}
    </button>
    ${open ? `<div class="accordion-body">${bodyHtml}</div>` : ""}
  </div>`;
}

function normalizeSlugPreview(raw: string): string {
  const s = raw.trim().toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "");
  return s || "new-feature";
}

export function renderIdleView(state: UiState): string {
  const data = state.data!;
  const isProtected = data.repo.is_protected_branch;
  const slugVal = state.slugInput;
  const previewSlug = normalizeSlugPreview(slugVal);
  const nextNum = (() => {
    const nums = data.history.iterations.map((it) => Number.parseInt(it.num, 10)).filter((n) => Number.isFinite(n));
    return String((nums.length ? Math.max(...nums) : 0) + 1).padStart(3, "0");
  })();
  const branchPreview = /^\d{3}-/.test(previewSlug)
    ? `feat/sdd-${previewSlug}`
    : `feat/sdd-${nextNum}-${previewSlug}`;

  const recentIters = data.history.iterations.slice(0, 4);
  const recentDirect = data.history.direct_records.slice(0, 3);

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-left">
        <span class="${isProtected ? "text-err" : "text-accent"}">${isProtected ? ICONS.shieldAlert(15) : ICONS.gitBranchPlus(15)}</span>
        <h2 class="headline-title">Start a new iteration</h2>
      </div>
      <p class="headline-desc">${
        isProtected
          ? `Protected branch <span class="mono">${esc(data.repo.branch || "main")}</span> is write-locked. Initializing switches to a new feature branch.`
          : "Allocate the next numbered Iteration directory and bind a dedicated feature branch."
      }</p>
    </div>

    <div class="card card-form">
      <label for="sdd-slug-input" style="font-weight:500">Iteration slug</label>
      <input
        id="sdd-slug-input"
        class="field-input"
        type="text"
        data-input="slug"
        placeholder="e.g. user-auth or 002-user-auth"
        value="${esc(slugVal)}"
      />
      <div class="mono text-muted" style="font-size:11px">Branch: ${esc(branchPreview)}</div>
      <button type="button" class="btn-primary" data-action="plan-init" ${!slugVal.trim() || state.busyAction ? "disabled" : ""}>
        <span class="btn-primary-left">${ICONS.gitBranchPlus(14)}<span>${state.busyAction === "plan-init" ? "Creating..." : "Create Branch & Init"}</span></span>
        <span class="btn-tag-on-accent">Local</span>
      </button>
    </div>

    ${state.canSendMessage ? `
    <button type="button" class="btn-outline-full plain" data-action="send-cmd" data-cmd="$sdd-plan" ${state.busyAction ? "disabled" : ""}>
      <span class="btn-secondary-left"><span class="text-accent">${ICONS.sparkles(13)}</span><span>Start planning in chat</span></span>
      <span class="text-muted" style="font-size:11px">Agent</span>
    </button>` : ""}
  </section>

  <section class="history-block">
    <div class="micro-label">RECENT ITERATIONS</div>
    <div>
      ${recentIters.length ? recentIters.map((it) => `
      <div class="hist-item">
        <button type="button" class="hist-item-col" data-action="select-iteration" data-iteration="${esc(it.id)}">
          <span style="display:flex;align-items:center;gap:6px">
            <span class="mono" style="font-size:11px;font-weight:600">${esc(it.id)}</span>
            <span class="${it.delivered ? "text-ok" : "text-accent"}" style="font-size:11px">${esc(it.status)}</span>
          </span>
          <span class="text-secondary truncate" style="font-size:12px">${esc(it.branch || it.title)}</span>
        </button>
        <button type="button" class="mini-btn" data-action="plan-open" data-iteration="${esc(it.id)}">
          <span>Plan</span>${ICONS.externalLink(10)}
        </button>
      </div>`).join("") : '<div class="text-muted" style="padding:6px 0">No iterations yet in .sdd/</div>'}
    </div>

    ${recentDirect.length ? `
    <div class="micro-label" style="margin-top:4px">RECENT DIRECT FIXES</div>
    <div>
      ${recentDirect.map((d) => `
      <div class="hist-item">
        <button type="button" class="hist-item-col" data-action="open-file" data-path="${esc(d.file)}">
          <span class="mono" style="font-size:11px">${esc(d.date ? `${d.date} · ${d.slug.slice(11)}` : d.slug)}</span>
          <span class="text-secondary truncate" style="font-size:12px">${esc(d.title)}</span>
        </button>
        <span class="mono text-muted" style="font-size:10px">Direct</span>
      </div>`).join("")}
    </div>` : ""}
  </section>`;
}

export function renderPlanReviewView(state: UiState): string {
  const active = state.data!.active_iteration!;
  const unlockedWaves = active.waves.filter((w) => !w.locked);
  const selectedIds = unlockedWaves
    .filter((w) => state.selectedWaves[w.plan_id] !== false)
    .map((w) => w.plan_id);
  const allSelected = unlockedWaves.length > 0 && selectedIds.length === unlockedWaves.length;
  const hasBlockers = active.blocking_decisions_count > 0;
  const runLabel = allSelected
    ? "Approve & Run All"
    : selectedIds.length
      ? `Approve & Run ${selectedIds.join(", ")}`
      : "Select a wave";

  const expectedAll = Array.from(new Set(active.waves.flatMap((w) => w.tasks.flatMap((t) => t.expected_files))));

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-row">
        <div class="headline-left">
          <span class="status-dot ${hasBlockers ? "dot-warn" : "dot-accent"}"></span>
          <h2 class="headline-title">${hasBlockers ? "Open decisions blocking approval" : "Plan ready to approve"}</h2>
        </div>
        <span class="mono ${hasBlockers ? "text-warn" : "text-ok"}" style="font-size:11px">${
          hasBlockers ? `${active.blocking_decisions_count} blocker${active.blocking_decisions_count > 1 ? "s" : ""}` : "0 blockers"
        }</span>
      </div>
      <p class="headline-desc">${
        hasBlockers
          ? "Resolve blocking Open Decisions in chat before approving this wave."
          : "Inspect diagrams in browser via Plan View, pick wave scope, then launch execution."
      }</p>
    </div>

    ${hasBlockers ? `
    <div class="card card-warn">
      <div class="micro-label text-warn">BLOCKING OPEN DECISIONS</div>
      ${active.open_decisions.filter((d) => d.blocking).map((d) => `
      <div style="display:flex;flex-direction:column;gap:2px">
        <span class="mono" style="font-size:11px;font-weight:600">${esc(d.id)}</span>
        <span class="text-secondary" style="font-size:11px">${esc(d.question)}</span>
      </div>`).join("")}
    </div>` : ""}

    <div class="card">
      <div class="card-head">
        <span class="micro-label">WAVES TO RUN</span>
        <button type="button" class="text-accent" style="font-size:11px;font-weight:500" data-action="toggle-all-waves">
          ${allSelected ? `All selected (${selectedIds.length}/${unlockedWaves.length})` : `Selected (${selectedIds.length}/${unlockedWaves.length})`}
        </button>
      </div>
      ${active.waves.map((w, idx) => {
        const checked = w.locked || state.selectedWaves[w.plan_id] !== false;
        return `
        <button
          type="button"
          class="list-row check-row ${idx === 0 ? "" : ""}"
          data-action="toggle-wave"
          data-plan="${esc(w.plan_id)}"
          ${w.locked ? "disabled" : ""}
        >
          <span class="list-row-left">
            <span class="${w.locked ? "text-ok" : checked ? "text-accent" : "text-muted"}">
              ${w.locked ? ICONS.lock(13) : checked ? ICONS.checkSquare(14) : ICONS.square(14)}
            </span>
            <span class="mono" style="font-size:11px;font-weight:600">${esc(w.plan_id)}</span>
            <span class="text-secondary truncate" style="font-size:12px">${esc(w.title)}</span>
          </span>
          <span class="text-muted" style="font-size:10px;flex-shrink:0">${esc(w.status)}</span>
        </button>`;
      }).join("")}
    </div>

    ${state.canSendMessage ? `
    <div class="launch-options">
      <div class="segmented" role="group" aria-label="Launch Session Target">
        <button type="button" class="seg-btn ${state.launchTarget === "new" ? "active" : ""}" data-action="set-launch-target" data-target="new">New Session</button>
        <button type="button" class="seg-btn ${state.launchTarget === "current" ? "active" : ""}" data-action="set-launch-target" data-target="current">Current Chat</button>
      </div>
      <button type="button" class="toggle-chip ${state.useSubagents ? "active" : ""}" data-action="toggle-subagents">
        ${state.useSubagents ? ICONS.checkSquare(12) : ICONS.square(12)}
        <span>Subagents</span>
      </button>
    </div>` : ""}

    <div class="btn-stack">
      ${state.canSendMessage ? `
      <button type="button" class="btn-primary" data-action="approve-and-run" ${hasBlockers || !selectedIds.length || state.busyAction ? "disabled" : ""}>
        <span class="btn-primary-left">${ICONS.play(14)}<span>${state.busyAction === "approve-and-run" ? "Approving..." : esc(runLabel)}</span></span>
        <span class="btn-tag-on-accent">Local → Agent</span>
      </button>` : ""}

      <div class="btn-row">
        <button type="button" class="btn-secondary" data-action="approve-only" ${hasBlockers || !selectedIds.length || state.busyAction ? "disabled" : ""}>
          <span class="text-secondary">${ICONS.check(12)}</span>
          <span>${state.busyAction === "approve-only" ? "Approving..." : "Approve Only"}</span>
          <span class="text-muted" style="font-size:10px">Local</span>
        </button>
        ${state.canSendMessage ? `
        <button type="button" class="btn-secondary" data-action="send-cmd" data-cmd="$sdd-plan ${esc(active.num)}" ${state.busyAction ? "disabled" : ""}>
          <span class="text-accent">${ICONS.sparkles(12)}</span>
          <span class="text-secondary">Revise Plan</span>
        </button>` : ""}
      </div>
    </div>
  </section>

  <div>
    ${renderAccordion(
      state,
      "pre-checks",
      ICONS.checkCircle(13),
      hasBlockers || !active.branch_guard_ok ? "text-warn" : "text-ok",
      "Pre-approval checks",
      `${(active.branch_guard_ok ? 1 : 0) + (hasBlockers ? 0 : 1) + (active.waves.length ? 1 : 0) + (active.plan_view_exists ? 1 : 0)} / 4 passed`,
      `
      <div>• Branch guard: ${active.branch_guard_ok ? "OK" : esc(active.branch_guard_error)}</div>
      <div>• Blocking decisions: ${active.blocking_decisions_count}</div>
      <div>• Concrete plans: ${active.waves.length}</div>
      <div>• Plan View HTML: ${active.plan_view_exists ? "Rendered" : "Will render on open"}</div>
      `
    )}
    ${renderAccordion(
      state,
      "impact-files",
      ICONS.fileDiff(13),
      "text-muted",
      "Planned impact surface",
      `${expectedAll.length} files`,
      expectedAll.length
        ? expectedAll.map((f) => `<button type="button" class="mono file-link text-secondary truncate" data-action="open-file" data-path="${esc(f)}">${esc(f)}</button>`).join("")
        : "<div>No expected files parsed.</div>"
    )}
  </div>`;
}

export function renderLiveRunView(state: UiState): string {
  const active = state.data!.active_iteration!;
  const unlocked = active.waves.filter((w) => !w.locked);
  const currentWave = unlocked.find((w) => w.tasks_done < w.tasks_total) || unlocked[unlocked.length - 1] || active.waves[0];
  const waveDone = currentWave ? currentWave.tasks_done : active.tasks_summary.done;
  const waveTotal = currentWave ? currentWave.tasks_total : active.tasks_summary.total;
  const pct = waveTotal > 0 ? Math.round((waveDone / waveTotal) * 100) : 0;
  const lastCmd = active.trace.recent_commands.length
    ? active.trace.recent_commands[active.trace.recent_commands.length - 1]
    : null;
  const wavesDoneCount = active.waves.filter((w) => w.locked || (w.tasks_total > 0 && w.tasks_done >= w.tasks_total)).length;
  const firstPendingIdx = currentWave ? currentWave.tasks.findIndex((t) => !t.done) : -1;

  return `
  <section class="main-block">
    ${!active.branch_guard_ok ? `
    <div class="attention-banner">
      <div style="display:flex;flex-direction:column;gap:2px;min-width:0">
        <div style="display:flex;align-items:center;gap:6px">
          <span class="status-dot dot-warn"></span>
          <span class="text-warn" style="font-size:12px;font-weight:600">Branch guard mismatch</span>
        </div>
        <span class="text-secondary truncate" style="font-size:11px">${esc(active.branch_guard_error)}</span>
      </div>
      <span class="text-warn">${ICONS.shieldAlert(14)}</span>
    </div>` : ""}

    <div style="display:flex;flex-direction:column;gap:8px">
      <div class="headline-row">
        <div class="headline-left">
          <h2 class="headline-title">${currentWave ? `Wave ${esc(currentWave.plan_id)} of ${active.waves.length}` : "Execution in progress"}</h2>
          <span class="pill">${active.verify.exists ? "Verifying" : active.tasks_summary.done === 0 ? "Ready" : "Running"}</span>
        </div>
        <span class="mono text-secondary" style="font-size:12px">${waveDone} / ${waveTotal} tasks</span>
      </div>
      <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
    </div>

    ${currentWave && currentWave.tasks.length ? `
    <div class="card">
      ${currentWave.tasks.map((t, idx) => {
        const isCurrent = !t.done && idx === firstPendingIdx;
        const icon = t.done
          ? `<span class="text-ok">${ICONS.checkCircle(14)}</span>`
          : isCurrent
            ? '<span class="task-active-ring"><span class="task-active-dot"></span></span>'
            : `<span style="color:var(--sdd-step-idle)">${ICONS.circle(14)}</span>`;
        return `
        <div class="list-row ${idx === 0 ? "first-plain" : ""}">
          <span class="list-row-left">
            ${icon}
            <span class="mono ${isCurrent ? "text-accent" : "text-muted"}" style="font-size:11px;font-weight:600">${esc(t.id)}</span>
            <span class="${!t.done && !isCurrent ? "text-muted" : ""} truncate" style="font-size:12px">${esc(t.title)}</span>
          </span>
        </div>`;
      }).join("")}
    </div>` : ""}

    ${lastCmd ? `
    <div class="pulse-strip">
      <span class="list-row-left">
        <span class="${lastCmd.exit === 0 ? "text-ok" : "text-err"}">${lastCmd.exit === 0 ? ICONS.checkCircle(13) : ICONS.xCircle(13)}</span>
        <span class="mono text-secondary truncate" style="font-size:11px">${esc(lastCmd.cmd)}</span>
      </span>
      <span class="mono ${lastCmd.exit === 0 ? "text-ok" : "text-err"}" style="font-size:10px;flex-shrink:0">exit ${esc(lastCmd.exit ?? "?")}</span>
    </div>` : ""}

    ${state.canSendMessage ? `
    <div class="btn-row">
      <button type="button" class="btn-secondary" data-action="send-cmd" data-cmd="$sdd-run ${esc(active.num)}">
        <span class="text-accent">${ICONS.play(12)}</span>
        <span>${active.tasks_summary.done === 0 ? "Start Run" : "Continue Run"}</span>
      </button>
      <button type="button" class="btn-secondary" data-action="send-cmd" data-cmd="$sdd-verify ${esc(active.num)}">
        <span class="text-secondary">${ICONS.shieldCheck(12)}</span>
        <span>Verify</span>
      </button>
    </div>` : ""}
  </section>

  <div>
    ${renderAccordion(
      state,
      "waves-overview",
      ICONS.layers(13),
      "text-secondary",
      `Waves · ${active.waves.map((w) => `${w.plan_id} ${w.tasks_done}/${w.tasks_total}`).join(" · ")}`,
      `${wavesDoneCount} / ${active.waves.length}`,
      active.waves.map((w) => `
        <div style="display:flex;justify-content:space-between;gap:8px">
          <span class="truncate"><span class="mono" style="font-weight:600">${esc(w.plan_id)}</span> ${esc(w.title)}</span>
          <span class="mono text-muted">${w.tasks_done}/${w.tasks_total}</span>
        </div>`).join("")
    )}
    ${renderAccordion(
      state,
      "worktree-files",
      ICONS.fileDiff(13),
      "text-muted",
      "Modified files in worktree",
      `${active.files.length} files`,
      active.files.length
        ? `<div class="tree-scroll-inline">${renderFileTreeNodes(buildCompactFileTree(active.files), state, { selectable: false, totalFiles: active.files.length })}</div>`
        : "<div>Working tree is clean.</div>"
    )}
  </div>`;
}

function fileTagBadge(f: FileItem): { tag: string; cls: string } {
  if (!f.tracked) return { tag: "U", cls: "text-warn" };
  if (f.git_status.includes("A")) return { tag: "A", cls: "text-ok" };
  if (f.git_status.includes("D")) return { tag: "D", cls: "text-err" };
  return { tag: "M", cls: "text-accent" };
}

interface TreeDirNode {
  kind: "dir";
  name: string;
  key: string;
  children: TreeNode[];
  leafPaths: string[];
}

interface TreeFileNode {
  kind: "file";
  name: string;
  file: FileItem;
}

type TreeNode = TreeDirNode | TreeFileNode;

export function buildCompactFileTree(files: FileItem[]): TreeNode[] {
  interface MutableDir {
    name: string;
    key: string;
    dirs: Map<string, MutableDir>;
    files: TreeFileNode[];
  }

  const root: MutableDir = { name: "", key: "", dirs: new Map(), files: [] };

  for (const f of files) {
    const clean = f.path.replace(/\\/g, "/").replace(/^\/+/, "");
    const parts = clean.split("/").filter(Boolean);
    if (!parts.length) continue;
    let cur = root;
    for (let i = 0; i < parts.length - 1; i++) {
      const seg = parts[i];
      const nextKey = cur.key ? `${cur.key}/${seg}` : seg;
      let child = cur.dirs.get(seg);
      if (!child) {
        child = { name: seg, key: nextKey, dirs: new Map(), files: [] };
        cur.dirs.set(seg, child);
      }
      cur = child;
    }
    cur.files.push({ kind: "file", name: parts[parts.length - 1], file: f });
  }

  function finalize(dir: MutableDir): TreeDirNode {
    // Compact single-child directory chains (VS Code / GitHub PR tree style)
    let cur = dir;
    let label = dir.name;
    while (cur.files.length === 0 && cur.dirs.size === 1) {
      const only = Array.from(cur.dirs.values())[0];
      label = `${label}/${only.name}`;
      cur = only;
    }

    const childDirs = Array.from(cur.dirs.values())
      .map(finalize)
      .sort((a, b) => a.name.localeCompare(b.name));
    const childFiles = [...cur.files].sort((a, b) => a.name.localeCompare(b.name));
    const children: TreeNode[] = [...childDirs, ...childFiles];
    const leafPaths = [
      ...childDirs.flatMap((d) => d.leafPaths),
      ...childFiles.map((f) => f.file.path),
    ];

    return {
      kind: "dir",
      name: label,
      key: cur.key,
      children,
      leafPaths,
    };
  }

  const topDirs = Array.from(root.dirs.values())
    .map(finalize)
    .sort((a, b) => a.name.localeCompare(b.name));
  const topFiles = [...root.files].sort((a, b) => a.name.localeCompare(b.name));
  return [...topDirs, ...topFiles];
}

export function collectTreeDirKeys(nodes: TreeNode[]): string[] {
  const keys: string[] = [];
  function walk(list: TreeNode[]): void {
    for (const n of list) {
      if (n.kind === "dir") {
        keys.push(n.key);
        walk(n.children);
      }
    }
  }
  walk(nodes);
  return keys;
}

function isDirCollapsed(state: UiState, key: string, depth: number, totalFiles: number): boolean {
  const explicit = state.collapsedDirs[key];
  if (explicit !== undefined) return explicit;
  // Smart default: when many files exist, collapse .sdd/ metadata and nested subdirs so CTA stays in first viewport
  if (totalFiles > 8) {
    if (key.startsWith(".sdd") || depth >= 1) return true;
  }
  return false;
}

function renderTreeIndent(depth: number): string {
  if (depth <= 0) return "";
  let html = '<span class="tree-indent">';
  for (let i = 0; i < depth; i++) {
    html += '<span class="tree-guide"></span>';
  }
  html += "</span>";
  return html;
}

function renderFileTreeNodes(
  nodes: TreeNode[],
  state: UiState,
  opts: { selectable: boolean; totalFiles: number; depth?: number }
): string {
  const depth = opts.depth ?? 0;
  return nodes.map((node) => {
    if (node.kind === "dir") {
      const collapsed = isDirCollapsed(state, node.key, depth, opts.totalFiles);
      const total = node.leafPaths.length;
      let selectedCount = 0;
      if (opts.selectable) {
        const fileMap = new Map((state.data?.active_iteration?.files || []).map((f) => [f.path, f]));
        for (const p of node.leafPaths) {
          const cur = state.selectedFiles[p];
          const isSel = cur !== undefined ? cur : Boolean(fileMap.get(p)?.default_selected);
          if (isSel) selectedCount++;
        }
      }
      const allSel = selectedCount === total && total > 0;
      const someSel = selectedCount > 0 && selectedCount < total;
      const checkIcon = allSel
        ? `<span class="text-accent">${ICONS.checkSquare(13)}</span>`
        : someSel
          ? `<span class="text-accent">${ICONS.minusSquare(13)}</span>`
          : `<span class="text-muted">${ICONS.square(13)}</span>`;

      const row = `
      <div class="tree-row">
        <div class="tree-row-left">
          ${renderTreeIndent(depth)}
          <button type="button" class="tree-chevron-btn" data-action="toggle-dir" data-dir="${esc(node.key)}" data-collapsed="${collapsed ? "1" : "0"}" aria-label="Toggle folder">
            ${collapsed ? ICONS.chevronRight(12) : ICONS.chevronDown(12)}
          </button>
          ${opts.selectable ? `
          <button type="button" class="tree-check-btn" data-action="toggle-dir-select" data-dir="${esc(node.key)}" title="Toggle all files in ${esc(node.key)}">
            ${checkIcon}
          </button>` : ""}
          <button type="button" class="tree-dir-btn" data-action="toggle-dir" data-dir="${esc(node.key)}" data-collapsed="${collapsed ? "1" : "0"}" title="${esc(node.key)}">
            <span class="${collapsed ? "text-muted" : "text-accent"}">${collapsed ? ICONS.folder(13) : ICONS.folderOpen(13)}</span>
            <span class="truncate">${esc(node.name)}</span>
          </button>
        </div>
        <span class="tree-meta">
          <span class="tree-count-pill">${opts.selectable ? `${selectedCount}/${total}` : `${total}`}</span>
        </span>
      </div>`;

      if (collapsed) return row;
      return row + renderFileTreeNodes(node.children, state, { ...opts, depth: depth + 1 });
    }

    const f = node.file;
    const checked = state.selectedFiles[f.path] !== undefined ? state.selectedFiles[f.path] : f.default_selected;
    const badge = fileTagBadge(f);
    const showExcluded = opts.selectable && !checked && f.category === "untracked_extra";

    return `
    <div class="tree-row">
      <div class="tree-row-left">
        ${renderTreeIndent(depth)}
        <span style="width:16px;flex-shrink:0"></span>
        ${opts.selectable ? `
        <button type="button" class="tree-check-btn" data-action="toggle-file" data-path="${esc(f.path)}" title="Select ${esc(f.path)}">
          <span class="${checked ? "text-accent" : "text-muted"}">${checked ? ICONS.checkSquare(13) : ICONS.square(13)}</span>
        </button>` : ""}
        <button type="button" class="tree-file-btn ${opts.selectable && !checked ? "is-dim" : ""}" data-action="open-file" data-path="${esc(f.path)}" title="${esc(f.path)}">
          <span class="text-muted">${ICONS.fileText(12)}</span>
          <span class="truncate">${esc(node.name)}</span>
        </button>
      </div>
      <span class="tree-meta">
        ${showExcluded ? '<span class="text-warn" style="font-size:10px">Excluded</span>' : ""}
        <span class="tree-tag ${badge.cls}">${badge.tag}</span>
      </span>
    </div>`;
  }).join("");
}

export function renderDeliverView(state: UiState): string {
  const data = state.data!;
  const active = data.active_iteration!;
  const files = active.files;
  const selectedFiles = files.filter((f) => {
    const cur = state.selectedFiles[f.path];
    return cur !== undefined ? cur : f.default_selected;
  });
  const canDeliver = selectedFiles.length > 0 && active.branch_guard_ok && !state.busyAction;
  const canPush = canDeliver && data.repo.has_remote;

  const inScopeFiles = files.filter((f) => f.category !== "untracked_extra");
  const extraFiles = files.filter((f) => f.category === "untracked_extra");
  const mainTree = buildCompactFileTree(inScopeFiles);
  const extraTree = buildCompactFileTree(extraFiles);
  const allDirKeys = [...collectTreeDirKeys(mainTree), ...collectTreeDirKeys(extraTree)];
  const hasCollapsedDir = (nodes: TreeNode[], depth = 0): boolean =>
    nodes.some((n) => n.kind === "dir" && (isDirCollapsed(state, n.key, depth, files.length) || hasCollapsedDir(n.children, depth + 1)));
  const anyCollapsed = hasCollapsedDir(mainTree) || hasCollapsedDir(extraTree);

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-row">
        <div class="headline-left">
          <span class="status-dot dot-ok"></span>
          <h2 class="headline-title">${active.waves.length > 1 ? `All ${active.waves.length} waves verified` : "Iteration verified"}</h2>
        </div>
        <span class="mono text-ok" style="font-size:11px">Fresh</span>
      </div>
      <p class="headline-desc">Snapshot matches <span class="mono">verify.md</span>. Review files below and deliver directly.</p>
    </div>

    <div class="card card-tree">
      <div class="card-head" style="padding-bottom:2px">
        <span class="micro-label">FILES TO COMMIT</span>
        <div class="tree-head-actions">
          ${allDirKeys.length ? `
          <button type="button" class="tree-ctrl-btn" data-action="${anyCollapsed ? "expand-all-dirs" : "collapse-all-dirs"}">
            ${anyCollapsed ? "Expand all" : "Collapse all"}
          </button>` : ""}
          <span class="mono text-secondary" style="font-size:11px">${selectedFiles.length} of ${files.length}</span>
        </div>
      </div>
      ${files.length ? `
      <div class="tree-scroll">
        ${renderFileTreeNodes(mainTree, state, { selectable: true, totalFiles: files.length })}
        ${extraFiles.length ? `
        <div class="tree-section-label">
          <span>Excluded / Untracked</span>
          <span class="mono">${extraFiles.length}</span>
        </div>
        ${renderFileTreeNodes(extraTree, state, { selectable: true, totalFiles: files.length })}` : ""}
      </div>` : '<div class="text-muted" style="padding:6px 0">No uncommitted files in working tree.</div>'}
    </div>

    <div class="btn-stack">
      <button type="button" class="btn-primary" data-action="deliver-push" ${!canPush ? "disabled" : ""} title="${data.repo.has_remote ? "Generate delivery.md, commit selected files, and push branch" : "No Git remote configured; use Commit Only"}">
        <span class="btn-primary-left">${ICONS.uploadCloud(15)}<span>${state.busyAction === "deliver-push" ? "Delivering & Pushing..." : "Deliver & Push Branch"}</span></span>
        <span class="btn-tag-on-accent">Local</span>
      </button>

      <div class="btn-row">
        <button type="button" class="btn-secondary" data-action="deliver-commit" ${!canDeliver ? "disabled" : ""}>
          <span class="text-secondary">${ICONS.gitCommit(13)}</span>
          <span class="text-secondary">${state.busyAction === "deliver-commit" ? "Committing..." : "Commit Only"}</span>
        </button>
        <button type="button" class="btn-secondary" data-action="baseline-create" ${!canDeliver ? "disabled" : ""}>
          <span class="text-secondary">${ICONS.bookmarkPlus(12)}</span>
          <span class="text-secondary">${state.busyAction === "baseline-create" ? "Saving..." : `Save ${esc(active.next_baseline_id)}`}</span>
        </button>
      </div>
    </div>
  </section>

  <div>
    ${renderAccordion(
      state,
      "verify-log",
      ICONS.terminal(13),
      "text-ok",
      "Verification summary",
      active.verify.overall || "Passed",
      `
      <div>${esc(active.verify.verdict_summary || "All G1 checks passed.")}</div>
      ${active.verify.unverified_summary && active.verify.unverified_summary !== "None."
        ? `<div class="text-warn">Unverified: ${esc(active.verify.unverified_summary)}</div>`
        : ""}
      `
    )}
    ${renderAccordion(
      state,
      "baselines",
      ICONS.shieldCheck(13),
      "text-muted",
      "Baselines & trace",
      `${active.baselines.length} saved`,
      active.baselines.length
        ? active.baselines.map((b) => `<div class="mono">${esc(b.id)} · ${esc(b.short_commit)} · ${esc(b.subject)}</div>`).join("")
        : `<div>No prior baselines yet (next: <span class="mono">${esc(active.next_baseline_id)}</span>).</div>`
    )}
  </div>`;
}

export function renderDriftView(state: UiState): string {
  const active = state.data!.active_iteration!;
  const isFailed = active.verify.overall === "Failed" || active.verify.overall === "Blocked";
  const driftFiles = active.verify.drift_files;
  const lastFail = active.trace.last_failed_command;
  const latestBaseline = [...active.baselines].reverse().find((b) => b.kind === "baseline");
  const rollbackTarget = latestBaseline ? latestBaseline.id : "base";

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-left">
        <span class="status-dot ${isFailed ? "dot-err" : "dot-warn"}"></span>
        <h2 class="headline-title">${isFailed ? "Verification failed" : "Needs re-verification"}</h2>
      </div>
      <p class="headline-desc">${
        isFailed
          ? esc(active.verify.issues_summary || "One or more verification checks failed. Repair and re-verify before delivery.")
          : `${driftFiles.length || "Code"} file(s) changed after verify. Delivery is paused until snapshot is green again.`
      }</p>
    </div>

    <div class="card card-warn">
      ${driftFiles.length ? `
      <div style="display:flex;flex-direction:column;gap:5px">
        <span class="micro-label text-warn">MODIFIED SINCE VERIFY</span>
        ${driftFiles.slice(0, 6).map((p) => `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <button type="button" class="mono file-link truncate" style="font-size:11px" data-action="open-file" data-path="${esc(p)}">${esc(p)}</button>
          <span class="text-secondary" style="font-size:11px">Changed</span>
        </div>`).join("")}
      </div>` : ""}

      ${driftFiles.length && (lastFail || active.verify.snapshot_error || isFailed) ? '<div class="divider-line"></div>' : ""}

      ${lastFail ? `
      <div style="display:flex;flex-direction:column;gap:4px">
        <span class="micro-label text-err">LAST FAILED CHECK</span>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
          <span class="mono truncate" style="font-size:11px">${esc(lastFail.cmd)}</span>
          <span class="mono text-err" style="font-size:10px;font-weight:600;flex-shrink:0">exit ${esc(lastFail.exit)}</span>
        </div>
      </div>` : `
      <div style="display:flex;flex-direction:column;gap:4px">
        <span class="micro-label text-err">SNAPSHOT / VERIFY DETAIL</span>
        <span class="text-secondary" style="font-size:11px">${esc(active.verify.snapshot_error || active.verify.verdict_summary || "Re-verification required.")}</span>
      </div>`}
    </div>

    <div class="btn-stack">
      ${state.canSendMessage ? `
      <button type="button" class="btn-primary" data-action="send-cmd" data-cmd="$sdd-run ${esc(active.num)}" ${state.busyAction ? "disabled" : ""}>
        <span class="btn-primary-left">${ICONS.wrench(14)}<span>Fix & Re-verify</span></span>
        <span class="btn-tag-on-accent">Agent</span>
      </button>

      <button type="button" class="btn-outline-full" data-action="send-cmd" data-cmd="$sdd-verify ${esc(active.num)}" ${state.busyAction ? "disabled" : ""}>
        <span class="btn-secondary-left"><span class="text-accent">${ICONS.sparkles(13)}</span><span>Re-run Verify Only</span></span>
        <span class="text-muted" style="font-size:11px">Agent</span>
      </button>` : ""}

      <button
        type="button"
        class="btn-outline-full ${state.confirmRollback ? "btn-danger-outline" : "plain"}"
        data-action="baseline-rollback"
        data-target="${esc(rollbackTarget)}"
        ${state.busyAction ? "disabled" : ""}
      >
        <span class="btn-secondary-left">
          ${ICONS.rotateCcw(13)}
          <span>${
            state.busyAction === "baseline-rollback"
              ? "Rolling back..."
              : state.confirmRollback
                ? `Confirm rollback to ${esc(rollbackTarget)} (backs up patch)`
                : `Discard edits & rollback to ${esc(rollbackTarget)}`
          }</span>
        </span>
        <span style="font-size:11px">${state.confirmRollback ? "Confirm" : "Local"}</span>
      </button>
    </div>
  </section>

  <div>
    ${renderAccordion(
      state,
      "drift-baselines",
      ICONS.bookmarkCheck(13),
      latestBaseline ? "text-ok" : "text-muted",
      latestBaseline ? `Saved baseline ${latestBaseline.id}` : "No saved baseline (base available)",
      latestBaseline ? latestBaseline.short_commit : active.base_commit || "-",
      active.baselines.length
        ? active.baselines.map((b) => `<div class="mono">${esc(b.id)} · ${esc(b.short_commit)} · ${esc(b.subject)}</div>`).join("")
        : `<div>Base commit: <span class="mono">${esc(active.base_commit || "HEAD")}</span></div>`
    )}
    ${renderAccordion(
      state,
      "drift-trace",
      ICONS.terminal(13),
      "text-muted",
      "Recent trace commands",
      `${active.trace.recent_commands.length} recent`,
      active.trace.recent_commands.length
        ? active.trace.recent_commands.map((c) => `
          <div style="display:flex;justify-content:space-between;gap:8px">
            <span class="mono truncate">${esc(c.cmd)}</span>
            <span class="mono ${c.exit === 0 ? "text-ok" : "text-err"}">exit ${esc(c.exit ?? "?")}</span>
          </div>`).join("")
        : "<div>No trace commands recorded yet.</div>"
    )}
  </div>`;
}

export function renderSwitcherDrawer(state: UiState): string {
  const data = state.data!;
  const q = state.switcherFilter.trim().toLowerCase();
  const match = (s: string) => !q || s.toLowerCase().includes(q);
  const activeId = data.active_iteration?.id || "";

  const activeItems = data.history.iterations.filter((it) => !it.delivered && match(`${it.id} ${it.title} ${it.branch}`));
  const deliveredItems = data.history.iterations.filter((it) => it.delivered && match(`${it.id} ${it.title} ${it.branch}`));
  const directItems = data.history.direct_records.filter((d) => match(`${d.slug} ${d.title} ${d.date}`));

  return `
  <div class="search-wrap">
    <div class="search-box">
      <span class="text-muted">${ICONS.search(13)}</span>
      <input
        class="search-input"
        type="text"
        data-input="switcher-filter"
        placeholder="Filter iterations or direct records..."
        value="${esc(state.switcherFilter)}"
      />
    </div>
  </div>

  <div class="sdd-scroll">
    <div class="history-block">
      <div class="micro-label">ACTIVE</div>
      ${activeItems.length ? activeItems.map((it) => `
      <button type="button" class="${it.id === activeId ? "switcher-active-card" : "hist-item"}" data-action="select-iteration" data-iteration="${esc(it.id)}">
        <span class="hist-item-col">
          <span style="display:flex;align-items:center;gap:6px">
            <span class="status-dot ${it.verify_result === "Passed" ? "dot-ok" : "dot-accent"}"></span>
            <span class="mono" style="font-size:12px;font-weight:600">${esc(it.id)}</span>
            <span class="${it.verify_result === "Passed" ? "text-ok" : "text-accent"}" style="font-size:10px">${esc(it.verify_result || it.status)}</span>
          </span>
          <span class="text-secondary truncate" style="font-size:12px">${esc(it.branch || it.title)} · ${it.tasks_done}/${it.tasks_total} tasks</span>
        </span>
        ${it.id === activeId ? `<span class="text-accent">${ICONS.check(14)}</span>` : ""}
      </button>`).join("") : '<div class="text-muted">No active undelivered iterations.</div>'}

      <div style="display:flex;align-items:center;justify-content:space-between;margin-top:4px">
        <span class="micro-label">DIRECT FIXES</span>
        <span class="mono text-muted" style="font-size:10px">.sdd/direct/</span>
      </div>
      <div>
        ${directItems.length ? directItems.map((d) => `
        <div class="hist-item">
          <button type="button" class="hist-item-col" data-action="open-file" data-path="${esc(d.file)}">
            <span class="mono" style="font-size:11px">${esc(d.date ? `${d.date} · ${d.slug.slice(11)}` : d.slug)}</span>
            <span class="text-secondary truncate" style="font-size:12px">${esc(d.title)}</span>
          </button>
        </div>`).join("") : '<div class="text-muted">No direct records found.</div>'}
      </div>

      <div class="micro-label" style="margin-top:4px">DELIVERED</div>
      <div>
        ${deliveredItems.length ? deliveredItems.map((it) => `
        <div class="hist-item">
          <button type="button" class="hist-item-col" data-action="select-iteration" data-iteration="${esc(it.id)}">
            <span class="mono" style="font-size:11px;font-weight:500">${esc(it.id)}</span>
            <span class="text-secondary truncate" style="font-size:12px">${esc(it.branch || it.title)}</span>
          </button>
          <button type="button" class="mini-btn" data-action="plan-open" data-iteration="${esc(it.id)}">
            <span>Plan</span>${ICONS.externalLink(10)}
          </button>
        </div>`).join("") : '<div class="text-muted">No delivered archive yet.</div>'}
      </div>
    </div>
  </div>

  <footer class="drawer-footer">
    <button type="button" class="btn-outline-full" data-action="open-new-iteration">
      <span class="btn-secondary-left"><span class="text-accent">${ICONS.plus(14)}</span><span>New Iteration & Branch</span></span>
      <span class="text-muted" style="font-size:11px">Local</span>
    </button>
  </footer>`;
}

export function renderStageReviewView(state: UiState, stageId: StageStep["id"]): string {
  const active = state.data!.active_iteration!;

  if (stageId === "plan") {
    const expectedPaths = Array.from(new Set(active.waves.flatMap((w) => w.tasks.flatMap((t) => t.expected_files))));
    const expectedItems: FileItem[] = expectedPaths.map((p) => ({
      path: p,
      git_status: "M",
      tracked: true,
      category: "code",
      in_expected: true,
      default_selected: true,
    }));

    return `
    <section class="main-block">
      <div class="headline-group">
        <div class="headline-row">
          <div class="headline-left">
            <span class="status-dot dot-ok"></span>
            <h2 class="headline-title">Plan approved (${active.waves.length} wave${active.waves.length > 1 ? "s" : ""})</h2>
          </div>
          <span class="mono text-ok" style="font-size:11px">${active.blocking_decisions_count} blockers</span>
        </div>
        ${active.problem_summary ? `<p class="headline-desc">${cleanMd(active.problem_summary)}</p>` : ""}
      </div>

      <div class="card">
        <div class="card-head">
          <span class="micro-label">APPROVED WAVES</span>
          <span class="mono text-muted" style="font-size:11px">Click to inspect spec</span>
        </div>
        ${active.waves.map((w, idx) => `
        <button type="button" class="list-row check-row ${idx === 0 ? "" : ""}" data-action="open-file" data-path="${esc(w.file)}" title="Open ${esc(w.file)}">
          <span class="list-row-left">
            <span class="text-ok">${w.locked ? ICONS.lock(13) : ICONS.checkCircle(13)}</span>
            <span class="mono" style="font-size:11px;font-weight:600">${esc(w.plan_id)}</span>
            <span class="text-secondary truncate" style="font-size:12px">${esc(w.title)}</span>
          </span>
          <span class="mono text-muted" style="font-size:10px;flex-shrink:0">${esc(w.status)} · ${w.tasks_done}/${w.tasks_total}</span>
        </button>`).join("")}
      </div>

      <div class="btn-row">
        <button type="button" class="btn-secondary" data-action="plan-open" data-iteration="${esc(active.id)}">
          <span class="text-accent">${ICONS.externalLink(12)}</span>
          <span>Open Plan View</span>
        </button>
        ${active.plan_index_path ? `
        <button type="button" class="btn-secondary" data-action="open-file" data-path="${esc(active.plan_index_path)}">
          <span class="text-secondary">${ICONS.fileText(12)}</span>
          <span class="text-secondary">plan-index.md</span>
        </button>` : ""}
      </div>
    </section>

    <div>
      ${renderAccordion(
        state,
        "rev-plan-impact",
        ICONS.fileDiff(13),
        "text-muted",
        "Planned impact surface",
        `${expectedItems.length} files`,
        expectedItems.length
          ? `<div class="tree-scroll-inline">${renderFileTreeNodes(buildCompactFileTree(expectedItems), state, { selectable: false, totalFiles: expectedItems.length })}</div>`
          : "<div>No expected files parsed.</div>"
      )}
    </div>`;
  }

  if (stageId === "implement") {
    const done = active.tasks_summary.done;
    const total = active.tasks_summary.total;
    const pct = total > 0 ? Math.round((done / total) * 100) : 100;

    return `
    <section class="main-block">
      <div style="display:flex;flex-direction:column;gap:8px">
        <div class="headline-row">
          <div class="headline-left">
            <span class="status-dot dot-ok"></span>
            <h2 class="headline-title">Implementation summary</h2>
          </div>
          <span class="mono text-ok" style="font-size:12px">${done} / ${total} tasks</span>
        </div>
        <div class="progress-track"><div class="progress-fill" style="width:${pct}%;background:var(--sdd-ok)"></div></div>
      </div>

      <div class="card card-tree">
        <div class="card-head" style="padding-bottom:2px">
          <span class="micro-label">ALL WAVE TASKS</span>
          <span class="mono text-secondary" style="font-size:11px">${active.waves.length} waves</span>
        </div>
        <div class="tree-scroll" style="max-height:300px">
          ${active.waves.map((w) => `
          <div style="padding:4px 2px 2px">
            <button type="button" class="tree-dir-btn" style="padding:3px 4px" data-action="open-file" data-path="${esc(w.file)}" title="Open ${esc(w.file)}">
              <span class="mono text-accent" style="font-weight:600">${esc(w.plan_id)}</span>
              <span class="truncate">${esc(w.title)}</span>
              <span class="tree-count-pill" style="margin-left:auto">${w.tasks_done}/${w.tasks_total}</span>
            </button>
            ${w.tasks.map((t) => `
            <div class="tree-row" style="padding-left:14px">
              <span class="tree-row-left">
                <span class="${t.done ? "text-ok" : "text-muted"}">${t.done ? ICONS.checkCircle(13) : ICONS.circle(13)}</span>
                <span class="mono text-muted" style="font-size:11px;font-weight:600">${esc(t.id)}</span>
                <span class="truncate" style="font-size:11px">${cleanMd(t.title)}</span>
              </span>
            </div>`).join("")}
          </div>`).join("")}
        </div>
      </div>
    </section>

    <div>
      ${renderAccordion(
        state,
        "rev-impl-files",
        ICONS.fileDiff(13),
        "text-muted",
        "Modified files in worktree",
        `${active.files.length} files`,
        active.files.length
          ? `<div class="tree-scroll-inline">${renderFileTreeNodes(buildCompactFileTree(active.files), state, { selectable: false, totalFiles: active.files.length })}</div>`
          : "<div>Working tree is clean.</div>"
      )}
      ${renderAccordion(
        state,
        "rev-impl-trace",
        ICONS.terminal(13),
        "text-muted",
        "Recent trace commands",
        `${active.trace.recent_commands.length} recent`,
        active.trace.recent_commands.length
          ? active.trace.recent_commands.map((c) => `
            <div style="display:flex;justify-content:space-between;gap:8px">
              <span class="mono truncate">${esc(c.cmd)}</span>
              <span class="mono ${c.exit === 0 ? "text-ok" : "text-err"}">exit ${esc(c.exit ?? "?")}</span>
            </div>`).join("")
          : "<div>No trace commands recorded yet.</div>"
      )}
    </div>`;
  }

  // stageId === "verify"
  const v = active.verify;
  const g1 = v.g1_checklist || [];
  const unver = v.unverified_items || [];
  const isPass = v.overall === "Passed";

  return `
  <section class="main-block">
    <div class="headline-group">
      <div class="headline-row">
        <div class="headline-left">
          <span class="status-dot ${isPass ? "dot-ok" : "dot-warn"}"></span>
          <h2 class="headline-title">Verification ${esc(v.overall || "Summary")}</h2>
        </div>
        <span class="mono ${v.snapshot_fresh ? "text-ok" : "text-warn"}" style="font-size:11px">${
          v.snapshot_fresh ? "Fresh" : "Stale"
        } · ${esc(v.execution || "Complete")}</span>
      </div>
      <p class="headline-desc">${cleanMd(v.verdict_summary || "Verification complete.")}</p>
    </div>

    ${g1.length ? `
    <div class="card card-tree">
      <div class="card-head" style="padding-bottom:2px">
        <span class="micro-label">G1 CHECKLIST</span>
        <span class="mono text-ok" style="font-size:11px">${g1.filter((x) => x.done).length} / ${g1.length} passed</span>
      </div>
      <div class="tree-scroll" style="max-height:250px">
        ${g1.map((item) => `
        <div class="g1-row">
          <span class="${item.done ? "text-ok" : "text-err"}" style="margin-top:2px">${item.done ? ICONS.checkCircle(13) : ICONS.xCircle(13)}</span>
          <div class="g1-body">
            <div style="display:flex;align-items:center;gap:6px">
              <span class="mono" style="font-size:11px;font-weight:600">${esc(item.id)}${item.check_id ? ` · ${esc(item.check_id)}` : ""}</span>
              <span class="pill ${item.done ? "pill-ok" : "pill-err"}">${esc(item.status)}</span>
            </div>
            <div class="g1-detail">${cleanMd(item.detail)}</div>
          </div>
        </div>`).join("")}
      </div>
    </div>` : ""}

    ${unver.length ? `
    <div class="card card-warn">
      <span class="micro-label text-warn">UNVERIFIED / MANUAL CHECKS</span>
      ${unver.map((u) => `<div class="g1-detail">${cleanMd(u)}</div>`).join("")}
    </div>` : ""}

    ${v.path ? `
    <button type="button" class="btn-outline-full" data-action="open-file" data-path="${esc(v.path)}">
      <span class="btn-secondary-left"><span class="text-secondary">${ICONS.fileText(13)}</span><span>Open verify.md</span></span>
      <span class="text-muted" style="font-size:11px">Preview</span>
    </button>` : ""}
  </section>

  <div>
    ${renderAccordion(
      state,
      "rev-verify-trace",
      ICONS.terminal(13),
      "text-muted",
      "Recent trace commands",
      `${active.trace.recent_commands.length} recent`,
      active.trace.recent_commands.length
        ? active.trace.recent_commands.map((c) => `
          <div style="display:flex;justify-content:space-between;gap:8px">
            <span class="mono truncate">${esc(c.cmd)}</span>
            <span class="mono ${c.exit === 0 ? "text-ok" : "text-err"}">exit ${esc(c.exit ?? "?")}</span>
          </div>`).join("")
        : "<div>No trace commands recorded yet.</div>"
    )}
  </div>`;
}

export function renderApp(state: UiState): string {
  if (!state.data) {
    return `
    <header class="top-header">
      <div class="top-title">Gantry SDD</div>
    </header>
    <div class="main-block">
      <div class="headline-title">${state.loading ? "Loading repository status..." : "Unable to load status"}</div>
      ${state.toast ? `<p class="headline-desc text-err">${esc(state.toast.text)}</p>` : ""}
      <button type="button" class="btn-outline-full" data-action="refresh">Retry</button>
    </div>`;
  }

  const toastHtml = state.toast ? `
  <div class="toast-banner ${state.toast.tone}">
    <span class="truncate">${esc(state.toast.text)}</span>
    <button type="button" data-action="dismiss-toast" aria-label="Dismiss">&times;</button>
  </div>` : "";

  const hintHtml = renderActiveRepoHintBanner(state);
  const guardHtml = renderDispatchGuardBanner(state);

  if (state.repoPickerOpen) {
    return `${renderTopHeader(state)}${toastHtml}${renderRepoPicker(state)}`;
  }

  if (state.switcherOpen) {
    return `${renderTopHeader(state)}${hintHtml}${toastHtml}${renderSwitcherDrawer(state)}`;
  }

  const data = state.data;
  if (data.view_state === "not_sdd" || data.view_state === "outdated_sdd") {
    return `
    ${renderTopHeader(state)}
    ${hintHtml}
    ${guardHtml}
    ${toastHtml}
    <main class="sdd-scroll">${renderOnboardingView(state)}</main>`;
  }

  const effectiveView = state.forceIdleCreate || !data.active_iteration ? "idle" : data.view_state;
  const active = data.active_iteration;

  let liveStage: StageStep["id"] | null = null;
  let inspectTarget: StageStep["id"] | null = null;
  if (effectiveView !== "idle" && active) {
    liveStage = getLiveStageId(active.stages);
    if (state.inspectStage && state.inspectStage !== liveStage) {
      const stepObj = active.stages.find((s) => s.id === state.inspectStage);
      if (stepObj && stepObj.state !== "pending") {
        inspectTarget = state.inspectStage;
      }
    }
  }

  const stageRailHtml = effectiveView !== "idle" && active
    ? renderStageRail(active.stages, effectiveView, inspectTarget)
    : "";

  const stageLabels: Record<StageStep["id"], string> = {
    plan: "Plan",
    implement: "Implement",
    verify: "Verify",
    delivery: "Delivery",
  };

  const reviewBannerHtml = inspectTarget && liveStage
    ? `
    <div class="review-banner">
      <span class="review-banner-left">
        <span class="text-accent">${ICONS.eye(12)}</span>
        <span class="truncate">Reviewing <strong>${stageLabels[inspectTarget]}</strong> <span class="text-muted">(read-only)</span></span>
      </span>
      <button type="button" class="review-back-btn" data-action="exit-inspect">
        <span>Back to ${stageLabels[liveStage]}</span>
        ${ICONS.arrowRight(11)}
      </button>
    </div>`
    : "";

  let bodyHtml = "";
  if (effectiveView === "idle") {
    bodyHtml = renderIdleView(state);
  } else if (inspectTarget) {
    bodyHtml = renderStageReviewView(state, inspectTarget);
  } else if (effectiveView === "plan_review") {
    bodyHtml = renderPlanReviewView(state);
  } else if (effectiveView === "running") {
    bodyHtml = renderLiveRunView(state);
  } else if (effectiveView === "verified") {
    bodyHtml = renderDeliverView(state);
  } else {
    bodyHtml = renderDriftView(state);
  }

  return `
  ${renderTopHeader(state)}
  ${hintHtml}
  ${stageRailHtml}
  ${reviewBannerHtml}
  ${guardHtml}
  ${toastHtml}
  <main class="sdd-scroll">${bodyHtml}</main>`;
}
