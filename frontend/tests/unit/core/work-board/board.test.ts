import { describe, expect, it } from "@rstest/core";

import {
  assigneeName,
  BOARD_COLUMNS,
  canDrag,
  canDropOn,
  canStart,
  canStop,
  changedFiles,
  decodeAssignee,
  encodeAssignee,
  excerpt,
  formatTokens,
  groupItemsIntoColumns,
  historyNewestFirst,
  itemActions,
  matchesRosterQuery,
  mergeSubtaskEntries,
  NONE_VALUE,
  openAttempt,
  partOrder,
  positionAfter,
  proposalDraft,
  proposalPatches,
  sortInboxEntries,
  sortRoster,
  subtaskProgress,
  threadsWithWaitingWork,
  usageModels,
  waitOf,
  withReviewer,
  workAttempts,
  workDelivery,
  workParts,
  workResult,
  WORK_BOARD_ACTIVE_POLL_MS,
  workItemsRefetchInterval,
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
    expect(usageModels(usage, "Unknown")).toBe("small, Unknown");
    expect(
      usageModels({ runs: 0, total_tokens: 0, models: [] }, "Unknown"),
    ).toBeNull();
    expect(usageModels(undefined, "Unknown")).toBeNull();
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

describe("roster and inbox order", () => {
  const agents = [
    {
      name: "a",
      display_name: "Alpha",
      description: "",
      runs: 5,
      last_run_at: null,
    },
    {
      name: "b",
      display_name: "Beta",
      description: "writes docs",
      runs: 1,
      last_run_at: "2026-12-02T00:00:00Z",
    },
    {
      name: "c",
      display_name: "Gamma",
      description: "",
      runs: 9,
      last_run_at: "2026-12-01T00:00:00+00:00",
    },
  ];

  it("sorts by last activity with never-run agents last", () => {
    expect(sortRoster(agents, "last_activity").map((a) => a.name)).toEqual([
      "b",
      "c",
      "a",
    ]);
  });

  it("sorts by runs", () => {
    expect(sortRoster(agents, "runs").map((a) => a.name)).toEqual([
      "c",
      "a",
      "b",
    ]);
  });

  it("searches name, display name and description", () => {
    expect(agents.filter((a) => matchesRosterQuery(a, "DOCS"))).toHaveLength(1);
    expect(agents.filter((a) => matchesRosterQuery(a, "gam"))).toHaveLength(1);
    expect(agents.filter((a) => matchesRosterQuery(a, " "))).toHaveLength(3);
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
      delivered: true,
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
