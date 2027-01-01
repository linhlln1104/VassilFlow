import { describe, expect, it } from "@rstest/core";

import {
  assigneeName,
  baseKeys,
  BOARD_COLUMNS,
  canDrag,
  canDropOn,
  canFollow,
  canStart,
  canStop,
  changedFiles,
  checksOutcome,
  continuedPart,
  decodeAssignee,
  draftOfWork,
  encodeAssignee,
  excerpt,
  followDraft,
  formatTokens,
  canCancel,
  doneSubtasks,
  groupItemsIntoColumns,
  groupLeft,
  historyNewestFirst,
  itemActions,
  itemsWaitingFor,
  leftPoints,
  mergeSubtaskEntries,
  NONE_VALUE,
  isActivePhase,
  openAttempt,
  openBases,
  openErrors,
  othersOnFiles,
  ownerAdditions,
  partDecisions,
  partFiles,
  partOrder,
  pickedLeft,
  planChange,
  pointNotes,
  positionAfter,
  proposalDraft,
  proposalPatches,
  readChecks,
  readStop,
  resultRemarks,
  searchWork,
  sentBack,
  groupInboxEntries,
  nextInboxItem,
  sortInboxEntries,
  subtaskProgress,
  threadsWithWaitingWork,
  usageModels,
  waitOf,
  withReviewer,
  WORK_BOARD_ACTIVE_POLL_MS,
  workAttempts,
  workDelivery,
  workItemsRefetchInterval,
  workParts,
  workPoints,
  workResult,
  workStop,
} from "@/core/work-board/board";
import type {
  InboxEntry,
  WorkHistoryEntry,
  WorkItem,
} from "@/core/work-board/types";

function item(overrides: Partial<WorkItem> = {}): WorkItem {
  return {
    id: "a",
    number: 1,
    key: "VF-1",
    title: "Item",
    description: "",
    project_id: null,
    parent_id: null,
    status: "todo",
    priority: "medium",
    position: 1,
    assignee_kind: null,
    assignee: null,
    reviewer_agent: null,
    source_thread_id: null,
    home_thread_id: null,
    phase: null,
    waiting_on: null,
    blocked_reason: null,
    acceptance: true,
    model_name: null,
    history: [],
    running: false,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

describe("draftOfWork", () => {
  it("takes a short sentence as the title and keeps every word of a longer text", () => {
    expect(draftOfWork("  Add an export button ")).toEqual({
      title: "Add an export button",
      description: "",
    });
    expect(draftOfWork("Add an export\nto the debt report")).toEqual({
      title: "Add an export",
      description: "Add an export\nto the debt report",
    });
    const long = "Add an export ".repeat(20).trim();
    const draft = draftOfWork(long);
    expect(draft.title.length).toBeLessThanOrEqual(120);
    expect(draft.description).toBe(long);
  });
});

describe("groupItemsIntoColumns", () => {
  it("puts top-level items in their status column and leaves subtasks off", () => {
    const columns = groupItemsIntoColumns([
      item({ id: "a", status: "backlog" }),
      item({ id: "b", status: "in_review" }),
      item({ id: "c", status: "cancelled" }),
      item({ id: "d", status: "done", parent_id: "b" }),
    ]);
    expect(columns.backlog.map((i) => i.id)).toEqual(["a"]);
    expect(columns.in_review.map((i) => i.id)).toEqual(["b"]);
    expect(columns.cancelled.map((i) => i.id)).toEqual(["c"]);
    expect(columns.done).toEqual([]);
  });

  it("orders cards by position, then by the newest update", () => {
    const columns = groupItemsIntoColumns([
      item({ id: "late", position: 2 }),
      item({ id: "old", position: 1, updated_at: "2026-12-01T00:00:00Z" }),
      item({ id: "new", position: 1, updated_at: "2026-12-02T00:00:00Z" }),
    ]);
    expect(columns.todo.map((i) => i.id)).toEqual(["new", "old", "late"]);
  });

  it("filters by assignee kind", () => {
    const items = [
      item({ id: "agent", assignee_kind: "agent", assignee: "coder" }),
      item({ id: "team", assignee_kind: "team", assignee: "t1" }),
      item({ id: "me", assignee_kind: "user", assignee: "u1" }),
      item({ id: "nobody" }),
    ];
    const ids = (filter: Parameters<typeof groupItemsIntoColumns>[1]) =>
      groupItemsIntoColumns(items, filter).todo.map((i) => i.id);
    expect(ids("all")).toHaveLength(4);
    expect(ids("agents")).toEqual(["agent"]);
    expect(ids("teams")).toEqual(["team"]);
    expect(ids("mine")).toEqual(["me"]);
  });

  it("shows the subtasks of open items in their own columns when asked to", () => {
    const part = (id: string, parent_id: string, more: Partial<WorkItem>) =>
      item({ id, parent_id, assignee_kind: "agent", ...more });
    const items = [
      item({ id: "p", status: "in_progress", assignee_kind: "team" }),
      item({ id: "q", status: "in_progress", position: 2 }),
      item({ id: "own", status: "todo" }),
      item({ id: "finished", status: "done" }),
      item({ id: "dropped", status: "cancelled" }),
      part("p3", "p", { status: "in_progress", number: 5 }),
      part("p2", "p", { status: "in_progress", number: 4 }),
      part("p4", "p", { status: "todo", position: 2 }),
      part("p1", "p", { status: "done" }),
      part("p0", "p", { status: "cancelled" }),
      part("q1", "q", { status: "todo" }),
      part("f1", "finished", { status: "done" }),
      part("d1", "dropped", { status: "todo" }),
      part("lost", "gone", { status: "todo" }),
    ];
    const ids = (filter: Parameters<typeof groupItemsIntoColumns>[1]) => {
      const columns = groupItemsIntoColumns(items, filter, {
        showSubtasks: true,
      });
      return Object.fromEntries(
        Object.entries(columns).map(([status, cards]) => [
          status,
          cards.map((card) => card.id),
        ]),
      );
    };
    expect(ids("all")).toEqual({
      backlog: [],
      todo: ["p4", "q1", "own"],
      in_progress: ["p", "p2", "p3", "q"],
      in_review: [],
      blocked: [],
      // p1 is done: its open item stands for it.
      done: ["finished"],
      cancelled: ["p0", "dropped"],
    });
    // The parent decides, although an agent does the subtasks.
    expect(ids("agents")).toMatchObject({ todo: [], in_progress: [] });
    expect(ids("teams")).toMatchObject({
      todo: ["p4"],
      in_progress: ["p", "p2", "p3"],
    });
  });

  it("shows the subtasks of a finished item only once it is opened", () => {
    const part = (id: string, parent_id: string, more: Partial<WorkItem>) =>
      item({ id, parent_id, status: "done", ...more });
    const items = [
      item({ id: "a", status: "done", position: 1 }),
      item({ id: "b", status: "done", position: 2 }),
      part("a2", "a", { number: 3 }),
      part("a1", "a", { number: 2 }),
      part("a0", "a", { status: "cancelled" }),
      part("b1", "b", { number: 4 }),
    ];
    const ids = (opened: string[], showSubtasks: boolean) =>
      groupItemsIntoColumns(items, "all", {
        showSubtasks,
        opened: new Set(opened),
      }).done.map((i) => i.id);
    expect(ids([], true)).toEqual(["a", "b"]);
    // Opening one is a choice of its own, whatever the switch for open items says.
    expect(ids(["a"], false)).toEqual(["a", "a1", "a2", "b"]);
    expect(ids(["a", "b"], true)).toEqual(["a", "a1", "a2", "b", "b1"]);
  });

  it("folds the finished subtasks of an open item until it is opened", () => {
    const items = [
      item({ id: "p", status: "todo" }),
      item({ id: "ready", status: "done", parent_id: "p", number: 2 }),
      item({ id: "next", status: "todo", parent_id: "p", number: 3 }),
    ];
    expect(doneSubtasks("p", items)).toBe(1);
    const ids = (opened: string[]) => {
      const columns = groupItemsIntoColumns(items, "all", {
        showSubtasks: true,
        opened: new Set(opened),
      });
      return [columns.todo, columns.done].map((cards) =>
        cards.map((c) => c.id),
      );
    };
    expect(ids([])).toEqual([["p", "next"], []]);
    // They stand next to their item, not in a column that may be out of sight.
    expect(ids(["p"])).toEqual([["p", "ready", "next"], []]);
  });

  it("finds items by words of any order, without accents, and by their subtasks", () => {
    const items = [
      item({ id: "shop", key: "VF-1", title: "Cửa hàng vật tư" }),
      item({ id: "page", key: "VF-2", title: "Trang nợ", parent_id: "shop" }),
      item({
        id: "bill",
        key: "VF-3",
        title: "Hóa đơn",
        parent_id: "shop",
        status: "done",
      }),
      item({
        id: "other",
        key: "VF-4",
        title: "Báo cáo",
        assignee: "mai",
        description: "Doanh thu",
      }),
    ];
    const ids = (query: string) =>
      groupItemsIntoColumns(items, "all", {
        showSubtasks: true,
        matches: searchWork(query, ({ assignee }) => assignee ?? null),
      }).todo.map((i) => i.id);
    expect(ids("  ")).toEqual(ids(""));
    expect(ids("hang cua")).toEqual(["shop", "page"]);
    expect(ids("VF-4")).toEqual(["other"]);
    expect(ids("mai")).toEqual(["other"]);
    // Only the subtask that the search found, although it is done.
    expect(ids("hoa don")).toEqual(["shop", "bill"]);
    // The card does not show its description, so nobody would see why.
    expect(ids("doanh thu")).toEqual([]);
  });

  it("shows the six board columns in order, cancelled apart", () => {
    expect(BOARD_COLUMNS).toEqual([
      "backlog",
      "todo",
      "in_progress",
      "in_review",
      "blocked",
      "done",
    ]);
  });
});

describe("subtaskProgress", () => {
  it("counts done subtasks of one parent", () => {
    const items = [
      item({ id: "p" }),
      item({ id: "s1", parent_id: "p", status: "done" }),
      item({ id: "s2", parent_id: "p", status: "in_progress" }),
      item({ id: "s3", parent_id: "other", status: "done" }),
    ];
    expect(subtaskProgress("p", items)).toEqual({ done: 1, total: 2 });
  });

  it("leaves out the subtasks a new plan replaced", () => {
    const items = [
      item({ id: "s1", parent_id: "p", status: "done" }),
      item({ id: "s2", parent_id: "p", status: "cancelled" }),
      item({ id: "s3", parent_id: "p", status: "todo" }),
      item({ id: "s4", parent_id: "q", status: "cancelled" }),
    ];
    expect(subtaskProgress("p", items)).toEqual({ done: 1, total: 2 });
    expect(subtaskProgress("q", items)).toBeNull();
  });

  it("is null for an item without subtasks", () => {
    expect(subtaskProgress("p", [item({ id: "p" })])).toBeNull();
  });
});

describe("usage", () => {
  it("names every model once and falls back for runs without one", () => {
    const usage = {
      runs: 3,
      total_tokens: 1500,
      models: [
        { model: "small", runs: 2, total_tokens: 1000 },
        { model: null, runs: 1, total_tokens: 500 },
      ],
    };
    expect(usageModels(usage)).toEqual(["small", null]);
    expect(usageModels({ runs: 0, total_tokens: 0, models: [] })).toBeNull();
    expect(usageModels(undefined)).toBeNull();
    expect(formatTokens(52308, "en-US")).toBe("52K");
    expect(formatTokens(Number.NaN, "en-US")).toBe("0");
  });
});

describe("drag targets", () => {
  it("accepts only the manual columns", () => {
    const card = item({ status: "todo" });
    expect(canDropOn(card, "backlog")).toBe(true);
    expect(canDropOn(card, "done")).toBe(true);
    expect(canDropOn(card, "cancelled")).toBe(true);
    expect(canDropOn(card, "in_progress")).toBe(false);
    expect(canDropOn(card, "in_review")).toBe(false);
    expect(canDropOn(card, "blocked")).toBe(false);
  });

  it("refuses the card's own column, a running card and a subtask", () => {
    expect(canDropOn(item({ status: "todo" }), "todo")).toBe(false);
    expect(canDropOn(item({ running: true }), "done")).toBe(false);
    expect(canDropOn(item({ phase: "subtask VF-2" }), "done")).toBe(false);
    expect(canDropOn(item({ parent_id: "p" }), "done")).toBe(false);
  });

  it("lets a blocked card go back to To do", () => {
    expect(canDropOn(item({ status: "blocked" }), "todo")).toBe(true);
  });

  it("places a dropped card after the column's last card", () => {
    expect(positionAfter([])).toBe(1);
    expect(positionAfter([{ position: 3 }, { position: 7 }])).toBe(8);
  });
});

describe("start and stop", () => {
  const assigned = { assignee_kind: "agent" as const, assignee: "coder" };

  it("starts an idle top-level item with an agent or a team", () => {
    expect(canStart(item({ ...assigned, status: "todo" }))).toBe(true);
    expect(canStart(item({ ...assigned, status: "backlog" }))).toBe(true);
    expect(canStart(item({ ...assigned, status: "blocked" }))).toBe(true);
    expect(
      canStart(item({ assignee_kind: "team", assignee: "t1", status: "todo" })),
    ).toBe(true);
  });

  it("does not start without an assignee, for the user, or elsewhere", () => {
    expect(canStart(item({ status: "todo" }))).toBe(false);
    expect(
      canStart(item({ assignee_kind: "user", assignee: "u1", status: "todo" })),
    ).toBe(false);
    expect(canStart(item({ ...assigned, status: "done" }))).toBe(false);
    expect(canStart(item({ ...assigned, running: true }))).toBe(false);
    expect(canStart(item({ ...assigned, parent_id: "p" }))).toBe(false);
  });

  it("stops a running top-level item only", () => {
    expect(canStop(item({ running: true, phase: "working" }))).toBe(true);
    expect(canStop(item({ phase: "queued", running: null }))).toBe(true);
    expect(canStop(item())).toBe(false);
    expect(canStop(item({ parent_id: "p", phase: "working" }))).toBe(false);
  });
});

describe("polling", () => {
  it("polls while any item has a phase and stops otherwise", () => {
    expect(workItemsRefetchInterval(undefined)).toBe(false);
    expect(workItemsRefetchInterval([item()])).toBe(false);
    expect(
      workItemsRefetchInterval([item(), item({ phase: "reviewing" })]),
    ).toBe(WORK_BOARD_ACTIVE_POLL_MS);
  });
});

describe("assignee picker values", () => {
  it("round-trips agents and teams", () => {
    expect(decodeAssignee(encodeAssignee("agent", "coder"), "u1")).toEqual({
      kind: "agent",
      assignee: "coder",
    });
    expect(decodeAssignee(encodeAssignee("team", "t:1"), "u1")).toEqual({
      kind: "team",
      assignee: "t:1",
    });
  });

  it("fills in the user's id for me, and nobody for anything else", () => {
    expect(decodeAssignee(encodeAssignee("user", "u1"), "u2")).toEqual({
      kind: "user",
      assignee: "u2",
    });
    expect(encodeAssignee(null, null)).toBe(NONE_VALUE);
    expect(decodeAssignee(NONE_VALUE, "u1")).toEqual({
      kind: null,
      assignee: null,
    });
    expect(decodeAssignee("robot:x", "u1").kind).toBeNull();
  });

  it("names an assignee, falling back to the raw id", () => {
    const agents = new Map([["coder", "Coder"]]);
    const teams = new Map([["t1", "Web team"]]);
    expect(
      assigneeName(
        { assignee_kind: "agent", assignee: "coder" },
        agents,
        teams,
      ),
    ).toBe("Coder");
    expect(
      assigneeName({ assignee_kind: "team", assignee: "t1" }, agents, teams),
    ).toBe("Web team");
    expect(
      assigneeName({ assignee_kind: "agent", assignee: "gone" }, agents, teams),
    ).toBe("gone");
    expect(
      assigneeName({ assignee_kind: null, assignee: null }, agents, teams),
    ).toBeNull();
  });
});

describe("history helpers", () => {
  it("reads changed files defensively", () => {
    expect(changedFiles({ changed: ["a.py", 3, "b.py"] })).toEqual([
      "a.py",
      "b.py",
    ]);
    expect(changedFiles({ changed: "a.py" })).toEqual([]);
  });

  it("lists history newest first", () => {
    expect(
      historyNewestFirst([
        { at: "1", kind: "started" },
        { at: "2", kind: "work" },
      ]).map((entry) => entry.kind),
    ).toEqual(["work", "started"]);
    expect(historyNewestFirst(null)).toEqual([]);
  });

  it("shortens long text with an ellipsis", () => {
    expect(excerpt("  short  ")).toBe("short");
    expect(excerpt("abcdefghij", 5)).toBe("abcd…");
  });
});

describe("inbox order", () => {
  it("puts what an agent stands still for first", () => {
    const entry = (
      id: string,
      kind: InboxEntry["kind"],
      waiting_on?: string,
    ): InboxEntry => ({
      kind,
      id,
      title: id,
      reason: null,
      waiting_on,
      updated_at: `2026-01-0${id}T00:00:00Z`,
    });
    const groups = groupInboxEntries([
      entry("1", "work_item", "approval"),
      entry("2", "work_item", "acceptance"),
      entry("3", "work_item", "user"),
      entry("4", "thread"),
      entry("5", "harness_result"),
      entry("6", "work_item", "subtask"),
    ]);
    const ids = Object.fromEntries(
      Object.entries(groups).map(([name, rows]) => [
        name,
        rows.map(({ id }) => id),
      ]),
    );
    expect(ids).toEqual({
      answer: ["6", "4", "3"],
      result: ["5", "2"],
      proposal: ["1"],
    });
  });

  it("goes on after the place of the item that is dealt with", () => {
    expect(nextInboxItem(["a", "b", "c"], "b", ["a", "c"])).toBe("c");
    expect(nextInboxItem(["a", "b", "c"], "c", ["a", "b"])).toBe("a");
    // Opened from a link, so its place is not known.
    expect(nextInboxItem([], "b", ["a"])).toBe("a");
    expect(nextInboxItem(["b"], "b", [])).toBeNull();
  });

  it("lists inbox entries newest first", () => {
    expect(
      sortInboxEntries([
        { id: "old", updated_at: "2026-12-01T00:00:00Z" },
        { id: "none", updated_at: null },
        { id: "new", updated_at: "2026-12-03T00:00:00Z" },
      ]).map((entry) => entry.id),
    ).toEqual(["new", "old", "none"]);
  });
});

describe("what a blocked item allows", () => {
  const blocked = (waiting_on: string | null, more: Partial<WorkItem> = {}) =>
    item({
      status: "blocked",
      waiting_on,
      assignee_kind: "agent",
      assignee: "lead_agent",
      ...more,
    });
  const allowed = (target: WorkItem) =>
    Object.entries(itemActions(target))
      .filter(([, value]) => value)
      .map(([name]) => name);

  it("offers the decision that each wait asks for", () => {
    expect(allowed(blocked("approval"))).toEqual(["approve", "decline"]);
    expect(allowed(blocked("acceptance"))).toEqual([
      "accept",
      "redo",
      "decline",
    ]);
    expect(allowed(blocked("user"))).toEqual(["start", "redo"]);
    expect(allowed(blocked("subtask"))).toEqual(["start", "redo"]);
  });

  it("reads an unknown or missing reason as a question to the user", () => {
    expect(waitOf(blocked("something_new"))).toBe("user");
    expect(waitOf(blocked(null))).toBe("user");
    expect(waitOf(item({ status: "todo", waiting_on: "user" }))).toBeNull();
  });

  it("offers nothing on a subtask and only Stop while it runs", () => {
    expect(allowed(blocked("user", { parent_id: "p" }))).toEqual([]);
    expect(
      allowed(blocked("approval", { status: "in_progress", phase: "queued" })),
    ).toEqual(["stop"]);
  });

  it("cannot start a result, which is accepted or sent back", () => {
    expect(canStart(blocked("acceptance"))).toBe(false);
    expect(canStart(blocked("approval"))).toBe(true);
  });

  it("keeps a result in its column and a proposal out of Done", () => {
    expect(canDrag(blocked("acceptance"))).toBe(false);
    const proposal = blocked("approval");
    expect(canDrag(proposal)).toBe(true);
    expect(
      ([...BOARD_COLUMNS, "cancelled"] as const).filter((status) =>
        canDropOn(proposal, status),
      ),
    ).toEqual(["backlog", "todo", "cancelled"]);
  });
});

describe("attempts", () => {
  const at = "2026-12-01T00:00:00Z";
  const entry = (kind: string, more: Partial<WorkHistoryEntry> = {}) =>
    ({ at, kind, ...more }) as WorkHistoryEntry;

  const history = [
    entry("proposed"),
    entry("approved"),
    entry("work", { round: 1, thread_id: "work", status: "success" }),
    entry("review", {
      round: 1,
      agent: "checker",
      decision: "CHANGES",
      notes: "No header",
    }),
    entry("work", { round: 2, thread_id: "work", status: "success" }),
    entry("review", { round: 2, agent: "checker", decision: "APPROVE" }),
    entry("ready", { changed: ["outputs/report.md"] }),
    entry("feedback", { notes: "Shorter, please" }),
    entry("started"),
    entry("work", { round: 1, thread_id: "work", status: "success" }),
  ];

  it("numbers every run of the work and says what led to it", () => {
    expect(
      workAttempts(history).map((attempt) => [
        attempt.number,
        attempt.cause,
        attempt.causeNotes,
        attempt.review?.decision ?? null,
      ]),
    ).toEqual([
      [1, "first", null, "CHANGES"],
      [2, "review", "No header", "APPROVE"],
      [3, "feedback", "Shorter, please", null],
    ]);
  });

  it("counts a merge conflict as the reason for the next attempt", () => {
    const attempts = workAttempts([
      entry("work"),
      entry("review", { decision: "APPROVE" }),
      entry("merge_conflict", { notes: "VF-2 changed app.py first" }),
      entry("work"),
    ]);
    expect(attempts[1]).toMatchObject({
      cause: "conflict",
      causeNotes: "VF-2 changed app.py first",
    });
  });

  it("tells the round for rare faults from a repeated review", () => {
    const history = [
      entry("work"),
      entry("review", { decision: "APPROVE" }),
      entry("done"),
      entry("tidy"),
    ];
    expect(openAttempt(item({ phase: "working", history }))?.cause).toBe(
      "tidy",
    );
    const attempts = workAttempts([
      ...history,
      entry("work"),
      entry("review", { decision: "CHANGES" }),
      entry("work"),
      entry("feedback", { notes: "Shorter" }),
      entry("work"),
    ]);
    expect(attempts.map(({ cause, tidied }) => [cause, tidied])).toEqual([
      ["first", false],
      ["tidy", true],
      ["review", true],
      ["feedback", false],
    ]);
    expect(isActivePhase("tidy VF-2, VF-3")).toBe(true);
  });

  it("keeps the block that ended an attempt, and no later one", () => {
    const [first, second] = workAttempts([
      entry("work"),
      entry("blocked", { reason: "Which address?" }),
      entry("feedback", { notes: "a@example.com" }),
      entry("started"),
      entry("work"),
      entry("review", { decision: "CHANGES" }),
      entry("stopped"),
    ]);
    expect(first?.ended?.reason).toBe("Which address?");
    expect(second?.ended).toBeNull();
  });

  it("names the attempt that runs now", () => {
    expect(openAttempt(item({ phase: "working", history: [] }))).toMatchObject({
      number: 1,
      state: "working",
      cause: "first",
    });
    expect(openAttempt(item({ phase: "reviewing", history }))).toMatchObject({
      number: 3,
      state: "reviewing",
    });
    expect(openAttempt(item({ phase: null, history }))).toBeNull();
  });

  it("tells an attempt that the server sent back from a reviewed one", () => {
    const back = entry("checks", { decision: "CHANGES", notes: "2 failed" });
    const [first, second] = workAttempts([
      entry("work", { status: "success" }),
      back,
      entry("work", { status: "success" }),
      entry("checks", { decision: "APPROVE" }),
      entry("review", { decision: "APPROVE" }),
    ]);
    expect(first).toMatchObject({ review: null, checks: back });
    expect(sentBack(first!)).toBe(true);
    expect(sentBack(second!)).toBe(false);
    expect(second).toMatchObject({
      cause: "checks",
      causeNotes: "2 failed",
      checks: { decision: "APPROVE" },
      review: { decision: "APPROVE" },
    });
    // Stopped before the next run: the attempt itself was over.
    expect(
      workAttempts([entry("work"), back, entry("stopped")])[0]?.ended,
    ).toBeNull();
  });

  it("names the attempt that the server runs", () => {
    expect(openAttempt(item({ phase: "checking", history }))).toMatchObject({
      number: 3,
      state: "checking",
    });
    expect(
      openAttempt(
        item({
          phase: "checking",
          history: [entry("work"), entry("checks", { decision: "CHANGES" })],
        }),
      ),
    ).toBeNull();
  });

  it("survives a missing history", () => {
    expect(workAttempts(null)).toEqual([]);
  });

  it("gives the last report of every finished part when no file changed", () => {
    const work = (reply: string) => entry("work", { reply });
    const part = (id: string, more: Partial<WorkItem>) =>
      item({ id, key: `VF-${id}`, title: id, parent_id: "p", ...more });
    const detail = {
      ...item({ id: "p", history: [entry("ready", { changed: [] })] }),
      subtasks: [
        part("1", { status: "done", history: [work("Draft"), work("Final")] }),
        part("2", { status: "blocked", history: [work("Not done")] }),
      ],
    };
    expect(workResult(detail).reports).toEqual([
      { key: "VF-1", title: "1", text: "Final" },
    ]);
    const single = {
      ...item({ history: [work("Answer"), entry("ready", { changed: [] })] }),
      subtasks: [],
    };
    expect(workResult(single).reports.map((r) => r.text)).toEqual(["Answer"]);
    single.history = [work("Answer"), entry("ready", { changed: ["a.md"] })];
    expect(workResult(single).reports).toEqual([]);
  });

  it("reads the result and where its files went", () => {
    const detail = {
      ...item({
        history: [
          ...history,
          entry("ready", {
            changed: ["outputs/report.md", 3 as never],
            deleted: ["outputs/old.md"],
          }),
        ],
      }),
      subtasks: [],
    };
    expect(workResult(detail).files).toEqual(["outputs/report.md"]);
    expect(workResult(detail).deleted).toEqual(["outputs/old.md"]);
    expect(workResult(detail).review?.decision).toBe("APPROVE");
    expect(workDelivery(detail)).toBeNull();
    // Without a chat the files stay where the agents made them.
    expect(
      workDelivery({
        history: [entry("accepted", { files: [], delivered: false })],
      }),
    ).toBeNull();
    expect(
      workDelivery({
        history: [
          entry("accepted", {
            files: ["outputs/report.md"],
            deleted: ["outputs/old.md"],
            delivered: true,
            aside: ["outputs/VF-1/app.py"],
          }),
        ],
      }),
    ).toEqual({
      files: ["outputs/report.md"],
      deleted: ["outputs/old.md"],
      aside: ["outputs/VF-1/app.py"],
    });
  });
});

describe("parts of an item", () => {
  const part = (id: string, more: Partial<WorkItem> = {}) =>
    item({ id, key: `VF-${id}`, parent_id: "p", ...more });
  const ids = (items: readonly WorkItem[]) => items.map((i) => i.id);

  it("leaves out dropped subtasks and falls back to the item", () => {
    const parent = item({ id: "p" });
    expect(
      ids(
        workParts({
          ...parent,
          subtasks: [part("a"), part("b", { status: "cancelled" })],
        }),
      ),
    ).toEqual(["a"]);
    expect(ids(workParts({ ...parent, subtasks: [] }))).toEqual(["p"]);
  });

  it("says what each part waits for and what may run with it", () => {
    const parts = [
      part("a", { depends_on: [] }),
      part("b", { depends_on: [] }),
      part("c", { depends_on: ["a", "b"] }),
      // Null waits for everything before it; the implied parts stay out.
      part("d", { depends_on: null }),
    ];
    const order = parts.map((p) => {
      const { after, together } = partOrder(p, parts);
      return [ids(after), ids(together)];
    });
    expect(order).toEqual([
      [[], ["b"]],
      [[], ["a"]],
      [["a", "b"], []],
      [["c"], []],
    ]);
  });

  it("does not wait for a finished part", () => {
    const parts = [
      part("a", { depends_on: [], status: "done" }),
      part("b", { depends_on: ["a"] }),
    ];
    expect(partOrder(parts[1]!, parts)).toEqual({ after: [], together: [] });
  });
});

describe("editing a proposal", () => {
  const proposal = {
    ...item({
      id: "p",
      title: "Report",
      assignee_kind: "agent",
      assignee: "lead_agent",
      reviewer_agent: "checker",
    }),
    subtasks: [
      item({
        id: "a",
        title: "Write",
        parent_id: "p",
        assignee_kind: "agent",
        assignee: "writer",
        reviewer_agent: "checker",
      }),
      item({ id: "b", title: "Draw", parent_id: "p" }),
    ],
  };

  it("sends nothing when nothing changed", () => {
    const draft = proposalDraft(proposal);
    expect(proposalPatches("p", draft, { ...draft })).toEqual([]);
  });

  it("sends one change per touched item", () => {
    const before = proposalDraft(proposal);
    const after = {
      ...before,
      title: "Short report",
      acceptance: false,
      parts: [
        { ...before.parts[0]!, agent: "lead_agent", model: "small" },
        { ...before.parts[1]!, title: "ignored", removed: true },
      ],
    };
    expect(proposalPatches("p", before, after)).toEqual([
      { itemId: "p", payload: { title: "Short report", acceptance: false } },
      {
        itemId: "a",
        payload: {
          assignee_kind: "agent",
          assignee: "lead_agent",
          model_name: "small",
        },
      },
      { itemId: "b", payload: { status: "cancelled" } },
    ]);
  });

  it("gives the whole work to a team, whose lead makes the parts anew", () => {
    const before = proposalDraft(proposal);
    expect(before.team).toBeNull();
    const after = { ...before, team: "t1" };
    expect(proposalPatches("p", before, after)).toEqual([
      { itemId: "p", payload: { assignee_kind: "team", assignee: "t1" } },
      { itemId: "a", payload: { status: "cancelled" } },
      { itemId: "b", payload: { status: "cancelled" } },
    ]);
    const given = proposalDraft({
      ...proposal,
      assignee_kind: "team",
      assignee: "t1",
      subtasks: [],
    });
    expect(given).toMatchObject({ team: "t1", agent: null, parts: [] });
    expect(
      proposalPatches("p", given, { ...given, team: null, agent: "writer" }),
    ).toEqual([
      { itemId: "p", payload: { assignee_kind: "agent", assignee: "writer" } },
    ]);
  });

  it("gives a new reviewer to every part that has another one", () => {
    const before = proposalDraft(proposal);
    expect(proposalPatches("p", before, withReviewer(before, null))).toEqual([
      { itemId: "p", payload: { reviewer_agent: null } },
      { itemId: "a", payload: { reviewer_agent: null } },
    ]);
  });
});

describe("the inbox", () => {
  const entry = (more: Partial<InboxEntry>): InboxEntry => ({
    kind: "work_item",
    id: "x",
    title: "Item",
    reason: null,
    updated_at: null,
    ...more,
  });

  it("shows a blocked subtask once, as the item that waits for it", () => {
    const merged = mergeSubtaskEntries([
      entry({
        id: "p",
        waiting_on: "subtask",
        thread_id: "s",
        source_thread_id: "chat",
        reason: "Subtask VF-2 is blocked",
      }),
      entry({
        id: "a",
        waiting_on: "user",
        thread_id: "s",
        reason: "Which address?",
      }),
      entry({ id: "other", waiting_on: "approval", thread_id: null }),
    ]);
    expect(merged.map((e) => [e.id, e.reason])).toEqual([
      ["p", "Which address?"],
      ["other", null],
    ]);
  });

  it("names each chat whose work waits once", () => {
    expect(
      threadsWithWaitingWork([
        entry({ source_thread_id: "chat" }),
        entry({ source_thread_id: "chat" }),
        entry({ source_thread_id: null }),
        entry({ kind: "thread", source_thread_id: "thread" }),
      ]),
    ).toEqual(["chat"]);
  });
});

describe("the review and replan loop", () => {
  const at = "2026-12-24T00:00:00Z";
  const entry = (kind: string, more: Partial<WorkHistoryEntry> = {}) =>
    ({ at, kind, ...more }) as WorkHistoryEntry;
  const point = {
    kind: "request",
    file: "web/app.py",
    problem: "The picker shows ids.",
    proof: "Pick from a list",
    fix: "Show names",
  };
  const blocked = (history: WorkHistoryEntry[], more: Partial<WorkItem> = {}) =>
    item({ status: "blocked", waiting_on: "user", history, ...more });

  it("reads points defensively", () => {
    expect(
      workPoints([point, { kind: 3, proof: "Seen twice" }, { file: "a" }, 7]),
    ).toEqual([
      point,
      { kind: "", file: "", problem: "", proof: "Seen twice", fix: "" },
    ]);
    expect(workPoints("none")).toEqual([]);
  });

  it("reads every known stop", () => {
    const open = { agent: "checker", fixed: 9, points: [point] };
    for (const code of ["same_point", "rounds", "elsewhere"]) {
      expect(readStop({ code, rounds: 6, ...open })).toEqual({
        code,
        fixed: 9,
        points: [point],
      });
    }
    for (const stop of [
      { code: "asks", agent: "a", question: "Which week?" },
      { code: "asks_in_thread", agent: "a" },
      { code: "checks", files: [{ path: "a.py", error: "line 3" }] },
      { code: "no_verdict", agent: "a" },
      { code: "clash", files: ["a.py"] },
      { code: "approval_open" },
      { code: "lead_asks", question: "Which footer?", key: "VF-3" },
      { code: "plan_rejected", error: "no block" },
      { code: "subtasks", keys: ["VF-3"] },
    ]) {
      expect(readStop(stop)).toEqual(stop);
    }
  });

  it("says why a run failed", () => {
    const cause = (status: string, stop_reason: string | null = null) => {
      const stop = readStop({
        code: "run_failed",
        who: "lead",
        status,
        stop_reason,
        model: null,
        error: "",
      });
      return stop?.code === "run_failed" ? `${stop.who} ${stop.cause}` : null;
    };
    expect(cause("timeout")).toBe("lead timeout");
    expect(cause("success", "step_budget_capped")).toBe("lead budget");
    expect(cause("interrupted")).toBe("lead cancelled");
    expect(cause("error")).toBe("lead error");
  });

  it("leaves a stop that it cannot tell to the server's own words", () => {
    for (const stop of [
      undefined,
      null,
      "rounds",
      { code: "something_new" },
      { code: "rounds", fixed: 1, points: [] },
      { code: "asks", agent: "a" },
      { code: "checks", files: "a.py" },
      { code: "subtasks", keys: [] },
    ]) {
      expect(readStop(stop)).toBeNull();
    }
  });

  it("takes the newest reason of a blocked item only", () => {
    const old = entry("blocked", { stop: { code: "approval_open" } });
    expect(workStop(blocked([old]))).toEqual({ code: "approval_open" });
    expect(workStop(blocked([old, entry("interrupted")]))).toEqual({
      code: "interrupted",
    });
    // Stored by a version without `stop`.
    expect(
      workStop(blocked([old, entry("blocked", { reason: "Failed" })])),
    ).toBeNull();
    expect(workStop(item({ status: "todo", history: [old] }))).toBeNull();
    expect(workStop(blocked([old], { waiting_on: "acceptance" }))).toBeNull();
    expect(workStop(blocked([], { history: null }))).toBeNull();
  });

  it("names only the subtasks that still need the user", () => {
    const parent = blocked(
      [
        entry("blocked", {
          stop: { code: "subtasks", keys: ["VF-2", "VF-3"] },
        }),
      ],
      { waiting_on: "subtask" },
    );
    const parts = (status: WorkItem["status"]) => [
      item({ key: "VF-2", status }),
      item({ key: "VF-3", status: "blocked" }),
    ];
    const keys = (value: Parameters<typeof workStop>[0]) => {
      const stop = workStop(value);
      return stop?.code === "subtasks" ? stop.keys : null;
    };
    expect(keys(parent)).toEqual(["VF-2", "VF-3"]);
    expect(keys({ ...parent, subtasks: parts("blocked") })).toEqual([
      "VF-2",
      "VF-3",
    ]);
    expect(keys({ ...parent, subtasks: parts("done") })).toEqual(["VF-3"]);
  });

  it("tells what the lead and the user decided about a part", () => {
    const continued = entry("continued", {
      files: 9,
      before: ["VF-80"],
      from: "coder",
    });
    const history = [
      entry("work", { changed: ["a.py"] }),
      entry("work", { changed: ["a.py", "b.py"] }),
      continued,
      entry("replaced"),
      entry("taken", { points: [point] }),
    ];
    expect(partFiles({ history })).toEqual(["a.py", "b.py"]);
    expect(partFiles({ history: null })).toEqual([]);
    // A `replaced` without a reason is from before, and adds nothing.
    expect(partDecisions({ history }).map(({ kind }) => kind)).toEqual([
      "continued",
      "taken",
    ]);
    expect(continuedPart(continued)).toEqual({
      before: ["VF-80"],
      files: 9,
      from: "coder",
    });
    expect(continuedPart(entry("continued", { files: "many" }))).toEqual({
      before: [],
      files: 0,
      from: "",
    });
  });

  it("names the changed plan as the reason for the next attempt", () => {
    const cause = (...more: WorkHistoryEntry[]) =>
      workAttempts([
        entry("work"),
        entry("review", { decision: "CHANGES" }),
        entry("blocked"),
        ...more,
        entry("work"),
      ]).at(-1)?.cause;
    expect(cause(entry("continued"))).toBe("plan");
    expect(cause(entry("feedback"), entry("continued"))).toBe("feedback");
    // A part that had not started yet simply starts.
    expect(workAttempts([entry("continued"), entry("work")]).at(0)?.cause).toBe(
      "first",
    );
  });

  it("tells the changes of a new plan from an old entry", () => {
    expect(
      planChange(entry("replanned", { subtasks: [{ key: "VF-2" }] })),
    ).toBeNull();
    expect(
      planChange(
        entry("replanned", {
          subtasks: [{ key: "VF-80" }, {}],
          kept: ["VF-77"],
          dropped: [{ key: "VF-79", reason: "Not needed" }, { reason: "x" }],
        }),
      ),
    ).toEqual({
      added: ["VF-80"],
      kept: ["VF-77"],
      dropped: [{ key: "VF-79", reason: "Not needed" }],
    });
  });

  it("reads what a waiting result leaves open", () => {
    const ready = entry("ready", {
      points: [{ ...point, key: "VF-7" }, { kind: "note" }],
      objection_points: [point],
      not_run: true,
    });
    const waiting = blocked([ready], { waiting_on: "acceptance" });
    expect(resultRemarks(waiting)).toEqual({
      id: `a ${at}`,
      points: [{ ...point, key: "VF-7" }],
      objections: [point],
      notRun: true,
      checks: null,
      broken: [],
    });
    expect(
      resultRemarks({ ...waiting, history: [entry("ready")] }),
    ).toMatchObject({ points: [], objections: [], notRun: false });
    expect(resultRemarks({ ...waiting, status: "done" })).toBeNull();
  });

  it("shows the newest run of a waiting result", () => {
    const run = (state: string, more = {}) => ({
      tests: { state, passed: 22, ...more },
    });
    const remarks = (...history: WorkHistoryEntry[]) =>
      resultRemarks(blocked(history, { waiting_on: "acceptance" }));
    const ready = entry("ready", { checks: run("not_run", { why: "off" }) });
    expect(remarks(ready)).toMatchObject({
      checks: { tests: { state: "not_run", why: "off" } },
      broken: [],
    });
    // The owner had it run again; an entry without a result does not count.
    expect(
      remarks(
        ready,
        entry("checks", {
          checks: run("failed", { failed: 2 }),
          points: [point],
        }),
        entry("checks", {}),
      ),
    ).toMatchObject({
      id: `a ${at}`,
      checks: { tests: { state: "failed", failed: 2, passed: 22 } },
      broken: [point],
    });
    // `ready` lists what is still broken as objections.
    expect(
      remarks(
        entry("checks", { checks: run("failed"), points: [point] }),
        entry("ready", { checks: run("passed") }),
      ),
    ).toMatchObject({ checks: { tests: { state: "passed" } }, broken: [] });
  });

  it("reads a run defensively and never takes an unknown state for a pass", () => {
    for (const value of [null, undefined, "passed", {}, { tests: "passed" }]) {
      expect(readChecks(value)).toBeNull();
    }
    expect(
      readChecks({
        tests: {
          state: "green",
          passed: "22",
          removed: ["a", 1],
          failed_tests: ["b"],
        },
        pages: {
          state: "failed",
          problems: [{ page: "/", text: 3 }, null],
          old: [{ page: "/a", text: "x" }],
        },
      }),
    ).toEqual({
      tests: {
        state: "not_run",
        why: "",
        detail: "",
        folder: "",
        passed: 0,
        failed: 0,
        oldFailures: [],
        removed: ["a"],
        skipped: [],
        failedTests: ["b"],
        unstable: [],
        missing: [],
        offline: [],
        unclear: [],
      },
      pages: {
        state: "failed",
        why: "",
        detail: "",
        opened: [],
        problems: [{ page: "/", text: "" }],
        unsure: [],
        old: [{ page: "/a", text: "x" }],
      },
    });
  });

  it("says how a run ended also when nobody decided", () => {
    const outcome = (decision: string | null, tests: string, pages?: string) =>
      checksOutcome({
        decision,
        checks: {
          tests: { state: tests },
          ...(pages && { pages: { state: pages } }),
        },
      });
    expect(outcome("CHANGES", "failed")).toBe("returned");
    // Only tests that failed before this work fail.
    expect(outcome("APPROVE", "failed")).toBe("passed");
    expect(outcome(null, "failed")).toBe("failed");
    expect(outcome(null, "not_run", "failed")).toBe("failed");
    expect(outcome(null, "passed")).toBe("passed");
    expect(outcome(null, "not_run")).toBe("not_run");
    expect(checksOutcome({ decision: null })).toBe("not_run");
  });

  it("sends the picked points word for word with the user's own text", () => {
    const labels = { file: "File", fix: "Fix" };
    const spaced = {
      ...point,
      problem: "  Two  spaces\nand a line ",
      file: "",
    };
    expect(pointNotes([point, spaced], " Keep it short ", labels)).toBe(
      "- The picker shows ids.\n  File: web/app.py\n  Fix: Show names\n" +
        "-   Two  spaces\nand a line \n  Fix: Show names\n\nKeep it short",
    );
    expect(pointNotes([], " Shorter ", labels)).toBe("Shorter");
    expect(pointNotes([], "  ", labels)).toBe("");
    expect(
      pointNotes([{ ...point, problem: "", proof: "", file: "" }], "", labels),
    ).toBe("- Show names");
  });
});

describe("work that goes on from a finished item", () => {
  const raw = (id: string, more: Record<string, unknown> = {}) => ({
    id,
    key: "",
    kind: "note",
    file: "",
    problem: `Problem ${id}`,
    proof: "",
    fix: "",
    given_to: null,
    ...more,
  });
  const done = (left: unknown, more: Partial<WorkItem> = {}) =>
    item({ status: "done", left, ...more });
  const labels = {
    file: "File",
    fix: "Fix",
    proof: "Proof",
    before: (problem: string) => `Broken before: ${problem}`,
    titleFor: (count: number) => `Fix ${count} points`,
  };
  const known = {
    agents: [{ name: "lead_agent" }, { name: "builder" }, { name: "checker" }],
    teams: [{ id: "web", reviewer_agent: "checker" }],
    models: [{ name: "big" }, { name: "small" }],
  };

  it("reads the points defensively and counts only errors that nobody took", () => {
    const left = [
      raw("a", { kind: "request" }),
      raw("b", { kind: "broken", given_to: "next" }),
      raw("c", { kind: "before" }),
      raw("d"),
      raw("", { kind: "broken" }),
      raw("e", { problem: "" }),
      raw("f", { kind: "later", given_to: "next" }),
      raw("g", { kind: "extra", when: "A shop is renamed" }),
      null,
    ];
    const { open, before, rare, extra, small } = groupLeft(
      leftPoints(done(left)),
    );
    expect(
      [open, rare, before, extra, small].map((of) => of.map(({ id }) => id)),
    ).toEqual([["a", "b"], ["f"], ["c"], ["g"], ["d"]]);
    expect(extra[0]?.when).toBe("A shop is renamed");
    expect(openErrors(done(left))).toBe(2);
    expect(leftPoints(done("broken"))).toEqual([]);
  });

  it("opens only from a finished item of a server that knows about it", () => {
    expect(canFollow(done([]))).toBe(true);
    expect(canFollow(item({ status: "done" }))).toBe(false);
    expect(canFollow(done([], { parent_id: "p" }))).toBe(false);
    expect(canFollow(item({ status: "blocked", left: [] }))).toBe(false);
  });

  it("finds the points again that were picked before the item was accepted", () => {
    const left = [
      raw("a", { file: "x.py" }),
      raw("b"),
      raw("c", { given_to: "next" }),
    ];
    const picked = leftPoints(done(left)).map((point) => ({
      ...point,
      id: "unknown",
    }));
    const ids = (points: typeof picked) =>
      pickedLeft(done(left), points).map(({ id }) => id);
    expect(ids(picked)).toEqual(["a", "b"]);
    expect(ids([{ ...picked[0]!, file: "y.py" }])).toEqual([]);
  });

  it("names the items whose agents hold a copy of the same chat", () => {
    const from = (id: string, more: Partial<WorkItem>) =>
      item({ id, source_thread_id: "chat", ...more });
    const finished = from("done", { status: "done" });
    const others = othersOnFiles(
      [
        finished,
        from("runs", { status: "in_progress" }),
        from("ready", { status: "blocked", waiting_on: "acceptance" }),
        from("proposal", { status: "blocked", waiting_on: "approval" }),
        from("later", { status: "todo" }),
        from("elsewhere", { status: "in_progress", source_thread_id: "b" }),
      ],
      finished,
    );
    expect(others.map(({ id }) => id)).toEqual(["runs", "ready"]);
    expect(othersOnFiles([item({ id: "b" })], item())).toEqual([]);
  });

  it("fills the form with the points and whoever did that work", () => {
    const team = {
      ...done(null, {
        assignee_kind: "team",
        assignee: "web",
        model_name: "big",
      }),
      subtasks: [
        item({
          id: "s",
          key: "VF-2",
          assignee_kind: "agent",
          assignee: "builder",
          model_name: "small",
        }),
      ],
    };
    const ofPart = leftPoints(
      done([
        raw("a", { key: "VF-2", file: "a.py", proof: "Open /a", fix: "Do it" }),
      ]),
    );
    expect(followDraft(team, ofPart, known, labels)).toEqual({
      title: "Problem a",
      description: "- Problem a\n  File: a.py\n  Proof: Open /a\n  Fix: Do it",
      assignee: "agent:builder",
      reviewer: "checker",
      model: "small",
      replaced: false,
    });
    // Points of several parts stay with the team, which has its own reviewer.
    const mixed = leftPoints(
      done([raw("a", { key: "VF-2" }), raw("b", { kind: "before" })]),
    );
    expect(followDraft(team, mixed, known, labels)).toEqual({
      title: "Fix 2 points",
      description: "- Problem a\n- Broken before: Problem b",
      assignee: "team:web",
      reviewer: NONE_VALUE,
      model: "big",
      replaced: false,
    });
    const mine = done([], { assignee_kind: "user", assignee: "me" });
    expect(followDraft(mine, [], known, labels)).toMatchObject({
      title: "",
      description: "",
      assignee: "agent:lead_agent",
      reviewer: "lead_agent",
      replaced: false,
    });
    // Its owner had chosen to have no reviewer.
    const alone = done([], { assignee_kind: "agent", assignee: "builder" });
    expect(followDraft(alone, [], known, labels)).toMatchObject({
      assignee: "agent:builder",
      reviewer: NONE_VALUE,
      replaced: false,
    });
  });

  it("puts a default in the place of what is gone, and says so", () => {
    const draft = (
      more: Partial<WorkItem>,
      lists: Partial<typeof known> = {},
    ) =>
      followDraft(
        done([], {
          assignee_kind: "agent",
          assignee: "builder",
          reviewer_agent: "checker",
          model_name: "big",
          ...more,
        }),
        leftPoints(done([raw("a", { problem: "Two lines\nof words" })])),
        { ...known, ...lists },
        labels,
      );
    expect(draft({})).toMatchObject({
      title: "Two lines",
      reviewer: "checker",
      replaced: false,
    });
    // Without a reviewer the result would go through unread.
    expect(draft({ reviewer_agent: "gone" })).toMatchObject({
      assignee: "agent:builder",
      reviewer: "lead_agent",
      replaced: true,
    });
    expect(draft({ assignee: "gone" })).toMatchObject({
      assignee: "agent:lead_agent",
      reviewer: "checker",
      replaced: true,
    });
    expect(draft({ assignee_kind: "team", assignee: "gone" })).toMatchObject({
      assignee: "agent:lead_agent",
      replaced: true,
    });
    expect(draft({ model_name: "gone" })).toMatchObject({
      model: null,
      replaced: true,
    });
    // Models that did not load are not gone.
    expect(draft({}, { models: [] })).toMatchObject({
      model: "big",
      replaced: false,
    });
  });
});

describe("words the user adds while the work goes on", () => {
  const at = "2026-12-26T10:00:00Z";
  const added = (notes: string, more = {}) => ({
    at,
    kind: "feedback",
    notes,
    live: true,
    ...more,
  });
  const work = (heard: number, more = {}) => ({
    at,
    kind: "work",
    status: "success",
    heard,
    ...more,
  });

  it("reach a part through the lead, and are then no redo by the user", () => {
    const passedOn = added("Page the results", { by_lead: true });
    const read = (...history: object[]) =>
      workAttempts(history as never).map(({ cause, causeNotes }) => [
        cause,
        causeNotes,
      ]);
    expect(read(work(0), passedOn, work(1))).toEqual([
      ["first", null],
      ["plan", "Page the results"],
    ]);
    expect(read(work(0), passedOn, added("In blue"), work(2)).at(-1)).toEqual([
      "feedback",
      "Page the results\n\nIn blue",
    ]);
  });

  it("are taken in by the plan or the finished run that had them", () => {
    const read = (...history: { at: string; kind: string }[]) =>
      ownerAdditions({ history }).map(({ text, takenIn }) => [text, takenIn]);
    expect(
      read(
        added("Blue\n\n(context)", { said: "Blue" }),
        { at, kind: "planned", heard: 1 } as never,
        added("Footer"),
        { at, kind: "replanned", heard: 1 } as never,
      ),
    ).toEqual([
      ["Blue", true],
      ["Footer", false],
    ]);
    // A run that failed or asked something has answered nothing.
    expect(read(added("Blue"), work(1, { status: "error" }))).toEqual([
      ["Blue", false],
    ]);
    expect(read(added("Blue"), work(1, { question: "Which?" }))).toEqual([
      ["Blue", false],
    ]);
    // Notes from the card are shown with the attempt, as before.
    expect(read(added("Again", { live: undefined }), work(1))).toEqual([]);
  });

  it("are the reason of the run that had them, not of the one they came into", () => {
    const runs = (...history: { at: string; kind: string }[]) =>
      workAttempts(history).map(({ cause, causeNotes }) => [cause, causeNotes]);
    expect(runs(added("Blue"), work(0), work(1))).toEqual([
      ["first", null],
      ["feedback", "Blue"],
    ]);
    expect(
      runs(
        work(0),
        added("Blue"),
        { at, kind: "review", decision: "CHANGES", notes: "Broken" } as never,
        work(1),
      )[1],
    ).toEqual(["feedback", "Blue"]);
    // An older history does not say what a run heard: it had everything before it.
    expect(
      runs(work(0), added("Again", { live: undefined }), {
        at,
        kind: "work",
      })[1],
    ).toEqual(["feedback", "Again"]);
  });
});

describe("work that waits for other work", () => {
  const base = { id: "b", key: "VF-1", title: "Page", state: "open" };
  const waiting = (overrides: Partial<WorkItem> = {}) =>
    item({
      status: "blocked",
      waiting_on: "items",
      assignee_kind: "agent",
      assignee: "builder",
      waits_for: [base, { ...base, id: "c", key: "VF-2", state: "ready" }],
      ...overrides,
    });

  it("needs nothing from the user, and can be run now or dropped", () => {
    expect(waitOf(waiting())).toBe("items");
    expect(baseKeys(openBases(waiting()))).toBe("VF-1");
    expect(groupItemsIntoColumns([waiting()]).todo).toHaveLength(1);
    expect(itemActions(waiting())).toEqual({
      approve: false,
      start: false,
      runNow: true,
      stop: false,
      accept: false,
      redo: false,
      decline: true,
    });
    expect(canDropOn(waiting(), "cancelled")).toBe(true);
    expect(canDropOn(waiting(), "done")).toBe(false);
  });

  it("tells which items a deletion stops", () => {
    const other = waiting({ id: "x" });
    expect(itemsWaitingFor(new Set(["b"]), [other])).toEqual([other]);
    // That result has arrived already.
    expect(itemsWaitingFor(new Set(["c"]), [other])).toEqual([]);
    expect(itemsWaitingFor(new Set(["b", "x"]), [other])).toEqual([]);
  });

  it("can be cancelled unless it runs, is cancelled or is a subtask", () => {
    expect(canCancel(waiting())).toBe(true);
    expect(canCancel(waiting({ waiting_on: "acceptance" }))).toBe(true);
    expect(canCancel(item({ status: "done" }))).toBe(true);
    expect(canCancel(item({ status: "cancelled" }))).toBe(false);
    expect(canCancel(item({ status: "todo", parent_id: "p" }))).toBe(false);
    expect(canCancel(item({ status: "in_progress", running: true }))).toBe(
      false,
    );
  });

  it("holds its stopped parts too", () => {
    const part = item({ id: "p", parent_id: "a", status: "blocked" });
    const columns = groupItemsIntoColumns([waiting(), part], "all", {
      showSubtasks: true,
    });
    expect(columns.todo.map(({ id }) => id)).toEqual(["a", "p"]);
    expect(columns.blocked).toEqual([]);
    expect(waitOf(columns.todo[1]!)).toBe("items");
  });

  it("comes back to the user when it did not start or its files never come", () => {
    const ready = waiting({ waits_for: [{ ...base, state: "ready" }] });
    expect(waitOf(ready)).toBe("user");
    expect(itemActions(ready)).toMatchObject({ start: true, runNow: false });
    const gone = waiting({
      waiting_on: "user",
      waits_for: [{ ...base, state: "gone" }],
      history: [
        {
          at: "2026-12-26T00:00:00Z",
          kind: "blocked",
          stop: { code: "base_gone", keys: ["VF-1"] },
        },
      ],
    });
    expect(workStop(gone)).toEqual({ code: "base_gone", keys: ["VF-1"] });
    expect(itemActions(gone)).toMatchObject({ start: true, decline: true });
    expect(groupItemsIntoColumns([gone]).blocked).toHaveLength(1);
  });
});
