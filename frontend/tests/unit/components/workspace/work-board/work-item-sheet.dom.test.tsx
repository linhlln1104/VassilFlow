import { afterEach, expect, rs, test } from "@rstest/core";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  item: null as unknown,
  update: rs.fn(),
  remove: rs.fn(),
}));
rs.mock("@/core/work-board/hooks", () => {
  const idle = () => ({ mutate: rs.fn(), isPending: false });
  return {
    useWorkItem: () => ({ data: mocks.item, isError: false }),
    useStartWorkItem: idle,
    useStopWorkItem: idle,
    useAcceptWorkItem: idle,
    useRedoWorkItem: idle,
    useDeclineWorkItem: idle,
    useTakeWorkPart: idle,
    useUpdateWorkItem: () => ({ mutate: mocks.update, isPending: false }),
    useWorkItems: () => ({ data: { items: [] } }),
    useInvalidateBoard: () => rs.fn(),
  };
});

rs.mock("@/core/work-board/api", () => ({ deleteWorkItem: mocks.remove }));

rs.mock("@/core/models/hooks", () => ({
  useModels: () => ({
    models: [{ name: "small", display_name: "Small", provider: "OpenAI" }],
  }),
}));

import { WorkItemSheet } from "@/components/workspace/work-board/work-item-sheet";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import type {
  AgentTeam,
  WorkItem,
  WorkItemDetail,
} from "@/core/work-board/types";

afterEach(cleanup);

const at = "2026-12-22T10:00:00Z";
const base: WorkItem = {
  id: "p",
  number: 1,
  key: "VF-1",
  title: "Web app",
  description: "",
  project_id: null,
  parent_id: null,
  status: "blocked",
  priority: "medium",
  position: 1,
  assignee_kind: "team",
  assignee: "team",
  reviewer_agent: null,
  source_thread_id: null,
  home_thread_id: null,
  phase: null,
  waiting_on: "user",
  blocked_reason: "Subtask VF-3 is blocked",
  acceptance: true,
  model_name: null,
  history: [],
  running: false,
  created_at: at,
  updated_at: at,
};

function renderSheet(teams: AgentTeam[] = []) {
  render(
    <I18nProvider initialLocale="en-US">
      <WorkItemSheet
        itemId="p"
        onOpenChange={() => undefined}
        lookups={{
          agents: [],
          hasCustomAgents: false,
          teams,
          models: [{ name: "small", display_name: "Small" }],
          projects: [],
          agentNames: new Map([["checker", "Checker"]]),
          teamNames: new Map(),
          projectNames: new Map(),
          modelNames: new Map([["small", "Small"]]),
        }}
      />
    </I18nProvider>,
  );
}

test("names the reviewer that the team brings", () => {
  mocks.item = { ...base, subtasks: [] } satisfies WorkItemDetail;
  renderSheet([
    {
      id: "team",
      name: "Web",
      description: "",
      lead_agent: "lead",
      reviewer_agent: "checker",
      members: [],
      created_at: at,
      updated_at: at,
    },
  ]);
  expect(screen.getByText("Checker")).toBeTruthy();
  expect(screen.queryByText(enUS.workBoard.sheet.noReviewer)).toBeNull();
});

test("shows what parallel subtasks wait for, their conflicts and the combined review", () => {
  const child = { ...base, parent_id: "p", status: "todo" as const };
  mocks.item = {
    ...base,
    phase: "subtasks VF-2, VF-3",
    history: [
      {
        at,
        kind: "merge_conflict",
        files: ["app.py", "util.py"],
        notes: "Another subtask changed app.py first.",
      },
      {
        at,
        kind: "combined_review",
        agent: "checker",
        decision: "CHANGES",
        notes: "The two parts disagree.",
        refused_tools: ["bash", "web_search"],
      },
    ],
    subtasks: [
      { ...child, id: "a", key: "VF-2", status: "done", depends_on: [] },
      {
        ...child,
        id: "b",
        key: "VF-3",
        depends_on: ["a"],
        home_thread_id: "worker-thread",
      },
      { ...child, id: "c", key: "VF-4", depends_on: ["a", "b"] },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.getByText("Two subtasks changed the same file")).toBeTruthy();
  expect(screen.getByText("app.py, util.py")).toBeTruthy();
  expect(screen.getByText(/Another subtask changed app.py/)).toBeTruthy();
  expect(screen.getByText("Review of the combined result")).toBeTruthy();
  expect(screen.getByText("Changes requested")).toBeTruthy();
  expect(screen.getByText(/The two parts disagree/)).toBeTruthy();
  expect(
    screen.getByText(
      "Not run, because they need your approval: bash, web_search",
    ),
  ).toBeTruthy();
  // Only a subtask that has a thread links to it.
  expect(
    screen.getAllByRole("link").map((el) => el.getAttribute("href")),
  ).toEqual(["/workspace/chats/worker-thread"]);
  // A finished subtask holds nobody up.
  expect(screen.getAllByText(/^after /).map((el) => el.textContent)).toEqual([
    "after VF-3",
  ]);
});

test("shows the new plan, the lead's question and what each model used", () => {
  const detail: WorkItemDetail = {
    ...base,
    usage: {
      runs: 3,
      total_tokens: 52408,
      models: [
        { model: "small", runs: 1, total_tokens: 52308 },
        { model: null, runs: 2, total_tokens: 100 },
      ],
    },
    history: [
      {
        at,
        kind: "replanned",
        key: "VF-2",
        reason: "still asks for changes",
        run_id: "r1",
        subtasks: [{}, {}],
        model: "small",
        total_tokens: 52308,
      },
      { at, kind: "needs_user", key: "VF-3", question: "Which footer text?" },
    ],
    subtasks: [
      {
        ...base,
        id: "c",
        key: "VF-2",
        parent_id: "p",
        status: "cancelled",
        usage: {
          runs: 1,
          total_tokens: 1000,
          models: [{ model: "small", runs: 1, total_tokens: 1000 }],
        },
      },
    ],
  };
  mocks.item = detail;
  renderSheet();
  expect(screen.getByText("small: 52,308 tokens, 1 run")).toBeTruthy();
  expect(screen.getByText("Unknown model: 100 tokens, 2 runs")).toBeTruthy();
  expect(screen.getByText("Planned again after VF-2: 2 subtasks")).toBeTruthy();
  expect(screen.getByText("still asks for changes")).toBeTruthy();
  expect(screen.getByText("small · 52K tokens")).toBeTruthy();
  expect(screen.getByText("The lead asks you")).toBeTruthy();
  expect(screen.getByText("Which footer text?")).toBeTruthy();
  // A subtask shows the display name of its model and who serves it.
  expect(screen.getByText("Small · 1K tokens")).toBeTruthy();
  expect(screen.getByText("OpenAI")).toBeTruthy();
});

test("opens the numbered attempts of a subtask with their reviews and sessions", () => {
  mocks.item = {
    ...base,
    status: "in_progress",
    waiting_on: null,
    blocked_reason: null,
    phase: "subtask VF-2",
    subtasks: [
      {
        ...base,
        id: "a",
        key: "VF-2",
        parent_id: "p",
        status: "in_progress",
        waiting_on: null,
        blocked_reason: null,
        phase: "working",
        home_thread_id: "work-thread",
        history: [
          { at, kind: "work", status: "success", thread_id: "work-thread" },
          {
            at,
            kind: "review",
            agent: "checker",
            decision: "CHANGES",
            notes: "The header is missing.",
            thread_id: "review-thread",
          },
        ],
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  // Closed, the row says how far the newest attempt is.
  expect(screen.queryByText("The header is missing.")).toBeNull();
  const toggle = screen.getByRole("button", { name: /VF-2/ });
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(toggle.textContent).toContain("2");
  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText(/Checker/)).toBeTruthy();
  expect(screen.getByText(/The header is missing/)).toBeTruthy();
  const copy = enUS.workBoard.attempts;
  expect(
    screen
      .getAllByRole("link", { name: copy.openSession })
      .map((link) => link.getAttribute("href")),
  ).toContain("/workspace/chats/work-thread");
  expect(
    screen.getByRole("link", { name: copy.openReview }).getAttribute("href"),
  ).toBe("/workspace/chats/review-thread");
});

test("changes whether the result waits, and leaves that to the item of a subtask", () => {
  mocks.item = {
    ...base,
    status: "todo",
    waiting_on: null,
    blocked_reason: null,
    subtasks: [],
  } satisfies WorkItemDetail;
  renderSheet();
  fireEvent.click(
    screen.getByRole("switch", { name: enUS.workBoard.sheet.acceptance }),
  );
  expect(mocks.update.mock.calls[0]?.[0]).toEqual({
    itemId: "p",
    payload: { acceptance: false },
  });
  cleanup();

  mocks.item = {
    ...base,
    parent_id: "parent",
    waiting_on: "user",
    subtasks: [],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.queryByRole("switch")).toBeNull();
  expect(screen.queryByTestId("work-item-actions")).toBeNull();
  expect(
    screen
      .getByRole("link", { name: enUS.workBoard.sheet.answerInParent })
      .getAttribute("href"),
  ).toBe("/workspace/work?item=parent");
});

test("tells an open objection from a failed delivery", () => {
  const ready = {
    ...base,
    home_thread_id: "session-1",
    waiting_on: "acceptance",
    subtasks: [],
    // The reason repeats the objection in the server's words.
    blocked_reason:
      "checker still asks for changes:\nThe total is still wrong.",
  };
  mocks.item = {
    ...ready,
    history: [
      {
        at,
        kind: "ready",
        objection: "The total is still wrong.",
        changed: ["outputs/new.md", "outputs/old.md"],
        deleted: ["outputs/old.md"],
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.getByText(enUS.workBoard.result.objection)).toBeTruthy();
  expect(screen.queryByText(enUS.workBoard.proposal.ready)).toBeNull();
  expect(screen.getAllByText(/The total is still wrong\./)).toHaveLength(1);
  // A deleted file has nothing to open.
  expect(screen.getByRole("link", { name: "outputs/new.md" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "outputs/old.md" })).toBeNull();
  expect(screen.getByText("outputs/old.md")).toBeTruthy();
  cleanup();

  mocks.item = {
    ...base,
    status: "done",
    waiting_on: null,
    subtasks: [],
    history: [
      { at, kind: "accepted", files: [], delivered: true, by_itself: true },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(
    screen.getByText(enUS.workBoard.history.acceptedByItself),
  ).toBeTruthy();
  cleanup();

  mocks.item = {
    ...ready,
    blocked_reason: "The chat is busy.",
    history: [{ at, kind: "ready", changed: [] }],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.queryByText(enUS.workBoard.result.objection)).toBeNull();
  expect(screen.getByText(enUS.workBoard.proposal.ready)).toBeTruthy();
  expect(screen.getByText("The chat is busy.")).toBeTruthy();
});

test("links an item to the one it goes on with", () => {
  const f = enUS.workBoard.follow;
  const h = enUS.workBoard.history;
  const show = (id: string | null) => {
    mocks.item = {
      ...base,
      status: "todo",
      waiting_on: null,
      blocked_reason: null,
      follows: { id, key: "VF-7" },
      subtasks: [],
      history: [
        { at, kind: "follows", key: "VF-7", points: ["a"] },
        { at, kind: "followed", key: "VF-9", points: ["a", "b"] },
        { at, kind: "followed", key: "VF-10", points: [] },
      ],
    };
    renderSheet();
  };
  show("before");
  expect(screen.getByText(f.ofLabel)).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "VF-7" }).getAttribute("href"),
  ).toContain("before");
  for (const text of [
    h.follows("VF-7"),
    h.followed("VF-9", 2),
    h.followed("VF-10", 0),
  ]) {
    expect(screen.getByText(text)).toBeTruthy();
  }
  cleanup();
  // The earlier item was deleted; its name still tells where this came from.
  show(null);
  expect(screen.queryByRole("link", { name: "VF-7" })).toBeNull();
  expect(screen.getByText("VF-7")).toBeTruthy();
});

test("asks before deleting and says that the sessions go too", async () => {
  mocks.item = { ...base, subtasks: [] } satisfies WorkItemDetail;
  renderSheet();
  const copy = enUS.workBoard.sheet;
  fireEvent.click(screen.getByRole("button", { name: copy.delete }));
  expect(mocks.remove).not.toHaveBeenCalled();
  const dialog = screen.getByRole("dialog", {
    name: copy.deleteTitle("VF-1", 1),
  });
  expect(dialog.textContent).toMatch(/session/i);
  mocks.remove.mockResolvedValue(undefined);
  fireEvent.click(
    within(dialog).getByRole("button", { name: copy.deleteAction(1) }),
  );
  await waitFor(() => expect(mocks.remove.mock.calls).toEqual([["p"]]));
});

const point = {
  kind: "broken",
  file: "app.py",
  problem: "Saving twice makes two rows.",
  proof: "Click Save twice",
  fix: "Disable the button",
};

test("tells the history of a part that stopped, went on and was taken", () => {
  const copy = enUS.workBoard;
  mocks.item = {
    ...base,
    parent_id: "parent",
    status: "blocked",
    blocked_reason: "raw words",
    can_take: true,
    subtasks: [],
    history: [
      { at, kind: "work", status: "success", changed: ["app.py"] },
      {
        at,
        kind: "review",
        agent: "checker",
        decision: "CHANGES",
        notes: "raw notes",
        points: [point],
      },
      {
        at,
        kind: "blocked",
        reason: "raw words",
        stop: {
          code: "same_point",
          agent: "checker",
          fixed: 2,
          points: [point],
        },
      },
      {
        at,
        kind: "continued",
        reason: "The API comes first.",
        files: 1,
        before: ["VF-80"],
        from: "checker",
      },
      {
        at,
        kind: "blocked",
        reason: "raw words",
        stop: {
          code: "run_failed",
          who: "worker",
          status: "timeout",
          stop_reason: null,
          model: "small",
          error: "",
        },
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  const text = document.body.textContent ?? "";
  // As the reason of the stop, and once more in the history.
  expect(
    screen.getAllByText(copy.stops.runFailed.timeout(copy.stops.who.worker)),
  ).toHaveLength(2);
  expect(screen.getAllByText(copy.parts.model("Small"))).toHaveLength(2);
  expect(
    screen.getByText(copy.history.continued("VF-80", 1, "Checker")),
  ).toBeTruthy();
  expect(screen.getByText("The API comes first.")).toBeTruthy();
  // In the attempt and in the history's review, not again in its stop.
  expect(screen.getAllByText(/Saving twice makes two rows/)).toHaveLength(2);
  expect(text).toContain(`${copy.points.proof}: Click Save twice`);
  expect(text).not.toContain("raw ");
  expect(
    screen.getByRole("button", { name: `${copy.actions.take} (VF-1)` }),
  ).toBeTruthy();
});

test("tells what a new plan keeps and drops, and why a part was replaced or taken", () => {
  const copy = enUS.workBoard.history;
  const child = { ...base, parent_id: "p", waiting_on: null };
  mocks.item = {
    ...base,
    history: [
      {
        at,
        kind: "replanned",
        key: "VF-77",
        reason: "raw words",
        subtasks: [{ key: "VF-80" }],
        kept: ["VF-77"],
        dropped: [{ key: "VF-79", reason: "VF-80 does it" }],
      },
      { at, kind: "interrupted" },
    ],
    subtasks: [
      {
        ...child,
        id: "a",
        key: "VF-79",
        status: "cancelled",
        history: [{ at, kind: "replaced", reason: "Not needed any more" }],
      },
      {
        ...child,
        id: "b",
        key: "VF-81",
        status: "done",
        history: [{ at, kind: "taken", points: [point] }],
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.getByText(copy.planChanged("VF-77"))).toBeTruthy();
  expect(
    screen.getByText(`${copy.planAdded("VF-80")} · ${copy.planKept("VF-77")}`),
  ).toBeTruthy();
  expect(
    screen.getByText(copy.planDropped("VF-79", "VF-80 does it")),
  ).toBeTruthy();
  expect(screen.getByText("Not needed any more")).toBeTruthy();
  expect(screen.getByText(copy.taken)).toBeTruthy();
  // The restart is why it waits.
  expect(screen.getByText(enUS.workBoard.stops.interrupted)).toBeTruthy();
  expect(document.body.textContent).not.toContain("raw words");
});

test("tells the server's own runs in the history and the attempts", () => {
  const tests = { state: "failed", failed: 2, passed: 20 };
  mocks.item = {
    ...base,
    status: "in_progress",
    phase: "checking",
    waiting_on: null,
    blocked_reason: null,
    subtasks: [],
    history: [
      { at, kind: "work", status: "success" },
      {
        at,
        kind: "checks",
        decision: "CHANGES",
        notes: "raw words",
        points: [point],
        checks: { tests },
      },
      { at, kind: "work", status: "success" },
      {
        at,
        kind: "checks",
        decision: "APPROVE",
        by_owner: true,
        checks: {
          tests: { state: "passed", passed: 22 },
          pages: { state: "passed", opened: ["/", "/login"] },
        },
      },
      {
        at,
        kind: "checks",
        decision: null,
        notes: "raw words",
        checks: { tests: { state: "not_run", why: "timeout" } },
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  const c = enUS.workBoard.checks;
  const entries = screen
    .getAllByRole("listitem")
    .map((entry) => entry.textContent ?? "")
    .filter((text) => text.startsWith(enUS.workBoard.history.checks));
  expect(entries).toHaveLength(3);
  const [notRun, passed, returned] = entries;
  expect(returned).toContain(c.outcomes.returned);
  expect(returned).toContain(c.testsFailed(2, 20));
  expect(returned).toContain(point.problem);
  expect(passed).toContain(c.outcomes.passed);
  expect(passed).toContain(c.byOwner);
  expect(passed).toContain(c.testsPassed(22));
  expect(passed).toContain(c.pagesPassed(2));
  expect(notRun).toContain(c.outcomes.not_run);
  expect(notRun).toContain(c.notRun.timeout(""));
  expect(document.body.textContent).not.toContain("raw words");

  const a = enUS.workBoard.attempts;
  expect(
    screen.getByText(a.summary(1, [a.finished, a.returned].join(a.separator))),
  ).toBeTruthy();
  expect(screen.getByText(a.summary(2, a.checking))).toBeTruthy();
  expect(screen.getByTestId("work-state").textContent).toBe(
    enUS.workBoard.phases.checking,
  );
});

test("lists open objections as points instead of the text", () => {
  mocks.item = {
    ...base,
    waiting_on: "acceptance",
    blocked_reason: "raw words",
    subtasks: [],
    history: [
      { at, kind: "ready", objection: "raw words", objection_points: [point] },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  const section = screen.getByTestId("work-objection");
  expect(section.textContent).toContain(enUS.workBoard.points.kinds.broken);
  expect(section.textContent).toContain(point.problem);
  expect(document.body.textContent).not.toContain("raw words");
  expect(screen.queryByTestId("work-result-points")).toBeNull();
});

test("lists rare faults, then suggestions with what makes them show, then small points", () => {
  const rare = { ...point, kind: "later" as const, problem: "Two windows" };
  const small = { ...point, kind: "note" as const, problem: "A long name" };
  const extra = {
    ...point,
    kind: "extra" as const,
    problem: "The shop leaves the totals",
    when: "A shop is renamed",
  };
  mocks.item = {
    ...base,
    waiting_on: "acceptance",
    subtasks: [],
    history: [
      { at, kind: "work", status: "success" },
      { at, kind: "review", decision: "APPROVE", points: [rare] },
      { at, kind: "tidy", points: [rare] },
      { at, kind: "work", status: "success" },
      { at, kind: "review", decision: "APPROVE", points: [rare, small] },
      { at, kind: "ready", points: [small, rare, extra] },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  const r = enUS.workBoard.result;
  const groups = [...document.querySelectorAll("fieldset")];
  expect(
    groups.map((group) => group.querySelector("legend")?.textContent),
  ).toEqual([r.rare(1), r.extra(1), r.points(1)]);
  expect(groups[1]!.textContent).toContain(
    `${enUS.workBoard.points.when}: A shop is renamed`,
  );
  // A pick means the place in the whole list, also when the groups change the order.
  fireEvent.click(within(groups[0]!).getByRole("checkbox"));
  expect(
    within(groups[2]!).getByRole<HTMLInputElement>("checkbox").checked,
  ).toBe(false);
  const text = document.body.textContent;
  expect(text).toContain("1 rare fault left for the final round");
  expect(text).toContain("final repair round");
});

test("keeps the proof and the fix of a small point folded", () => {
  const small = { ...point, kind: "note" as const, problem: "A long name" };
  mocks.item = {
    ...base,
    waiting_on: "acceptance",
    subtasks: [],
    history: [{ at, kind: "ready", points: [small, point] }],
  } satisfies WorkItemDetail;
  renderSheet();
  const list = screen.getByTestId("work-result-points");
  const folded = list.querySelectorAll("details");
  expect(folded).toHaveLength(1);
  expect(folded[0]?.open).toBe(false);
  expect(folded[0]?.textContent).toContain(small.proof);
  expect(list.querySelectorAll("label")[0]?.textContent).toBe(
    small.problem + small.file,
  );
  expect(list.querySelectorAll("label")[1]?.textContent).toContain(point.proof);
});
