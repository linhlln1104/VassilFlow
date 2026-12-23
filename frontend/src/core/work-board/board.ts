import type {
  InboxEntry,
  ManualWorkItemStatus,
  WorkHistoryEntry,
  WorkItem,
  WorkItemDetail,
  WorkItemPriority,
  WorkItemStatus,
  WorkItemUpdatePayload,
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

/** Items are read every few seconds while any of them has a phase. */
export function workItemsRefetchInterval(
  items: readonly Pick<WorkItem, "running" | "phase">[] | undefined,
): number | false {
  return (items ?? []).some(isItemActive) ? WORK_BOARD_ACTIVE_POLL_MS : false;
}

/** What a blocked item waits for; null when it waits for nobody. */
export function waitOf(
  item: Pick<WorkItem, "status" | "waiting_on">,
): WorkWaitingOn | null {
  if (item.status !== "blocked") return null;
  switch (item.waiting_on) {
    case "approval":
    case "acceptance":
    case "subtask":
      return item.waiting_on;
    default:
      return "user";
  }
}

type MovableItem = Pick<
  WorkItem,
  "status" | "running" | "phase" | "parent_id" | "waiting_on"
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
  if (wait === "approval" && target === "done") return false;
  return !isItemActive(item);
}

/** Whether any column takes the card. */
export function canDrag(item: MovableItem): boolean {
  return MANUAL_STATUSES.some((status) => canDropOn(item, status));
}

type StartableItem = MovableItem & Pick<WorkItem, "assignee_kind" | "assignee">;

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
  stop: boolean;
  /** Take over the result. */
  accept: boolean;
  /** Run again with the user's notes, or with the answer to a question. */
  redo: boolean;
  /** Drop a proposal or a result. */
  decline: boolean;
}

/** What the user can do with an item in its present state. */
export function itemActions(item: StartableItem): WorkItemActionSet {
  const idle = !item.parent_id && !isItemActive(item);
  const wait = idle ? waitOf(item) : null;
  const startable = canStart(item);
  return {
    approve: startable && wait === "approval",
    start: startable && wait !== "approval",
    stop: canStop(item),
    accept: wait === "acceptance",
    redo: wait !== null && wait !== "approval",
    decline: wait === "approval" || wait === "acceptance",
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
 * its own while its parent is open; a finished or dropped parent stands for all
 * of them, unless the user `opened` it. A subtask passes the filter with its
 * parent. It comes right after the parent, or first in a column that the parent
 * is not in.
 */
export function groupItemsIntoColumns(
  items: readonly WorkItem[],
  filter: BoardFilter = "all",
  {
    showSubtasks = false,
    opened,
  }: { showSubtasks?: boolean; opened?: ReadonlySet<string> } = {},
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

  const parents = ALL_COLUMNS.flatMap((status) => columns[status]).filter(
    (parent) =>
      isFinished(parent) ? opened?.has(parent.id) === true : showSubtasks,
  );
  // Placed last to first, so that the first parent's subtasks end up on top.
  for (const parent of parents.reverse()) {
    const parts = subtasksOf(parent.id, items);
    for (const status of ALL_COLUMNS) {
      const column = columns[status];
      column.splice(
        column.indexOf(parent) + 1,
        0,
        ...parts.filter((part) => part.status === status),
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
    }))
    .filter(({ problem, proof, fix }) =>
      [problem, proof, fix].some((text) => text.trim()),
    );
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
  item: Pick<WorkItem, "status" | "waiting_on" | "history"> & {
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
  /** The user asked for changes or answered a question. */
  | "feedback"
  /** Another part had changed the same files. */
  | "conflict"
  /** The lead changed the plan and kept the part. */
  | "plan"
  /** Started again without new notes. */
  | "restart";

export interface WorkAttempt {
  number: number;
  cause: WorkAttemptCause;
  /** What the user or the board asked for before this attempt. */
  causeNotes: string | null;
  work: WorkHistoryEntry;
  review: WorkHistoryEntry | null;
  /** The entry that ended the attempt early: `blocked`, `stopped` or `interrupted`. */
  ended: WorkHistoryEntry | null;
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
  for (const entry of history ?? []) {
    const current = attempts.at(-1);
    switch (entry?.kind) {
      case "work":
        attempts.push({
          number: attempts.length + 1,
          cause: next?.cause ?? (current ? "restart" : "first"),
          causeNotes: next?.notes ?? null,
          work: entry,
          review: null,
          ended: null,
        });
        next = null;
        open = true;
        break;
      case "review":
        if (current) current.review = entry;
        if (entry.decision === "CHANGES") {
          next = { cause: "review", notes: entry.notes ?? null };
        }
        break;
      case "feedback":
        next = { cause: "feedback", notes: entry.notes ?? null };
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
        if (current && open && !current.review?.decision) current.ended = entry;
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
  state: "working" | "reviewing";
  /** Null while the attempt that is already listed is being reviewed. */
  cause: WorkAttemptCause | null;
  causeNotes: string | null;
}

/** The attempt that runs now; a run enters the history only when it ends. */
export function openAttempt(
  item: Pick<WorkItem, "phase" | "history">,
): OpenWorkAttempt | null {
  const { attempts, next } = readAttempts(item.history);
  if (item.phase === "reviewing") {
    const last = attempts.at(-1);
    return last && !last.review
      ? {
          number: last.number,
          state: "reviewing",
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
  const parts = item.subtasks.filter((part) => part.status !== "cancelled");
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
  /** Nobody could run code, so the result was only read. */
  notRun: boolean;
}

/** What to know before accepting; null unless a result waits for that. */
export function resultRemarks(
  item: Pick<WorkItem, "id" | "status" | "waiting_on" | "history">,
): ResultRemarks | null {
  if (waitOf(item) !== "acceptance") return null;
  const ready = lastEntry(item.history, "ready");
  return {
    id: `${item.id} ${ready?.at ?? ""}`,
    points: recordsOf(ready?.points).flatMap((raw) =>
      workPoints([raw]).map((point) => ({ ...point, key: textOf(raw.key) })),
    ),
    objections: workPoints(ready?.objection_points),
    notRun: ready?.not_run === true,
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
  labels: { file: string; fix: string },
): string {
  const listed = points.map((point) => {
    const title = pointTitle(point);
    const { file, fix } = point;
    return [
      `- ${title}`,
      file.trim() && `  ${labels.file}: ${file}`,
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
  const patches: WorkItemPatch[] = [{ itemId, payload: own }];
  for (const part of after.parts) {
    const old = before.parts.find((other) => other.id === part.id);
    if (!old || old.removed) continue;
    const payload: WorkItemUpdatePayload = {};
    if (part.removed) {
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

/** Inbox entries newest first; entries without a time go last. */
export function sortInboxEntries<T extends { updated_at: string | null }>(
  entries: readonly T[],
): T[] {
  return [...entries].sort(
    (a, b) => timeOf(b.updated_at) - timeOf(a.updated_at),
  );
}
