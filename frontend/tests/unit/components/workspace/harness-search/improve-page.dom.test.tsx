import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  enabled: true,
  useExperiments: rs.fn<() => unknown>(),
  lessons: [] as unknown[],
  cancel: rs.fn<(id: string) => Promise<unknown>>(),
  remove: rs.fn<(id: string) => Promise<void>>(),
  removeLesson: rs.fn<(id: string) => Promise<void>>(),
  refresh: rs.fn(),
  source: undefined as unknown,
}));
rs.mock("next/navigation", () => ({
  useRouter: () => ({ push: rs.fn() }),
}));
rs.mock("@/core/features/hooks", () => ({
  useHarnessSearchFeature: () => ({
    enabled: mocks.enabled,
    maxK: 1,
    isLoading: false,
  }),
}));
rs.mock("@/core/harness-search/hooks", () => ({
  useExperiments: mocks.useExperiments,
  useCancelExperiment: () => ({ mutateAsync: mocks.cancel, isPending: false }),
  useInvalidateExperiments: () => mocks.refresh,
  useLessons: () => ({ data: mocks.lessons }),
  useDeleteLesson: () => ({
    mutateAsync: mocks.removeLesson,
    isPending: false,
  }),
}));
rs.mock("@/core/harness-search/api", () => ({
  deleteExperiment: mocks.remove,
}));
rs.mock("@/components/workspace/workspace-container", () => {
  const Box = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  return {
    WorkspaceBody: Box,
    WorkspaceContainer: Box,
    WorkspaceHeader: () => null,
  };
});
rs.mock("@/components/workspace/harness-search/start-dialog", () => ({
  StartDialog: ({ open, source }: { open: boolean; source: unknown }) => {
    if (open) mocks.source = source;
    return null;
  },
}));

import { ImprovePage } from "@/components/workspace/harness-search/improve-page";
import type { ExperimentSummary } from "@/core/harness-search/types";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

const copy = enUS.improve;

function item(id: string, over: Partial<ExperimentSummary>): ExperimentSummary {
  return {
    experiment_id: id,
    state: "succeeded",
    task: `Task ${id}`,
    k: 1,
    mode: "focused",
    profile: "optimized",
    source_thread_id: "chat",
    source_title: "Sales",
    project_id: null,
    decision: null,
    ...over,
  } as ExperimentSummary;
}

const declined = { action: "declined", at: "2026-12-22T10:00:00Z" } as const;
const waiting = item("hx_wait", { chosen: "agg1", task: "Báo cáo quý" });
const running = item("hx_run", { state: "running", steps_done: 2 });
const done = [
  item("hx_a", { chosen: "agg1", decision: declined }),
  // Its conversation is gone, so nothing can be chosen any more.
  item("hx_b", { chosen: "agg1", source_title: null }),
];

beforeEach(() => {
  mocks.enabled = true;
  mocks.lessons = [];
  mocks.source = undefined;
  mocks.useExperiments.mockReset();
  mocks.useExperiments.mockReturnValue({
    data: { experiments: [done[0], running, waiting, done[1]], busy: true },
  });
  mocks.cancel.mockReset().mockResolvedValue({});
  mocks.remove.mockReset().mockResolvedValue();
  mocks.removeLesson.mockReset().mockResolvedValue();
});
afterEach(cleanup);

function show() {
  render(
    <I18nProvider initialLocale="en-US">
      <ImprovePage />
    </I18nProvider>,
  );
}

const group = (name: string) => screen.getByTestId(`improve-group-${name}`);
const openMenu = (title: string) =>
  fireEvent.keyDown(screen.getByRole("button", { name: copy.menu(title) }), {
    key: "Enter",
  });

test("puts what waits for a choice first and tells where each comes from", () => {
  show();
  expect(
    screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent),
  ).toEqual(["Waiting for you 1", "Running 1", "Finished 2"]);
  const link = within(group("waiting")).getByRole("link", {
    name: copy.compare,
  });
  expect(link.getAttribute("href")).toBe("/workspace/improve/hx_wait");
  expect(group("waiting").textContent).toContain(copy.from("Sales"));
  expect(group("done").textContent).toContain(copy.sourceDeleted);
  expect(group("active").textContent).toContain("2 of");
  fireEvent.click(
    within(group("active")).getByRole("button", { name: copy.progress.stop }),
  );
  expect(mocks.cancel).toHaveBeenCalledWith("hx_run");
});

test("finds a request without its accents", () => {
  show();
  const search = screen.getByRole("searchbox", { name: copy.search });
  fireEvent.change(search, { target: { value: "bao cao" } });
  expect(screen.getByText("Báo cáo quý")).toBeTruthy();
  expect(screen.queryByTestId("improve-group-done")).toBeNull();
  fireEvent.change(search, { target: { value: "nothing" } });
  expect(screen.getByText(copy.noMatches)).toBeTruthy();
});

test("runs a request again with its settings", () => {
  show();
  openMenu("Task hx_a");
  fireEvent.click(screen.getByRole("menuitem", { name: copy.startAgain }));
  expect(mocks.source).toMatchObject({
    threadId: "chat",
    task: "Task hx_a",
    mode: "focused",
    profile: "optimized",
  });
  // No conversation, no files to start from.
  openMenu("Task hx_b");
  expect(screen.queryByRole("menuitem", { name: copy.startAgain })).toBeNull();
});

test("a running one cannot be deleted", () => {
  show();
  openMenu("Task hx_run");
  expect(
    screen.queryByRole("menuitem", { name: copy.remove.action }),
  ).toBeNull();
});

test("deletes the finished ones and keeps a refused one with its reason", async () => {
  mocks.remove.mockImplementation(async (id) => {
    if (id === "hx_b") throw new Error("Still writing");
  });
  show();
  fireEvent.click(screen.getByRole("button", { name: copy.remove.clearDone }));
  expect(mocks.remove).not.toHaveBeenCalled();
  const dialog = screen.getByRole("dialog");
  fireEvent.click(
    within(dialog).getByRole("button", { name: copy.remove.confirm(2) }),
  );
  await waitFor(() =>
    expect(within(dialog).getByRole("alert").textContent).toContain(
      "Still writing",
    ),
  );
  expect(mocks.remove.mock.calls.map(([id]) => id)).toEqual(["hx_a", "hx_b"]);
  expect(mocks.refresh).toHaveBeenCalled();
  mocks.remove.mockResolvedValue();
  fireEvent.click(
    within(dialog).getByRole("button", { name: copy.remove.confirm(1) }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("lists the lessons and deletes one after a confirmation", async () => {
  mocks.lessons = [
    {
      lesson_id: "hl_1",
      task: "Fix the report",
      experience: { cue: "Reports", lesson: "Check the totals" },
    },
  ];
  show();
  expect(screen.queryByText("Check the totals")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: copy.lessons.title(1) }));
  expect(screen.getByText("Check the totals")).toBeTruthy();
  const name = copy.technical.removeLesson;
  fireEvent.click(screen.getByRole("button", { name }));
  expect(mocks.removeLesson).not.toHaveBeenCalled();
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", { name }),
  );
  await waitFor(() => expect(mocks.removeLesson).toHaveBeenCalledWith("hl_1"));
});

test("explains an empty list and a switched-off feature", () => {
  mocks.useExperiments.mockReturnValue({
    data: { experiments: [], busy: false },
  });
  show();
  expect(screen.getByText(copy.emptyTitle)).toBeTruthy();
  cleanup();
  mocks.useExperiments.mockClear();
  mocks.enabled = false;
  show();
  expect(screen.getByTestId("improve-disabled")).toBeTruthy();
  expect(mocks.useExperiments).not.toHaveBeenCalled();
});
