import { foldText } from "../agents/naming";

import type {
  AgentTeam,
  InboxEntry,
  WorkBase,
  ManualWorkItemStatus,
  WorkChecks,
  WorkCheckState,
  WorkHistoryEntry,
  WorkItem,
  WorkItemDetail,
  WorkItemPriority,
  WorkItemStatus,
  WorkItemUpdatePayload,
  WorkLeftPoint,
  WorkPageError,
  WorkPoint,
  WorkResultPoint,
  WorkStop,
  WorkUsage,
  WorkWaitingOn,
} from "./types";

/** The built-in agent. It always exists and is not in the roster. */
export const DEFAULT_AGENT = "lead_agent";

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
  "checking",
  "planning",
  "replanning",
]);

/** Fast polling while the board drives an item. */
export const WORK_BOARD_ACTIVE_POLL_MS = 5000;

/** The open board looks for new proposals while nothing runs. */
export const WORK_BOARD_IDLE_POLL_MS = 15_000;

/** The sidebar's inbox count refreshes calmly; board actions refresh it at once. */
export const WORK_INBOX_POLL_MS = 30_000;

/** The board with this item opened. */
export function pathOfWorkItem(itemId: string): string {
  return `/workspace/work?item=${encodeURIComponent(itemId)}`;
}

/** The same item without leaving the inbox. */
export function pathOfInboxItem(itemId: string): string {
  return `/workspace/work/inbox?item=${encodeURIComponent(itemId)}`;
}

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
  // "subtask VF-3", or "subtasks VF-3, VF-4" when several run at once, or
  // "tidy VF-3" while the rare faults of merged subtasks are fixed.
  return ACTIVE_PHASES.has(phase) || /^(subtasks?|tidy) /.test(phase);
}

/** Items are read every few seconds while any of them has a phase. */
export function workItemsRefetchInterval(
  items: readonly Pick<WorkItem, "running" | "phase">[] | undefined,
): number | false {
  return (items ?? []).some(isItemActive) ? WORK_BOARD_ACTIVE_POLL_MS : false;
}

/** The unfinished items that this one builds on. */
export function openBases(item: Pick<WorkItem, "waits_for">): WorkBase[] {
  return (item.waits_for ?? []).filter(({ state }) => state === "open");
}

export function baseKeys(bases: readonly Pick<WorkBase, "key">[]): string {
  return bases.map(({ key }) => key).join(", ");
}

/** What a blocked item waits for; null when it waits for nobody. */
export function waitOf(
  item: Pick<WorkItem, "status" | "waiting_on" | "waits_for">,
): WorkWaitingOn | null {
  if (item.status !== "blocked") return null;
  switch (item.waiting_on) {
    case "approval":
    case "acceptance":
    case "subtask":
      return item.waiting_on;
    case "items":
      // With nothing left to wait for it did not start, so its owner has to.
      return openBases(item).length > 0 ? "items" : "user";
    default:
      return "user";
  }
}

type MovableItem = Pick<
  WorkItem,
  "status" | "running" | "phase" | "parent_id" | "waiting_on" | "waits_for"
>;

/**
 * Whether a card may be dropped on `target`. The server accepts only the
 * manual columns, refuses any edit while the item runs, and a subtask moves
 * with its parent. A finished result is accepted, redone or dropped with its
 * own buttons, and a proposal that never ran cannot count as done.
 */
export function canDropOn(item: MovableItem, target: WorkItemStatus): boolean {
  if (item.parent_id) return false;
  if (!isManualStatus(target)) return false;
  if (item.status === target) return false;
  const wait = waitOf(item);
  if (wait === "acceptance") return false;
  if (wait === "items") return target === "backlog" || target === "cancelled";
  if (wait === "approval" && target === "done") return false;
  return !isItemActive(item);
}

/** Whether any column takes the card. */
export function canDrag(item: MovableItem): boolean {
  return MANUAL_STATUSES.some((status) => canDropOn(item, status));
}

/** Whether the user can drop the item now. Its board service refuses the others. */
export function canCancel(item: StartableItem): boolean {
  return itemActions(item).decline || canDropOn(item, "cancelled");
}

/** Finished subtasks have no cards of their own while their item is open. */
export function doneSubtasks(
  parentId: string,
  items: readonly WorkItem[],
): number {
  return items.filter(
    (item) => item.parent_id === parentId && item.status === "done",
  ).length;
}

/** The other items that wait for the result of one of these. */
export function itemsWaitingFor(
  ids: ReadonlySet<string>,
  items: readonly WorkItem[],
): WorkItem[] {
  return items.filter(
    (item) =>
      !ids.has(item.id) &&
      waitOf(item) === "items" &&
      openBases(item).some(({ id }) => ids.has(id)),
  );
}

/**
 * A test for the words of a search, or undefined when there are none. It reads
 * only what a card shows, because a whole filtered column can be deleted.
 */
export function searchWork(
  query: string,
  nameOf: (item: WorkItem) => string | null,
): ((item: WorkItem) => boolean) | undefined {
  const words = foldText(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return undefined;
  return (item) => {
    const text = foldText([item.key, item.title, nameOf(item) ?? ""].join(" "));
    return words.every((word) => text.includes(word));
  };
}

/** The column that shows an item. One that waits for other items needs nothing from the user. */
export function columnOf(item: WorkItem): WorkItemStatus {
  return waitOf(item) === "items" ? "todo" : item.status;
}

/** A part as its item stands: one that stopped goes on when the item, which waits for other work, does. */
export function partOf(parent: WorkItem, part: WorkItem): WorkItem {
  return part.status === "blocked" && waitOf(parent) === "items"
    ? {
        ...part,
        waiting_on: "items",
        waits_for: parent.waits_for,
        can_take: false,
      }
    : part;
}

type StartableItem = MovableItem &
  Pick<WorkItem, "assignee_kind" | "assignee"> &
  Partial<Pick<WorkItem, "history">>;

/**
 * Start needs a top-level, idle item in a startable column with an agent or
 * team. Starting a proposal approves it; a result that waits for acceptance is
 * accepted or redone instead.
 */
export function canStart(item: StartableItem): boolean {
  if (item.parent_id) return false;
  if (isItemActive(item)) return false;
  if (!["backlog", "todo", "blocked"].includes(item.status)) return false;
  if (waitOf(item) === "acceptance") return false;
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

export interface WorkItemActionSet {
  /** Approve a proposal and run it. */
  approve: boolean;
  /** Run an item that is not a proposal, or run it again. */
  start: boolean;
  /** Run an item now that waits for others, without their results. */
  runNow: boolean;
  stop: boolean;
  /** Take over the result. */
  accept: boolean;
  /** Run again with the user's notes, or with the answer to a question. */
  redo: boolean;
  /** Drop a proposal, a result, or work that waits for other work. */
  decline: boolean;
}

/** What the user can do with an item in its present state. */
export function itemActions(item: StartableItem): WorkItemActionSet {
  const idle = !item.parent_id && !isItemActive(item);
  const wait = idle ? waitOf(item) : null;
  const startable = canStart(item);
  return {
    approve: startable && wait === "approval",
    start: startable && wait !== "approval" && wait !== "items",
    runNow: startable && wait === "items",
    stop: canStop(item),
    accept: wait === "acceptance",
    redo: wait !== null && wait !== "approval" && wait !== "items",
    decline:
      wait === "approval" ||
      wait === "acceptance" ||
      wait === "items" ||
      (wait === "user" &&
        workStop({ ...item, history: item.history ?? null })?.code ===
          "base_gone"),
  };
}

/** A closed item: its subtasks show only on request. */
export function isFinished(item: Pick<WorkItem, "status">): boolean {
  return item.status === "done" || item.status === "cancelled";
}

const MAX_TITLE = 120;

/** What the user typed as one text, as the title and description of an item. */
export function draftOfWork(text: string): {
  title: string;
  description: string;
} {
  const trimmed = text.trim();
  const [first = ""] = trimmed.split("\n", 1);
  return first.length === trimmed.length && trimmed.length <= MAX_TITLE
    ? { title: trimmed, description: "" }
    : { title: excerpt(first, MAX_TITLE), description: trimmed };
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
 * Groups items into their columns. With `showSubtasks`, a subtask is a card of
 * its own while it and its parent are open. The parent stands for its finished
 * subtasks, and a finished or dropped parent for all of them, unless the user
 * `opened` it: then the finished ones come right after it. The others come
 * after the parent too, or first in a column that the parent is not in.
 *
 * A subtask passes the filter with its parent. A search also finds a parent by
 * its subtasks, and then shows those that it found.
 */
export function groupItemsIntoColumns(
  items: readonly WorkItem[],
  filter: BoardFilter = "all",
  {
    showSubtasks = false,
    opened,
    matches,
  }: {
    showSubtasks?: boolean;
    opened?: ReadonlySet<string>;
    matches?: (item: WorkItem) => boolean;
  } = {},
): Record<WorkItemStatus, WorkItem[]> {
  const columns = Object.fromEntries(
    ALL_COLUMNS.map((status) => [status, [] as WorkItem[]]),
  ) as Record<WorkItemStatus, WorkItem[]>;
  for (const item of items) {
    if (item.parent_id) continue;
    if (!matchesBoardFilter(item, filter)) continue;
    if (
      matches &&
      !matches(item) &&
      !subtasksOf(item.id, items).some(matches)
    ) {
      continue;
    }
    const column = columns[columnOf(item)];
    if (column) column.push(item);
  }
  for (const status of ALL_COLUMNS) {
    columns[status].sort(compareCards);
  }

  const shows = (parent: WorkItem, part: WorkItem): boolean => {
    if (matches && !matches(parent)) return matches(part);
    if (isFinished(parent) || part.status === "done") {
      return opened?.has(parent.id) === true;
    }
    return showSubtasks;
  };
  const parents = ALL_COLUMNS.flatMap((status) => columns[status]);
  // Placed last to first, so that the first parent's subtasks end up on top.
  for (const parent of parents.reverse()) {
    const home = columnOf(parent);
    const parts = subtasksOf(parent.id, items)
      .filter((part) => shows(parent, part))
      .map((part) => partOf(parent, part));
    const placeOf = (part: WorkItem) =>
      part.status === "done" ? home : columnOf(part);
    for (const status of ALL_COLUMNS) {
      const column = columns[status];
      column.splice(
        column.indexOf(parent) + 1,
        0,
        ...parts.filter((part) => placeOf(part) === status),
      );
    }
  }
  return columns;
}

/** An item's subtasks in the order of its plan. */
export function subtasksOf(
  parentId: string,
  items: readonly WorkItem[],
): WorkItem[] {
  return items
    .filter((item) => item.parent_id === parentId)
    .sort((a, b) => a.position - b.position || a.number - b.number);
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

/** The strings of a list; malformed values count as none. */
export function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((entry): entry is string => typeof entry === "string")
    : [];
}

/** The changed-file paths of a history entry. */
export function changedFiles(entry: Pick<WorkHistoryEntry, "changed">) {
  return stringList(entry.changed);
}

const textOf = (value: unknown) => (typeof value === "string" ? value : "");

const countOf = (value: unknown) =>
  typeof value === "number" && value > 0 ? Math.floor(value) : 0;

/** The keys of the items that a `waits` entry names. */
export function waitedKeys(entry: Pick<WorkHistoryEntry, "items">): string {
  return recordsOf(entry.items)
    .map(({ key }) => textOf(key))
    .filter(Boolean)
    .join(", ");
}

function recordsOf(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value)
    ? value.filter(
        (entry): entry is Record<string, unknown> =>
          typeof entry === "object" && entry !== null,
      )
    : [];
}

/** The points of a review; entries that say nothing are left out. */
export function workPoints(value: unknown): WorkPoint[] {
  return recordsOf(value)
    .map((raw) => ({
      kind: textOf(raw.kind),
      file: textOf(raw.file),
      problem: textOf(raw.problem),
      proof: textOf(raw.proof),
      fix: textOf(raw.fix),
      ...(textOf(raw.when) && { when: textOf(raw.when) }),
    }))
    .filter(({ problem, proof, fix }) =>
      [problem, proof, fix].some((text) => text.trim()),
    );
}

const CHECK_STATES: readonly WorkCheckState[] = ["passed", "failed", "not_run"];

/** An unknown state counts as not run: it must not read as a pass. */
const checkState = (value: unknown): WorkCheckState =>
  CHECK_STATES.find((state) => state === value) ?? "not_run";

const pageErrors = (value: unknown): WorkPageError[] =>
  recordsOf(value).map(({ page, text }) => ({
    page: textOf(page),
    text: textOf(text),
  }));

/** The server's run of a result; null on entries that have none. */
export function readChecks(value: unknown): WorkChecks | null {
  const [raw] = recordsOf([value]);
  const [tests] = recordsOf([raw?.tests]);
  if (!tests) return null;
  const [pages] = recordsOf([raw?.pages]);
  return {
    tests: {
      state: checkState(tests.state),
      why: textOf(tests.why),
      detail: textOf(tests.detail),
      folder: textOf(tests.folder),
      passed: countOf(tests.passed),
      failed: countOf(tests.failed),
      oldFailures: stringList(tests.old_failures),
      removed: stringList(tests.removed),
      skipped: stringList(tests.skipped),
      failedTests: stringList(tests.failed_tests),
      unstable: stringList(tests.unstable),
      missing: stringList(tests.missing),
      offline: stringList(tests.offline),
      unclear: stringList(tests.unclear),
    },
    pages: pages
      ? {
          state: checkState(pages.state),
          why: textOf(pages.why),
          detail: textOf(pages.detail),
          opened: stringList(pages.opened),
          problems: pageErrors(pages.problems),
          unsure: pageErrors(pages.unsure),
          old: pageErrors(pages.old),
        }
      : null,
  };
}

/** How a run by the server ended. `returned`: the agent got the work back. */
export type WorkChecksOutcome = "returned" | WorkCheckState;

export function checksOutcome(
  entry: Pick<WorkHistoryEntry, "decision" | "checks">,
): WorkChecksOutcome {
  if (entry.decision === "CHANGES") return "returned";
  if (entry.decision === "APPROVE") return "passed";
  // Without a decision nobody was sent back, but something may have failed.
  const checks = readChecks(entry.checks);
  const states = [checks?.tests.state, checks?.pages?.state];
  if (states.includes("failed")) return "failed";
  return states.includes("passed") ? "passed" : "not_run";
}

const WORKERS = ["worker", "reviewer", "lead"] as const;

function failureOf(status: string, stopReason: string) {
  if (status === "timeout") return "timeout";
  if (stopReason.endsWith("_capped")) return "budget";
  return status === "interrupted" ? "cancelled" : "error";
}

/**
 * The `stop` of a `blocked` entry. Null for a code that this version does not
 * know, and when the part that the user needs is missing: the server's own
 * words then say more.
 */
export function readStop(value: unknown): WorkStop | null {
  const [raw] = recordsOf([value]);
  if (!raw) return null;
  const agent = textOf(raw.agent);
  switch (raw.code) {
    case "same_point":
    case "rounds":
    case "elsewhere": {
      const points = workPoints(raw.points);
      return points.length > 0
        ? { code: raw.code, fixed: countOf(raw.fixed), points }
        : null;
    }
    case "asks": {
      const question = textOf(raw.question);
      return question ? { code: raw.code, agent, question } : null;
    }
    case "lead_asks": {
      const question = textOf(raw.question);
      return question
        ? { code: raw.code, question, key: textOf(raw.key) }
        : null;
    }
    case "asks_in_thread":
    case "no_verdict":
      return { code: raw.code, agent };
    case "run_failed":
      return {
        code: raw.code,
        who: WORKERS.find((who) => who === raw.who) ?? "worker",
        cause: failureOf(textOf(raw.status), textOf(raw.stop_reason)),
        model: textOf(raw.model),
        error: textOf(raw.error),
      };
    case "checks": {
      const files = recordsOf(raw.files).map((file) => ({
        path: textOf(file.path),
        error: textOf(file.error),
      }));
      return files.length > 0 ? { code: raw.code, files } : null;
    }
    case "clash": {
      const files = stringList(raw.files);
      return files.length > 0 ? { code: raw.code, files } : null;
    }
    case "approval_open":
      return { code: raw.code };
    case "plan_rejected":
      return { code: raw.code, error: textOf(raw.error) };
    case "base_gone":
    case "subtasks": {
      const keys = stringList(raw.keys);
      return keys.length > 0 ? { code: raw.code, keys } : null;
    }
    default:
      return null;
  }
}

/** Why the item waits for the user; null when only `blocked_reason` says it. */
export function workStop(
  item: Pick<WorkItem, "status" | "waiting_on" | "waits_for" | "history"> & {
    subtasks?: readonly Pick<WorkItem, "key" | "status">[];
  },
): WorkStop | null {
  const wait = waitOf(item);
  if (wait !== "user" && wait !== "subtask") return null;
  const last = lastEntry(item.history, "blocked", "interrupted");
  if (last?.kind === "interrupted") return { code: "interrupted" };
  const stop = readStop(last?.stop);
  if (stop?.code !== "subtasks") return stop;
  // The user may have taken one of them since.
  const settled = new Set(
    (item.subtasks ?? [])
      .filter((part) => part.status !== "blocked")
      .map((part) => part.key),
  );
  const keys = stop.keys.filter((key) => !settled.has(key));
  return keys.length > 0 ? { ...stop, keys } : stop;
}

/** The files a part has changed so far. */
export function partFiles(part: Pick<WorkItem, "history">): string[] {
  return changedFiles(lastEntry(part.history, "work") ?? {});
}

/** What the lead or the user decided about a part, oldest first. */
export function partDecisions(
  part: Pick<WorkItem, "history">,
): WorkHistoryEntry[] {
  return (part.history ?? []).filter(
    (entry) =>
      entry?.kind === "continued" ||
      entry?.kind === "taken" ||
      (entry?.kind === "replaced" && Boolean(entry.reason)),
  );
}

export interface ContinuedPart {
  /** Keys of the new parts that run first. */
  before: string[];
  /** How many changed files the part keeps. */
  files: number;
  /** The agent that had the part before; empty when it stays the same. */
  from: string;
}

export function continuedPart(entry: WorkHistoryEntry): ContinuedPart {
  return {
    before: stringList(entry.before),
    files: countOf(entry.files),
    from: textOf(entry.from),
  };
}

export interface PlanChange {
  added: string[];
  kept: string[];
  dropped: { key: string; reason: string }[];
}

export interface OwnerAddition {
  text: string;
  /** A plan, or a finished run of a single agent, had these words. */
  takenIn: boolean;
}

/** What the user added in the chat while the item was open, oldest first. */
export function ownerAdditions(
  item: Pick<WorkItem, "history">,
): OwnerAddition[] {
  const notes: WorkHistoryEntry[] = [];
  let heard = 0;
  for (const entry of item.history ?? []) {
    if (entry?.kind === "feedback") notes.push(entry);
    else if (
      entry?.kind === "planned" ||
      entry?.kind === "replanned" ||
      (entry?.kind === "work" && entry.status === "success" && !entry.question)
    ) {
      heard = entry.heard ?? notes.length;
    }
  }
  return notes.flatMap((entry, index) => {
    const text = (entry.said ?? entry.notes ?? "").trim();
    return entry.live && text ? [{ text, takenIn: index < heard }] : [];
  });
}

/** What a new plan changed; null for entries that do not say it. */
export function planChange(entry: WorkHistoryEntry): PlanChange | null {
  if (!Array.isArray(entry.kept) && !Array.isArray(entry.dropped)) return null;
  return {
    added: recordsOf(entry.subtasks)
      .map((part) => textOf(part.key))
      .filter(Boolean),
    kept: stringList(entry.kept),
    dropped: recordsOf(entry.dropped)
      .map((part) => ({ key: textOf(part.key), reason: textOf(part.reason) }))
      .filter(({ key }) => key),
  };
}

/** `workspace/app.py` as the artifact routes name it. */
export function artifactPathOfWorkFile(path: string): string {
  return `/mnt/user-data/${path.replace(/^\/+/, "")}`;
}

function lastEntry(
  history: readonly WorkHistoryEntry[] | null | undefined,
  ...kinds: string[]
): WorkHistoryEntry | null {
  return (
    [...(history ?? [])]
      .reverse()
      .find((entry) => kinds.includes(entry?.kind)) ?? null
  );
}

/** Why an attempt was made. */
export type WorkAttemptCause =
  | "first"
  /** The reviewer asked for changes. */
  | "review"
  /** The server ran the result and found it broken. */
  | "checks"
  /** The user asked for changes or answered a question. */
  | "feedback"
  /** Another part had changed the same files. */
  | "conflict"
  /** The lead changed the plan and kept the part. */
  | "plan"
  /** The one round for the rare faults of an approved result. */
  | "tidy"
  /** Started again without new notes. */
  | "restart";

export interface WorkAttempt {
  number: number;
  cause: WorkAttemptCause;
  /** What the user or the board asked for before this attempt. */
  causeNotes: string | null;
  work: WorkHistoryEntry;
  review: WorkHistoryEntry | null;
  /** The server's newest run of it; `sentBack` says that it replaced a review. */
  checks: WorkHistoryEntry | null;
  /** It had the round for rare faults, so those still named are left. */
  tidied: boolean;
  /** The entry that ended the attempt early: `blocked`, `stopped` or `interrupted`. */
  ended: WorkHistoryEntry | null;
}

/** The server found the attempt broken, so that no reviewer was asked. */
export function sentBack({ checks }: Pick<WorkAttempt, "checks">): boolean {
  return checks?.decision === "CHANGES";
}

interface NextAttempt {
  cause: WorkAttemptCause;
  notes: string | null;
}

function readAttempts(history: readonly WorkHistoryEntry[] | null | undefined) {
  const attempts: WorkAttempt[] = [];
  let next: NextAttempt | null = null;
  // False once something after the attempt shows that it was over, so that a
  // stop of the following run is not counted against it.
  let open = false;
  let tidied = false;
  // The user can write while an attempt runs, and the lead can pass that on;
  // only a later attempt then had it.
  const said: { text: string; byLead: boolean }[] = [];
  let heard = 0;
  const wordsOf = (from: number, to?: number): NextAttempt => {
    const words = said.slice(from, to);
    return {
      cause: words.every(({ byLead }) => byLead) ? "plan" : "feedback",
      notes: words.map(({ text }) => text).join("\n\n"),
    };
  };
  const unheard = (): NextAttempt | null =>
    heard < said.length ? wordsOf(heard) : null;
  for (const entry of history ?? []) {
    const current = attempts.at(-1);
    switch (entry?.kind) {
      case "work": {
        const had = Math.min(entry.heard ?? said.length, said.length);
        if (had > heard) next = wordsOf(heard, had);
        heard = Math.max(heard, had);
        attempts.push({
          number: attempts.length + 1,
          cause: next?.cause ?? (current ? "restart" : "first"),
          causeNotes: next?.notes ?? null,
          work: entry,
          review: null,
          checks: null,
          tidied,
          ended: null,
        });
        next = unheard();
        open = true;
        break;
      }
      case "review":
        if (current) current.review = entry;
        if (entry.decision === "CHANGES") {
          next = { cause: "review", notes: entry.notes ?? null };
        }
        next = unheard() ?? next;
        break;
      case "checks":
        if (current) current.checks = entry;
        if (entry.decision === "CHANGES") {
          next = { cause: "checks", notes: entry.notes ?? null };
        }
        break;
      case "tidy":
        next = unheard() ?? { cause: "tidy", notes: null };
        tidied = true;
        open = false;
        break;
      case "feedback":
        tidied = false;
        said.push({
          text: entry.said ?? entry.notes ?? "",
          byLead: entry.by_lead === true,
        });
        if (entry.live) break;
        next = unheard();
        open = false;
        break;
      case "merge_conflict":
        next = { cause: "conflict", notes: entry.notes ?? null };
        open = false;
        break;
      case "continued":
        // The user's own notes stay the reason when there are some.
        if (current && next?.cause !== "feedback") {
          next = { cause: "plan", notes: null };
        }
        open = false;
        break;
      case "blocked":
        if (current && open) current.ended = entry;
        open = false;
        break;
      case "stopped":
      case "interrupted":
        // A decided review closes the attempt; this ended the next one.
        if (
          current &&
          open &&
          !current.review?.decision &&
          !sentBack(current)
        ) {
          current.ended = entry;
        }
        open = false;
        break;
      case "started":
      case "ready":
      case "done":
      case "accepted":
        open = false;
        break;
    }
  }
  return { attempts, next };
}

/**
 * The numbered attempts of one item, oldest first. An attempt starts at each
 * `work` entry and takes in the review that followed, what led to it and what
 * ended it early.
 */
export function workAttempts(
  history: readonly WorkHistoryEntry[] | null | undefined,
): WorkAttempt[] {
  return readAttempts(history).attempts;
}

export interface OpenWorkAttempt {
  number: number;
  state: "working" | "reviewing" | "checking";
  /** Null while the attempt that is already listed is reviewed or run. */
  cause: WorkAttemptCause | null;
  causeNotes: string | null;
}

/** The attempt that runs now; a run enters the history only when it ends. */
export function openAttempt(
  item: Pick<WorkItem, "phase" | "history">,
): OpenWorkAttempt | null {
  const { attempts, next } = readAttempts(item.history);
  if (item.phase === "reviewing" || item.phase === "checking") {
    const last = attempts.at(-1);
    return last && !last.review && !sentBack(last)
      ? {
          number: last.number,
          state: item.phase,
          cause: null,
          causeNotes: null,
        }
      : null;
  }
  if (item.phase !== "working") return null;
  return {
    number: attempts.length + 1,
    state: "working",
    cause: next?.cause ?? (attempts.length > 0 ? "restart" : "first"),
    causeNotes: next?.notes ?? null,
  };
}

/**
 * The parts of an item that somebody works on: its subtasks, without those a
 * new plan or the user dropped, or the item itself when it has none.
 */
export function workParts(item: WorkItemDetail): WorkItem[] {
  const parts = item.subtasks
    .filter((part) => part.status !== "cancelled")
    .map((part) => partOf(item, part));
  return parts.length > 0 ? parts : [item];
}

export interface PartOrder {
  /** The unfinished siblings this part waits for, without implied ones. */
  after: WorkItem[];
  /** Open siblings that may run at the same time. */
  together: WorkItem[];
}

/** When a part runs, relative to the open `siblings` (listed in their order). */
export function partOrder(
  part: WorkItem,
  siblings: readonly WorkItem[],
): PartOrder {
  const direct = (item: WorkItem): string[] =>
    Array.isArray(item.depends_on)
      ? item.depends_on
      : siblings
          .slice(
            0,
            Math.max(
              0,
              siblings.findIndex((s) => s.id === item.id),
            ),
          )
          .map((s) => s.id);
  const byId = new Map(siblings.map((item) => [item.id, item]));
  const cache = new Map<string, Set<string>>();
  const allBefore = (item: WorkItem): Set<string> => {
    const known = cache.get(item.id);
    if (known) return known;
    const found = new Set<string>();
    // Set before the walk, so that a malformed cycle ends.
    cache.set(item.id, found);
    for (const id of direct(item)) {
      const before = byId.get(id);
      if (!before) continue;
      found.add(id);
      for (const other of allBefore(before)) found.add(other);
    }
    return found;
  };
  const isOpen = (item: WorkItem) =>
    item.status !== "done" && item.status !== "cancelled";
  if (!isOpen(part)) return { after: [], together: [] };
  const mine = allBefore(part);
  const waits = siblings.filter((item) => mine.has(item.id) && isOpen(item));
  return {
    after: waits.filter(
      (item) => !waits.some((other) => allBefore(other).has(item.id)),
    ),
    together: siblings.filter(
      (item) =>
        item.id !== part.id &&
        isOpen(item) &&
        !mine.has(item.id) &&
        !allBefore(item).has(part.id),
    ),
  };
}

/** What the user looks at before accepting a result. */
export interface WorkResult {
  files: string[];
  /** Those of the files that the work deleted. */
  deleted: string[];
  /** What the agents wrote at the end, when no file holds the result. */
  reports: { key: string; title: string; text: string }[];
  /** The newest review, of the combined result or of a part. */
  review: WorkHistoryEntry | null;
  /** The host's verdict on the last attempt of each part that has one. */
  checks: { key: string; verdict: string }[];
}

/**
 * What the reviewer still asks for in a result that waits for acceptance; null
 * when the reviewer approved it or there was none.
 */
export function openObjection(
  item: Pick<WorkItem, "status" | "waiting_on" | "history">,
): string | null {
  if (waitOf(item) !== "acceptance") return null;
  return lastEntry(item.history, "ready")?.objection ?? null;
}

export interface ResultRemarks {
  /** Names this result: a later one has other points. */
  id: string;
  /** Points that do not block, for the user to pick from. */
  points: WorkResultPoint[];
  /** What the reviewer still asks for, when it came as points. */
  objections: WorkPoint[];
  /** From an older Gateway: nobody could run code, so it was only read. */
  notRun: boolean;
  /** The server's newest run of the result; null from an older Gateway. */
  checks: WorkChecks | null;
  /** What that run found broken, when `objections` does not hold it already. */
  broken: WorkPoint[];
}

/** What to know before accepting; null unless a result waits for that. */
export function resultRemarks(
  item: Pick<WorkItem, "id" | "status" | "waiting_on" | "history">,
): ResultRemarks | null {
  if (waitOf(item) !== "acceptance") return null;
  const ready = lastEntry(item.history, "ready");
  // The owner can have it run again after it was ready.
  const run = [...(item.history ?? [])]
    .reverse()
    .find(
      (entry) =>
        (entry?.kind === "checks" || entry?.kind === "ready") &&
        readChecks(entry.checks) !== null,
    );
  return {
    id: `${item.id} ${ready?.at ?? ""}`,
    points: recordsOf(ready?.points).flatMap((raw) =>
      workPoints([raw]).map((point) => ({ ...point, key: textOf(raw.key) })),
    ),
    objections: workPoints(ready?.objection_points),
    notRun: ready?.not_run === true,
    checks: readChecks(run?.checks),
    broken: run?.kind === "checks" ? workPoints(run.points) : [],
  };
}

/** The words that name a point: its problem, or else what the reviewer gave. */
export function pointTitle({ problem, proof, fix }: WorkPoint): string {
  return [problem, proof, fix].find((text) => text.trim()) ?? "";
}

/**
 * The picked points and the user's own words as notes for the agents. The
 * server finds the points again by their `problem`, so that stays verbatim.
 */
export function pointNotes(
  points: readonly WorkPoint[],
  typed: string,
  /** With `proof`, for agents that never saw the points before. */
  labels: { file: string; fix: string; proof?: string },
): string {
  const listed = points.map((point) => {
    const title = pointTitle(point);
    const { file, proof, fix } = point;
    return [
      `- ${title}`,
      file.trim() && `  ${labels.file}: ${file}`,
      labels.proof &&
        proof.trim() &&
        proof !== title &&
        `  ${labels.proof}: ${proof}`,
      fix.trim() && fix !== title && `  ${labels.fix}: ${fix}`,
    ]
      .filter(Boolean)
      .join("\n");
  });
  return [listed.join("\n"), typed.trim()].filter(Boolean).join("\n\n");
}

export function workResult(item: WorkItemDetail): WorkResult {
  const parts = workParts(item);
  const reviews = [
    lastEntry(item.history, "combined_review", "review"),
    ...parts.map((part) => lastEntry(part.history, "review")),
  ].filter((entry) => entry !== null);
  // An item that did not wait for acceptance has no `ready` entry.
  const last = lastEntry(item.history, "ready", "done");
  const files = changedFiles(last ?? {});
  return {
    files,
    deleted: stringList(last?.deleted),
    reports:
      files.length > 0
        ? []
        : parts.flatMap((part) => {
            const text = lastEntry(part.history, "work")?.reply?.trim();
            return text && (part === item || part.status === "done")
              ? [{ key: part.key, title: part.title, text }]
              : [];
          }),
    review: reviews.sort((a, b) => timeOf(b.at) - timeOf(a.at))[0] ?? null,
    checks: parts.flatMap((part) => {
      const verdict = lastEntry(part.history, "work")?.verdict;
      return verdict ? [{ key: part.key, verdict }] : [];
    }),
  };
}

export interface WorkDelivery {
  files: string[];
  /** Those of the files that were deleted in the chat. */
  deleted: string[];
  aside: string[];
}

/**
 * What accepting the item copied into its chat; null when there was no chat, or
 * nobody accepted it. The files of such a result stay with the agents.
 */
export function workDelivery(
  item: Pick<WorkItem, "history">,
): WorkDelivery | null {
  const entry = lastEntry(item.history, "accepted");
  return entry?.delivered
    ? {
        files: stringList(entry.files),
        deleted: stringList(entry.deleted),
        aside: stringList(entry.aside),
      }
    : null;
}

/** Whether the server can open an item that goes on with this finished one. */
export function canFollow(
  item: Pick<WorkItem, "status" | "parent_id" | "left">,
): boolean {
  return item.status === "done" && !item.parent_id && Array.isArray(item.left);
}

/** What a finished item leaves undone, the worst first. */
export function leftPoints(item: Pick<WorkItem, "left">): WorkLeftPoint[] {
  return recordsOf(item.left).flatMap((raw) =>
    textOf(raw.id)
      ? workPoints([raw]).map((point) => ({
          ...point,
          id: textOf(raw.id),
          key: textOf(raw.key),
          given_to: textOf(raw.given_to) || null,
        }))
      : [],
  );
}

export interface LeftGroups {
  /** Asked for or broken, and taken as it was. */
  open: WorkLeftPoint[];
  /** Broken before the work too. */
  before: WorkLeftPoint[];
  /** Show only when things meet in time. */
  rare: WorkLeftPoint[];
  /** Show only after a step that nobody spoke of. */
  extra: WorkLeftPoint[];
  small: WorkLeftPoint[];
}

/** Faults that need a coincidence. */
export function rarePoints<T extends WorkPoint>(points: readonly T[]): T[] {
  return points.filter(({ kind }) => kind === "later");
}

export function groupLeft(points: readonly WorkLeftPoint[]): LeftGroups {
  return {
    open: points.filter(
      ({ kind }) => !["before", "later", "extra", "note"].includes(kind),
    ),
    rare: rarePoints(points),
    extra: points.filter(({ kind }) => kind === "extra"),
    before: points.filter(({ kind }) => kind === "before"),
    small: points.filter(({ kind }) => kind === "note"),
  };
}

/** The errors that no other item took over; suggestions and small points do not count. */
export function openErrors(item: Pick<WorkItem, "left">): number {
  return leftPoints(item).filter(
    ({ kind, given_to }) =>
      kind !== "note" && kind !== "extra" && given_to === null,
  ).length;
}

/**
 * The points of a finished item that were picked before it was accepted. The
 * server names a point only once the item is done, so its words decide.
 */
export function pickedLeft(
  item: Pick<WorkItem, "left">,
  picked: readonly WorkPoint[],
): WorkLeftPoint[] {
  return leftPoints(item).filter(
    (left) =>
      left.given_to === null &&
      picked.some(
        ({ file, problem }) => file === left.file && problem === left.problem,
      ),
  );
}

/**
 * Other items whose agents hold a copy of the files in this item's chat. What
 * they change there reaches the chat only when their results are accepted.
 */
export function othersOnFiles(
  items: readonly WorkItem[],
  item: Pick<WorkItem, "id" | "source_thread_id">,
): WorkItem[] {
  if (!item.source_thread_id) return [];
  return items.filter(
    (other) =>
      other.id !== item.id &&
      !other.parent_id &&
      other.source_thread_id === item.source_thread_id &&
      (other.status === "in_progress" ||
        other.status === "in_review" ||
        (other.status === "blocked" && waitOf(other) !== "approval")),
  );
}

export interface FollowDraft {
  title: string;
  description: string;
  /** A value of `encodeAssignee` that can run. */
  assignee: string;
  /** An agent, or `NONE_VALUE`. */
  reviewer: string;
  model: string | null;
  /** Somebody or a model of the finished item is gone, and a default stands in. */
  replaced: boolean;
}

/**
 * The form of an item that goes on with a finished one, for the user to
 * change. The agent of a part takes that part's points; else the work stays
 * with whoever had the item. The default agent stands in for a reviewer that
 * is gone, so that the result is still reviewed.
 */
export function followDraft(
  item: WorkItem & Partial<Pick<WorkItemDetail, "subtasks">>,
  points: readonly WorkLeftPoint[],
  known: {
    agents: readonly { name: string }[];
    teams: readonly Pick<AgentTeam, "id" | "reviewer_agent">[];
    models: readonly { name: string }[];
  },
  labels: {
    file: string;
    fix: string;
    proof: string;
    before: (problem: string) => string;
    titleFor: (count: number) => string;
  },
): FollowDraft {
  const told = points.map((point) =>
    point.kind === "before"
      ? { ...point, problem: labels.before(point.problem) }
      : point,
  );
  const [first] = told;
  const agent = (name: string | null | undefined) =>
    known.agents.some((one) => one.name === name) ? (name ?? null) : null;
  const team =
    item.assignee_kind === "team"
      ? known.teams.find(({ id }) => id === item.assignee)
      : undefined;
  const keys = new Set(points.map(({ key }) => key));
  const part =
    keys.size === 1
      ? item.subtasks?.find(({ key }) => keys.has(key))
      : undefined;
  const worker = agent(part?.assignee) ?? (team ? null : agent(item.assignee));
  const wantedReviewer = part
    ? (part.reviewer_agent ?? team?.reviewer_agent)
    : item.reviewer_agent;
  const reviewer = wantedReviewer
    ? (agent(wantedReviewer) ?? DEFAULT_AGENT)
    : null;
  const wantedModel = part?.model_name ?? item.model_name;
  // An empty list is one that did not load, and says nothing about the model.
  const model =
    known.models.length === 0 ||
    known.models.some(({ name }) => name === wantedModel)
      ? wantedModel
      : null;
  const wantedWorker = part?.assignee ?? item.assignee;
  const chosen = worker
    ? { assignee: encodeAssignee("agent", worker), reviewer }
    : team
      ? // A team brings its own reviewer.
        { assignee: encodeAssignee("team", team.id), reviewer: null }
      : {
          assignee: encodeAssignee("agent", DEFAULT_AGENT),
          reviewer: reviewer ?? DEFAULT_AGENT,
        };
  return {
    title:
      first === undefined
        ? ""
        : told.length === 1
          ? draftOfWork(pointTitle(first)).title
          : labels.titleFor(told.length),
    description: pointNotes(told, "", labels),
    assignee: chosen.assignee,
    reviewer: chosen.reviewer ?? NONE_VALUE,
    model,
    replaced:
      model !== wantedModel ||
      (wantedWorker !== null &&
        item.assignee_kind !== "user" &&
        chosen.assignee !==
          encodeAssignee(
            part || item.assignee_kind !== "team" ? "agent" : "team",
            wantedWorker,
          )) ||
      (!chosen.assignee.startsWith("team:") &&
        Boolean(wantedReviewer) &&
        chosen.reviewer !== wantedReviewer),
  };
}

export interface ProposalPartDraft {
  id: string;
  key: string;
  title: string;
  description: string;
  agent: string | null;
  model: string | null;
  reviewer: string | null;
  removed: boolean;
}

/** What the user can change about a proposal before approving it. */
export interface ProposalDraft {
  title: string;
  description: string;
  acceptance: boolean;
  model: string | null;
  reviewer: string | null;
  /** The worker of a proposal without parts; null when the parts name theirs. */
  agent: string | null;
  /** The team that gets the whole work; its lead then makes the parts. */
  team: string | null;
  parts: ProposalPartDraft[];
}

export function proposalDraft(item: WorkItemDetail): ProposalDraft {
  const parts = item.subtasks.filter((part) => part.status !== "cancelled");
  const reviewers = new Set(parts.map((part) => part.reviewer_agent));
  return {
    title: item.title,
    description: item.description,
    acceptance: item.acceptance,
    model: item.model_name,
    reviewer:
      item.reviewer_agent ??
      (reviewers.size === 1 ? ([...reviewers][0] ?? null) : null),
    agent:
      parts.length === 0 && item.assignee_kind === "agent"
        ? item.assignee
        : null,
    team: item.assignee_kind === "team" ? item.assignee : null,
    parts: parts.map((part) => ({
      id: part.id,
      key: part.key,
      title: part.title,
      description: part.description,
      agent: part.assignee_kind === "agent" ? part.assignee : null,
      model: part.model_name,
      reviewer: part.reviewer_agent,
      removed: false,
    })),
  };
}

/** The reviewer is one choice for the whole proposal, parts included. */
export function withReviewer(
  draft: ProposalDraft,
  reviewer: string | null,
): ProposalDraft {
  return {
    ...draft,
    reviewer,
    parts: draft.parts.map((part) => ({ ...part, reviewer })),
  };
}

export interface WorkItemPatch {
  itemId: string;
  payload: WorkItemUpdatePayload;
}

/** The changes between two drafts as one PATCH per changed item. */
export function proposalPatches(
  itemId: string,
  before: ProposalDraft,
  after: ProposalDraft,
): WorkItemPatch[] {
  const own: WorkItemUpdatePayload = {};
  if (after.title.trim() !== before.title) own.title = after.title.trim();
  if (after.description.trim() !== before.description.trim()) {
    own.description = after.description.trim();
  }
  if (after.acceptance !== before.acceptance) own.acceptance = after.acceptance;
  if (after.model !== before.model) own.model_name = after.model;
  if (after.reviewer !== before.reviewer) own.reviewer_agent = after.reviewer;
  if (after.agent && after.agent !== before.agent) {
    own.assignee_kind = "agent";
    own.assignee = after.agent;
  }
  if (after.team && after.team !== before.team) {
    own.assignee_kind = "team";
    own.assignee = after.team;
  }
  const patches: WorkItemPatch[] = [{ itemId, payload: own }];
  for (const part of after.parts) {
    const old = before.parts.find((other) => other.id === part.id);
    if (!old || old.removed) continue;
    const payload: WorkItemUpdatePayload = {};
    if (part.removed || after.team) {
      payload.status = "cancelled";
    } else {
      if (part.title.trim() !== old.title) payload.title = part.title.trim();
      if (part.description.trim() !== old.description.trim()) {
        payload.description = part.description.trim();
      }
      if (part.agent && part.agent !== old.agent) {
        payload.assignee_kind = "agent";
        payload.assignee = part.agent;
      }
      if (part.model !== old.model) payload.model_name = part.model;
      if (part.reviewer !== old.reviewer) {
        payload.reviewer_agent = part.reviewer;
      }
    }
    patches.push({ itemId: part.id, payload });
  }
  return patches.filter(({ payload }) => Object.keys(payload).length > 0);
}

/** The chats whose work waits for the user. */
export function threadsWithWaitingWork(
  entries: readonly Pick<InboxEntry, "kind" | "source_thread_id">[],
): string[] {
  return [
    ...new Set(
      entries.flatMap((entry) =>
        entry.kind === "work_item" && entry.source_thread_id
          ? [entry.source_thread_id]
          : [],
      ),
    ),
  ];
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
): (string | null)[] | null {
  if (!usage || !Array.isArray(usage.models) || usage.models.length === 0)
    return null;
  return usage.models.map((entry) => entry.model ?? null);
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

/**
 * A blocked subtask and the item that waits for it are one thing to do. The
 * item stays, where the user acts, with the subtask's question. Both entries
 * name the session of the subtask, which is what ties them together.
 */
export function mergeSubtaskEntries(
  entries: readonly InboxEntry[],
): InboxEntry[] {
  const merged = new Map<InboxEntry, string | null>();
  const parents = entries.filter(
    (entry) => entry.kind === "work_item" && entry.waiting_on === "subtask",
  );
  const dropped = new Set<InboxEntry>();
  for (const parent of parents) {
    const child = entries.find(
      (entry) =>
        entry.kind === "work_item" &&
        entry.waiting_on !== "subtask" &&
        Boolean(entry.thread_id) &&
        entry.thread_id === parent.thread_id,
    );
    if (!child) continue;
    dropped.add(child);
    merged.set(parent, child.reason ?? parent.reason);
  }
  return entries
    .filter((entry) => !dropped.has(entry))
    .map((entry) =>
      merged.has(entry)
        ? { ...entry, reason: merged.get(entry) ?? null }
        : entry,
    );
}

/**
 * What the user has to do about a work item of the inbox, or null for a chat
 * or an improvement. Every such item is blocked, so it has a wait.
 */
export function inboxWait(
  entry: Pick<InboxEntry, "kind" | "waiting_on">,
): "approval" | "acceptance" | "user" | "subtask" | null {
  if (entry.kind !== "work_item") return null;
  const wait = waitOf({
    status: "blocked",
    waiting_on: entry.waiting_on ?? null,
  });
  return wait === "items" ? "user" : wait;
}

/** Answers first, because an agent stands still until it has one. */
export const INBOX_GROUPS = ["answer", "result", "proposal"] as const;
export type InboxGroup = (typeof INBOX_GROUPS)[number];

export function groupInboxEntries(
  entries: readonly InboxEntry[],
): Record<InboxGroup, InboxEntry[]> {
  const groups: Record<InboxGroup, InboxEntry[]> = {
    answer: [],
    result: [],
    proposal: [],
  };
  for (const entry of sortInboxEntries(entries)) {
    const wait = inboxWait(entry);
    if (wait === "approval") groups.proposal.push(entry);
    else if (wait === "acceptance" || entry.kind === "harness_result")
      groups.result.push(entry);
    else groups.answer.push(entry);
  }
  return groups;
}

/**
 * The item to go to once `id` is dealt with: the next one after its old place
 * that still waits, or else the first one.
 */
export function nextInboxItem(
  before: readonly string[],
  id: string,
  now: readonly string[],
): string | null {
  const after = before.slice(before.indexOf(id) + 1);
  return after.find((other) => now.includes(other)) ?? now[0] ?? null;
}

/** Inbox entries newest first; entries without a time go last. */
export function sortInboxEntries<T extends { updated_at: string | null }>(
  entries: readonly T[],
): T[] {
  return [...entries].sort(
    (a, b) => timeOf(b.updated_at) - timeOf(a.updated_at),
  );
}
