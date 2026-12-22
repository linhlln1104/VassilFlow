import type {
  ManualWorkItemStatus,
  WorkHistoryEntry,
  WorkItem,
  WorkItemPriority,
  WorkItemStatus,
  WorkUsage,
} from "./types";

/** The board's columns, left to right. Cancelled shows only when asked for. */
export const BOARD_COLUMNS: readonly WorkItemStatus[] = [
  "backlog",
  "todo",
  "in_progress",
  "in_review",
  "blocked",
  "done",
];

export const ALL_COLUMNS: readonly WorkItemStatus[] = [
  ...BOARD_COLUMNS,
  "cancelled",
];

/** Columns a person may drop a card into; the board service owns the rest. */
export const MANUAL_STATUSES: readonly ManualWorkItemStatus[] = [
  "backlog",
  "todo",
  "done",
  "cancelled",
];

export const PRIORITIES: readonly WorkItemPriority[] = [
  "urgent",
  "high",
  "medium",
  "low",
];

/** Phases during which the board is driving the item. */
const ACTIVE_PHASES = new Set([
  "queued",
  "starting",
  "working",
  "reviewing",
  "planning",
  "replanning",
]);

/** Fast polling while the board drives an item, none otherwise. */
export const WORK_BOARD_ACTIVE_POLL_MS = 5000;

export type BoardFilter = "all" | "agents" | "teams" | "mine";

export function isManualStatus(status: string): status is ManualWorkItemStatus {
  return (MANUAL_STATUSES as readonly string[]).includes(status);
}

/**
 * True while the board works on the item: a running task, or any phase
 * (subtask phases such as "subtask VF-3" included).
 */
export function isItemActive(item: Pick<WorkItem, "running" | "phase">) {
  return item.running === true || Boolean(item.phase);
}

export function isActivePhase(phase: string | null | undefined): boolean {
  if (!phase) return false;
  // "subtask VF-3", or "subtasks VF-3, VF-4" when several run at once.
  return ACTIVE_PHASES.has(phase) || /^subtasks? /.test(phase);
}

/** The list polls every few seconds while any item has a phase. */
export function workItemsRefetchInterval(
  items: readonly Pick<WorkItem, "running" | "phase">[] | undefined,
): number | false {
  return (items ?? []).some(isItemActive) ? WORK_BOARD_ACTIVE_POLL_MS : false;
}

/**
 * Whether a card may be dropped on `target`. The server accepts only the
 * manual columns, refuses any edit while the item runs, and a subtask moves
 * with its parent.
 */
export function canDropOn(
  item: Pick<WorkItem, "status" | "running" | "phase" | "parent_id">,
  target: WorkItemStatus,
): boolean {
  if (item.parent_id) return false;
  if (!isManualStatus(target)) return false;
  if (item.status === target) return false;
  return !isItemActive(item);
}

/** Start needs a top-level, idle item in a startable column with an agent or team. */
export function canStart(
  item: Pick<
    WorkItem,
    "status" | "running" | "phase" | "parent_id" | "assignee_kind" | "assignee"
  >,
): boolean {
  if (item.parent_id) return false;
  if (isItemActive(item)) return false;
  if (!["backlog", "todo", "blocked"].includes(item.status)) return false;
  return (
    (item.assignee_kind === "agent" || item.assignee_kind === "team") &&
    Boolean(item.assignee)
  );
}

export function canStop(
  item: Pick<WorkItem, "running" | "phase" | "parent_id">,
): boolean {
  return !item.parent_id && isItemActive(item);
}

export function isWaitingForUser(
  item: Pick<WorkItem, "status" | "waiting_on">,
): boolean {
  return item.status === "blocked" && item.waiting_on === "user";
}

export function matchesBoardFilter(
  item: Pick<WorkItem, "assignee_kind">,
  filter: BoardFilter,
): boolean {
  switch (filter) {
    case "agents":
      return item.assignee_kind === "agent";
    case "teams":
      return item.assignee_kind === "team";
    case "mine":
      return item.assignee_kind === "user";
    default:
      return true;
  }
}

/** Milliseconds of an ISO time; missing or malformed times sort as oldest. */
export function timeOf(value: string | null | undefined): number {
  const parsed = value ? Date.parse(value) : Number.NaN;
  return Number.isNaN(parsed) ? 0 : parsed;
}

function compareCards(a: WorkItem, b: WorkItem): number {
  if (a.position !== b.position) return a.position - b.position;
  return timeOf(b.updated_at) - timeOf(a.updated_at);
}

/**
 * Groups top-level items into their columns. Subtasks stay off the board;
 * they show inside their parent's sheet and progress count.
 */
export function groupItemsIntoColumns(
  items: readonly WorkItem[],
  filter: BoardFilter = "all",
): Record<WorkItemStatus, WorkItem[]> {
  const columns = Object.fromEntries(
    ALL_COLUMNS.map((status) => [status, [] as WorkItem[]]),
  ) as Record<WorkItemStatus, WorkItem[]>;
  for (const item of items) {
    if (item.parent_id) continue;
    if (!matchesBoardFilter(item, filter)) continue;
    const column = columns[item.status];
    if (column) column.push(item);
  }
  for (const status of ALL_COLUMNS) {
    columns[status].sort(compareCards);
  }
  return columns;
}

/**
 * Done count of an item's subtasks, or null when it has none. A new plan
 * cancels the subtasks it replaces, so cancelled ones are not work to do.
 */
export function subtaskProgress(
  parentId: string,
  items: readonly Pick<WorkItem, "parent_id" | "status">[],
): { done: number; total: number } | null {
  let done = 0;
  let total = 0;
  for (const item of items) {
    if (item.parent_id !== parentId || item.status === "cancelled") continue;
    total += 1;
    if (item.status === "done") done += 1;
  }
  return total > 0 ? { done, total } : null;
}

/** Position that places a dropped card at the end of its new column. */
export function positionAfter(column: readonly Pick<WorkItem, "position">[]) {
  let max = 0;
  for (const item of column) {
    if (item.position > max) max = item.position;
  }
  return max + 1;
}

/** The changed-file paths of a history entry; malformed values count as none. */
export function changedFiles(entry: Pick<WorkHistoryEntry, "changed">) {
  return Array.isArray(entry.changed)
    ? entry.changed.filter((path): path is string => typeof path === "string")
    : [];
}

/** "52K"; malformed counts read as zero. */
export function formatTokens(value: number, locale: string): string {
  return new Intl.NumberFormat(locale, { notation: "compact" }).format(
    Number.isFinite(value) ? value : 0,
  );
}

/** The models of an item's runs, most tokens first; null before any run. */
export function usageModels(
  usage: WorkUsage | null | undefined,
  unknown: string,
): string | null {
  if (!usage || !Array.isArray(usage.models) || usage.models.length === 0)
    return null;
  return usage.models.map((entry) => entry.model ?? unknown).join(", ");
}

export function excerpt(text: string | null | undefined, max = 280): string {
  const trimmed = (text ?? "").trim();
  if (trimmed.length <= max) return trimmed;
  return `${trimmed.slice(0, max - 1).trimEnd()}…`;
}

/** History newest first, ignoring entries without a kind. */
export function historyNewestFirst(
  history: readonly WorkHistoryEntry[] | null | undefined,
): WorkHistoryEntry[] {
  return (history ?? [])
    .filter((entry) => entry && typeof entry.kind === "string")
    .slice()
    .reverse();
}

/** Select value for "nobody"; Radix Select rejects an empty value. */
export const NONE_VALUE = "__none__";

export type AssigneeChoice =
  | { kind: null; assignee: null }
  | { kind: "user"; assignee: string }
  | { kind: "agent"; assignee: string }
  | { kind: "team"; assignee: string };

/** Encodes an assignee for one Select that lists me, agents and teams. */
export function encodeAssignee(
  kind: WorkItem["assignee_kind"],
  assignee: string | null,
): string {
  if (!kind || !assignee) return NONE_VALUE;
  if (kind === "user") return "user";
  return `${kind}:${assignee}`;
}

/** The reverse of `encodeAssignee`; `userId` fills in the "me" choice. */
export function decodeAssignee(value: string, userId: string): AssigneeChoice {
  if (value === "user") return { kind: "user", assignee: userId };
  const at = value.indexOf(":");
  if (at > 0) {
    const kind = value.slice(0, at);
    const assignee = value.slice(at + 1);
    if (assignee && (kind === "agent" || kind === "team")) {
      return { kind, assignee };
    }
  }
  return { kind: null, assignee: null };
}

/**
 * The name shown for an item's assignee: the agent's display name or the
 * team's name, falling back to the raw identifier when the list has not
 * loaded or the agent or team is gone.
 */
export function assigneeName(
  item: Pick<WorkItem, "assignee_kind" | "assignee">,
  agentNames: ReadonlyMap<string, string>,
  teamNames: ReadonlyMap<string, string>,
): string | null {
  if (!item.assignee_kind || !item.assignee) return null;
  if (item.assignee_kind === "agent") {
    return agentNames.get(item.assignee) ?? item.assignee;
  }
  if (item.assignee_kind === "team") {
    return teamNames.get(item.assignee) ?? item.assignee;
  }
  return null;
}

export type RosterSort = "last_activity" | "runs";

/** Roster order: most recent activity first (never-run agents last), or most runs. */
export function sortRoster<
  T extends { name: string; runs: number; last_run_at: string | null },
>(agents: readonly T[], sort: RosterSort): T[] {
  return [...agents].sort((a, b) => {
    if (sort === "runs" && a.runs !== b.runs) return b.runs - a.runs;
    const byTime = timeOf(b.last_run_at) - timeOf(a.last_run_at);
    if (byTime !== 0) return byTime;
    return a.name.localeCompare(b.name);
  });
}

export function matchesRosterQuery(
  agent: { name: string; display_name: string; description: string },
  query: string,
): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [agent.name, agent.display_name, agent.description].some((value) =>
    (value ?? "").toLowerCase().includes(needle),
  );
}

/** Inbox entries newest first; entries without a time go last. */
export function sortInboxEntries<T extends { updated_at: string | null }>(
  entries: readonly T[],
): T[] {
  return [...entries].sort(
    (a, b) => timeOf(b.updated_at) - timeOf(a.updated_at),
  );
}
