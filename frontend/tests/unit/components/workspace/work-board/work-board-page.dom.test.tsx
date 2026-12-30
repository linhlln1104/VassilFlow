import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactNode } from "react";

const mocks = rs.hoisted(() => ({
  items: [] as unknown[],
  replace: rs.fn(),
  createWorkItem: rs.fn(),
  startWorkItem: rs.fn(),
  updateWorkItem: rs.fn(),
  declineWorkItem: rs.fn(),
  deleteWorkItem: rs.fn(),
}));
rs.mock("next/navigation", () => ({
  usePathname: () => "/workspace/work",
  useRouter: () => ({ replace: mocks.replace }),
  useSearchParams: () => new URLSearchParams(),
}));
rs.mock("@/core/work-board/api", () => ({
  fetchWorkItems: async () => ({ items: mocks.items, agents_working: 1 }),
  createWorkItem: mocks.createWorkItem,
  startWorkItem: mocks.startWorkItem,
  updateWorkItem: mocks.updateWorkItem,
  declineWorkItem: mocks.declineWorkItem,
  deleteWorkItem: mocks.deleteWorkItem,
}));
rs.mock("@/core/threads/hooks", () => ({
  useInfiniteThreads: () => ({
    data: {
      pages: [
        [
          {
            thread_id: "chat",
            values: { title: "ERP chat" },
            metadata: {},
          },
        ],
      ],
    },
  }),
}));
rs.mock("@/components/workspace/work-board/use-work-lookups", () => ({
  useWorkLookups: () => ({
    projects: [],
    agents: [{ name: "lead_agent", display_name: "Default agent" }],
    teams: [],
    models: [{ name: "luna", display_name: "Luna" }],
    agentNames: new Map([
      ["coder", "Coder"],
      ["checker", "Checker"],
    ]),
    teamNames: new Map(),
    projectNames: new Map(),
  }),
}));
rs.mock("@/components/workspace/work-board/work-page-frame", () => ({
  WorkPageFrame: ({ children }: { children: ReactNode }) => children,
}));
rs.mock("@/components/workspace/work-board/work-item-dialog", () => ({
  WorkItemDialog: () => null,
}));
rs.mock("@/components/workspace/work-board/work-item-sheet", () => ({
  WorkItemSheet: () => null,
}));

import { WorkBoardPage } from "@/components/workspace/work-board/work-board-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import { updateLocalSettings } from "@/core/settings/store";
import type { WorkItem } from "@/core/work-board/types";

const at = "2026-12-23T08:00:00Z";
const parent: WorkItem = {
  id: "p",
  number: 1,
  key: "VF-1",
  title: "ERP",
  description: "",
  project_id: null,
  parent_id: null,
  status: "in_progress",
  priority: "medium",
  position: 1,
  assignee_kind: "agent",
  assignee: "coder",
  reviewer_agent: "checker",
  source_thread_id: null,
  home_thread_id: null,
  phase: "subtasks VF-3",
  waiting_on: null,
  blocked_reason: null,
  acceptance: true,
  model_name: null,
  history: [],
  running: true,
  created_at: at,
  updated_at: at,
};
const part = (number: number, more: Partial<WorkItem>): WorkItem => ({
  ...parent,
  id: `s${number}`,
  number,
  key: `VF-${number}`,
  title: `Part ${number}`,
  parent_id: "p",
  phase: null,
  running: false,
  depends_on: [],
  ...more,
});
const parts = [
  part(2, {
    status: "done",
    history: [
      { at, kind: "work", round: 1, status: "success" },
      { at, kind: "review", round: 1, agent: "checker", decision: "APPROVE" },
    ],
  }),
  part(3, { status: "in_progress", phase: "working", depends_on: ["s2"] }),
  part(4, { status: "todo", depends_on: ["s2", "s3"] }),
];

const column = (status: string) =>
  within(screen.getByTestId(`work-column-${status}`));
const show = async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nProvider initialLocale="en-US">
        <WorkBoardPage />
      </I18nProvider>
    </QueryClientProvider>,
  );
  await screen.findByTestId("work-board");
};

const openMenu = (name: string) =>
  fireEvent.keyDown(screen.getByRole("button", { name }), { key: "Enter" });

beforeEach(() => {
  mocks.items = [parent, ...parts];
});
afterEach(() => {
  cleanup();
  mocks.replace.mockReset();
  mocks.createWorkItem.mockReset();
  mocks.startWorkItem.mockReset();
  mocks.updateWorkItem.mockReset();
  mocks.declineWorkItem.mockReset();
  mocks.deleteWorkItem.mockReset();
  updateLocalSettings("workSubtasks", true);
  updateLocalSettings("workModel", undefined);
});

test("shows each subtask as a card in the column of its own state", async () => {
  await show();
  // The finished one is folded into its item, which is still open.
  expect(screen.queryByTestId("work-item-card-VF-2")).toBeNull();
  fireEvent.click(
    screen.getByRole("button", { name: "1 finished subtask of VF-1" }),
  );
  const done = within(column("in_progress").getByTestId("work-item-card-VF-2"));
  expect(done.getByText(/part of VF-1/)).toBeTruthy();
  expect(done.getByTestId("work-state").textContent).toBe("Done");
  expect(done.getByText("Attempt 1: approved by Checker")).toBeTruthy();

  const running = within(
    column("in_progress").getByTestId("work-item-card-VF-3"),
  );
  expect(running.getByTestId("work-state").textContent).toBe("Working");
  expect(running.queryByText(/Attempt 1/)).toBeNull();
  expect(column("in_progress").getByTestId("work-item-card-VF-1")).toBeTruthy();

  // VF-2 is done, so only the running subtask still holds this one back.
  const next = column("todo").getByTestId("work-item-card-VF-4");
  expect(within(next).getByText("Waits for VF-3")).toBeTruthy();
  fireEvent.click(next);
  expect(mocks.replace).toHaveBeenCalledWith("/workspace/work?item=s4", {
    scroll: false,
  });
});

test("says that the subtasks of a proposal wait for the approval", async () => {
  mocks.items = [
    { ...parent, status: "blocked", waiting_on: "approval", phase: null },
    part(2, { status: "todo" }),
  ];
  await show();
  expect(
    column("todo").getByText("Starts after you approve VF-1"),
  ).toBeTruthy();
});

test("hides the subtasks on request and remembers it", async () => {
  await show();
  openMenu("Display");
  fireEvent.click(
    screen.getByRole("menuitemcheckbox", { name: "Show subtasks" }),
  );
  expect(screen.queryByTestId("work-item-card-VF-3")).toBeNull();
  expect(screen.getByTestId("work-item-card-VF-1")).toBeTruthy();
  cleanup();
  await show();
  expect(screen.queryByTestId("work-item-card-VF-3")).toBeNull();
});

test("opens the subtasks of a finished item next to it", async () => {
  mocks.items = [
    { ...parent, status: "done", phase: null, running: false },
    part(2, { status: "done" }),
    part(3, { status: "done" }),
    part(4, { status: "cancelled" }),
  ];
  await show();
  expect(screen.queryByTestId("work-item-card-VF-2")).toBeNull();
  const toggle = screen.getByRole("button", { name: "2 subtasks of VF-1" });
  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  expect(column("done").getByTestId("work-item-card-VF-2")).toBeTruthy();
  expect(column("done").getByTestId("work-item-card-VF-3")).toBeTruthy();
  fireEvent.click(toggle);
  expect(screen.queryByTestId("work-item-card-VF-2")).toBeNull();
});

const own = (number: number, more: Partial<WorkItem>) =>
  part(number, { parent_id: null, ...more });
const { select, sheet } = enUS.workBoard;
const dialog = () => within(screen.getByRole("dialog"));

test("deletes one item from its card, after a question", async () => {
  mocks.items = [
    own(5, { status: "todo" }),
    part(6, { parent_id: "s5", status: "todo" }),
    own(7, {
      status: "blocked",
      waiting_on: "items",
      waits_for: [{ id: "s5", key: "VF-5", title: "Part 5", state: "open" }],
    }),
  ];
  mocks.deleteWorkItem.mockResolvedValue(undefined);
  await show();
  openMenu(enUS.workBoard.card.menu("VF-5"));
  fireEvent.click(screen.getByRole("menuitem", { name: sheet.delete }));
  await waitFor(() =>
    expect(dialog().getByText(sheet.deleteWaiting("VF-7"))).toBeTruthy(),
  );
  expect(dialog().getByText(/1 subtask/)).toBeTruthy();
  expect(mocks.deleteWorkItem).not.toHaveBeenCalled();
  fireEvent.click(dialog().getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(mocks.deleteWorkItem.mock.calls).toEqual([["s5"]]);
});

test("deletes the picked items, leaves the running one and keeps a refused one", async () => {
  mocks.items = [
    own(5, { status: "todo" }),
    own(6, { status: "done" }),
    own(7, { status: "in_progress", running: true }),
    own(8, { status: "todo" }),
  ];
  mocks.deleteWorkItem.mockImplementation(async (id: string) => {
    if (id === "s6") throw new Error("Session is busy");
  });
  await show();
  fireEvent.click(screen.getByRole("button", { name: select.start }));
  for (const number of [5, 6, 7]) {
    fireEvent.click(
      screen.getByRole("checkbox", {
        name: select.pick(`VF-${number}`, `Part ${number}`),
      }),
    );
  }
  // Picking never opens the card.
  expect(mocks.replace).not.toHaveBeenCalled();
  expect(screen.getByText(select.count(3))).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: sheet.delete }));
  expect(dialog().getByText(sheet.deleteRunning("VF-7"))).toBeTruthy();
  fireEvent.click(
    dialog().getByRole("button", { name: sheet.deleteAction(2) }),
  );
  await waitFor(() =>
    expect(dialog().getByText("Session is busy")).toBeTruthy(),
  );
  expect(mocks.deleteWorkItem.mock.calls).toEqual([["s5"], ["s6"]]);
  // Only the refused one is tried again.
  expect(dialog().getByText(sheet.deleteTitle("VF-6", 1))).toBeTruthy();
});

test("deletes a finished column as the filter shows it", async () => {
  mocks.items = [
    own(5, { status: "done" }),
    own(6, { status: "done", assignee_kind: "team" }),
    own(7, { status: "todo" }),
  ];
  mocks.deleteWorkItem.mockResolvedValue(undefined);
  await show();
  expect(
    screen.queryByRole("button", { name: enUS.workBoard.columnMenu("To do") }),
  ).toBeNull();
  fireEvent.click(screen.getByRole("radio", { name: "Agents" }));
  openMenu(enUS.workBoard.columnMenu("Done"));
  fireEvent.click(
    screen.getByRole("menuitem", { name: enUS.workBoard.deleteColumn(1) }),
  );
  fireEvent.click(dialog().getByRole("button", { name: "Delete" }));
  await waitFor(() =>
    expect(mocks.deleteWorkItem.mock.calls).toEqual([["s5"]]),
  );
});

test("cancels the picked items, each in the way its state allows", async () => {
  mocks.items = [
    own(5, { status: "todo" }),
    own(6, { status: "blocked", waiting_on: "acceptance" }),
    own(7, { status: "in_progress", running: true }),
  ];
  await show();
  fireEvent.click(screen.getByRole("button", { name: select.start }));
  fireEvent.click(screen.getByRole("button", { name: select.all(3) }));
  fireEvent.click(screen.getByRole("button", { name: select.cancel(2) }));
  await waitFor(() =>
    expect(mocks.declineWorkItem.mock.calls).toEqual([["s6"]]),
  );
  expect(mocks.updateWorkItem.mock.calls).toEqual([
    ["s5", { status: "cancelled" }],
  ]);
});

test("searches, and says how to come back from an empty result", async () => {
  await show();
  const search = screen.getByRole("searchbox");
  fireEvent.change(search, { target: { value: "part 4" } });
  expect(screen.getByTestId("work-item-card-VF-4")).toBeTruthy();
  expect(screen.queryByTestId("work-item-card-VF-3")).toBeNull();
  fireEvent.change(search, { target: { value: "nothing like it" } });
  fireEvent.click(
    screen.getByRole("button", { name: enUS.workBoard.clearFilters }),
  );
  expect(screen.getByTestId("work-item-card-VF-1")).toBeTruthy();
});

const quick = enUS.workBoard.quick;
const box = () => screen.getByLabelText<HTMLTextAreaElement>(quick.label);

test("counts open errors on a finished card, never small points", async () => {
  const left = (id: string, kind: string) => ({
    id,
    kind,
    problem: id,
    given_to: null,
  });
  mocks.items = [
    {
      ...parent,
      status: "done",
      phase: null,
      running: false,
      left: [left("a", "broken"), left("b", "before"), left("c", "note")],
    },
    part(7, {
      parent_id: null,
      status: "done",
      left: [left("d", "note")],
      follows: { id: "p", key: "VF-1" },
    }),
  ];
  await show();
  const f = enUS.workBoard.follow;
  const done = column("done");
  expect(done.getAllByText(f.openErrors(2))).toHaveLength(1);
  expect(done.queryByText(f.openErrors(1))).toBeNull();
  expect(done.getByText(f.of("VF-1"))).toBeTruthy();
});

test("turns one sentence into a running item", async () => {
  updateLocalSettings("workModel", "luna");
  mocks.createWorkItem.mockResolvedValue({ ...parent, id: "new" });
  mocks.startWorkItem.mockResolvedValue({ ...parent, id: "new" });
  await show();
  const assign = screen.getByRole<HTMLButtonElement>("button", {
    name: quick.assign,
  });
  expect(assign.disabled).toBe(true);
  fireEvent.change(box(), { target: { value: " Add an export " } });
  // Enter that ends a composed Vietnamese letter does not send.
  fireEvent.keyDown(box(), { key: "Enter", keyCode: 229 });
  fireEvent.keyDown(box(), { key: "Enter", shiftKey: true });
  expect(mocks.createWorkItem).not.toHaveBeenCalled();
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(mocks.startWorkItem).toHaveBeenCalledWith("new"));
  expect(mocks.createWorkItem.mock.calls).toEqual([
    [
      {
        title: "Add an export",
        description: "",
        project_id: null,
        status: "todo",
        priority: "medium",
        assignee_kind: "agent",
        assignee: "lead_agent",
        reviewer_agent: "lead_agent",
        model_name: "luna",
        acceptance: true,
        source_thread_id: null,
      },
    ],
  ]);
  await waitFor(() => expect(box().value).toBe(""));
});

test("keeps the text when no item was made, and never makes a second one", async () => {
  mocks.createWorkItem.mockRejectedValueOnce(new Error("offline"));
  await show();
  fireEvent.change(box(), { target: { value: "Add an export" } });
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(mocks.createWorkItem).toHaveBeenCalledTimes(1));
  expect(box().value).toBe("Add an export");

  mocks.createWorkItem.mockResolvedValue({ ...parent, id: "new" });
  mocks.startWorkItem.mockRejectedValue(new Error("needs a sandbox"));
  await waitFor(() =>
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: quick.assign })
        .disabled,
    ).toBe(false),
  );
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(box().value).toBe(""));
  expect(mocks.startWorkItem).toHaveBeenCalledTimes(1);
});
