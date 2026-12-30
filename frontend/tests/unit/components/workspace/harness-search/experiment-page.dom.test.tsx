import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  enabled: true,
  fetch: rs.fn<(url: string, init?: RequestInit) => Promise<Response>>(),
}));
rs.mock("next/navigation", () => ({
  useRouter: () => ({ push: rs.fn() }),
}));
rs.mock("@/core/api/fetcher", () => ({
  fetch: (url: string, init?: RequestInit) => mocks.fetch(url, init),
}));
rs.mock("@/core/config", () => ({
  getBackendBaseURL: () => "",
  getLangGraphBaseURL: () => "",
}));
rs.mock("@/core/features/hooks", () => ({
  useHarnessSearchFeature: () => ({
    enabled: mocks.enabled,
    maxK: 4,
    profile: "reference",
    isLoading: false,
  }),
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
  StartDialog: () => null,
}));
rs.mock("@/core/artifacts/hooks", () => ({
  useStandaloneArtifactContent: ({
    filepath,
    threadId,
  }: {
    filepath: string;
    threadId: string;
  }) => ({ content: `${threadId}:${filepath}` }),
}));
rs.mock("@/components/workspace/messages/markdown-content", () => ({
  MarkdownContent: ({ content }: { content: string }) => <p>{content}</p>,
}));

import { ExperimentPage } from "@/components/workspace/harness-search/experiment-page";
import { HARNESS_SEARCH_POLL_MS } from "@/core/harness-search/experiment";
import type {
  ExperimentDecision,
  ExperimentRecord,
  Rollout,
} from "@/core/harness-search/types";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

const copy = enUS.improve;
const at = "2026-12-22T10:00:00Z";

function rollout(label: string, over: Partial<Rollout> = {}): Rollout {
  return {
    label,
    thread_id: `t-${label}`,
    run_id: "r",
    status: "success",
    stop_reason: null,
    verification: null,
    changed: [],
    final_text: `Answer of ${label}`,
    artifacts: [],
    error: "",
    seconds: 65,
    tokens: 1200,
    ...over,
  };
}

const base: ExperimentRecord = {
  experiment_id: "hx_1",
  state: "succeeded",
  source_thread_id: "chat",
  project_id: null,
  task: "Fix the report",
  k: 1,
  mode: "parallel",
  created_at: at,
  decision: null,
  lesson_id: null,
};

const finished: ExperimentRecord = {
  ...base,
  result: {
    step: "finished",
    outcome: "completed",
    chosen: "agg1",
    harness_changed: true,
    rollouts: {
      base1: rollout("base1"),
      inv1: rollout("inv1"),
      dom1: rollout("dom1", { final_text: "" }),
      agg1: rollout("agg1", {
        changed: ["workspace/a.py", "outputs/old.bin"],
        deleted: ["outputs/old.bin"],
        verification: {
          verdict: "success",
          files_written: 1,
          files_checked: 1,
          files_failing_count: 0,
          tests: { passed: 2, failed: 0 },
        },
      }),
    },
  },
};

let record: ExperimentRecord;
let acceptAnswer: () => Response;

const calls = (suffix: string) =>
  mocks.fetch.mock.calls.filter(([url]) => url.endsWith(suffix));

function decide(decision: ExperimentDecision): Response {
  record = { ...record, decision };
  return Response.json({ ...base, decision });
}

beforeEach(() => {
  mocks.enabled = true;
  record = finished;
  mocks.fetch.mockReset();
  mocks.fetch.mockImplementation(async (url, init) => {
    if (url.endsWith("/accept")) return acceptAnswer();
    if (url.endsWith("/decline")) return decide({ action: "declined", at });
    if (url.endsWith("/cancel")) {
      record = { ...record, state: "cancelled" };
      return Response.json({ experiment_id: "hx_1", state: "cancelled" });
    }
    if (url.includes("/lessons") && init?.method === "DELETE") {
      return new Response(null, { status: 204 });
    }
    if (url.includes("/lessons")) {
      return Response.json({
        lessons: [
          {
            lesson_id: "hl_1",
            experience: { cue: "Reports", lesson: "Check the totals" },
          },
        ],
      });
    }
    if (url.includes("/rollouts/")) {
      return Response.json({
        files: [
          {
            path: "workspace/a.py",
            status: "changed",
            bytes: 3,
            diff: "-old line\n+new line",
          },
          { path: "outputs/old.bin", status: "deleted", bytes: 0, diff: null },
        ],
      });
    }
    return Response.json(record);
  });
  acceptAnswer = () => {
    const { label } = JSON.parse(
      calls("/accept").at(-1)![1]!.body as string,
    ) as { label: string };
    return decide({
      action: "accepted",
      label,
      files: ["workspace/a.py"],
      at,
    });
  };
});
afterEach(() => {
  cleanup();
  rs.useRealTimers();
});

function show() {
  const client = new QueryClient();
  const invalidate = rs.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <I18nProvider initialLocale="en-US">
        <ExperimentPage experimentId="hx_1" />
      </I18nProvider>
    </QueryClientProvider>,
  );
  return { client, invalidate };
}

const button = (name: string) => screen.getByRole("button", { name });

test("calls nothing while the feature is off", () => {
  mocks.enabled = false;
  show();
  expect(screen.getByTestId("improve-disabled")).toBeTruthy();
  expect(mocks.fetch).not.toHaveBeenCalled();
});

test("shows the offered result beside the plain one", async () => {
  show();
  const offered = await screen.findByTestId("improve-result-agg1");
  expect(within(offered).getByText(/1\.2K tokens/)).toBeTruthy();
  expect(within(offered).getByText(copy.run.tests(2, 0))).toBeTruthy();
  const plain = screen.getByTestId("improve-result-base1");
  // Checks that found nothing to say are left out.
  expect(within(plain).queryByText(copy.run.checks)).toBeNull();

  // Both sides show the same file, each from its own run.
  expect(
    within(offered).getByText("t-agg1:mnt/user-data/workspace/a.py", {
      normalizer: (text) => text.replace(":/", ":"),
    }),
  ).toBeTruthy();
  expect(within(plain).getByText(copy.results.missingFile)).toBeTruthy();
  const open = within(offered).getByRole<HTMLAnchorElement>("link");
  expect(open.href).toContain("/threads/t-agg1/artifacts/");
  expect(open.href).toContain("workspace/a.py");

  fireEvent.click(screen.getByRole("radio", { name: copy.results.changes }));
  expect(await within(offered).findByText("+new line")).toBeTruthy();
  // A deleted file has nothing to open.
  fireEvent.click(button("old.bin"));
  expect(within(offered).getByText(copy.results.deletedFile)).toBeTruthy();
  expect(within(offered).queryByRole("link")).toBeNull();
  fireEvent.click(button(copy.run.answer));
  expect(within(offered).getByText("Answer of agg1")).toBeTruthy();
  expect(within(plain).getByText("Answer of base1")).toBeTruthy();
});

test("says why a result is offered and which run each letter was", async () => {
  record = {
    ...finished,
    result: {
      ...finished.result,
      selection: {
        method: "selector",
        pool: ["base1", "agg1"],
        dropped: [],
        chosen: "agg1",
        why: "B has the right totals.",
        id_map: { A: "base1", B: "agg1" },
      },
    },
  };
  show();
  const why = await screen.findByTestId("improve-why");
  expect(within(why).getByText("B has the right totals.")).toBeTruthy();
  expect(why.textContent).toContain(
    copy.results.letter("B", copy.results.offered),
  );
});

test("a deleted conversation cannot take a result", async () => {
  record = { ...finished, source_title: null };
  show();
  await screen.findByTestId("improve-result-agg1");
  expect(screen.getByText(copy.results.sourceDeleted)).toBeTruthy();
  expect(
    screen.queryByRole("button", { name: copy.results.accept }),
  ).toBeNull();
  expect(screen.queryByRole("link", { name: copy.openChat })).toBeNull();
});

test("accepts the offered result and refreshes the conversation", async () => {
  const { invalidate } = show();
  await screen.findByTestId("improve-result-agg1");
  fireEvent.click(button(copy.results.accept));
  await screen.findByTestId("improve-decision");
  expect(JSON.parse(calls("/accept")[0]![1]!.body as string)).toEqual({
    label: "agg1",
  });
  expect(
    screen.getByRole("link", { name: copy.openChat }).getAttribute("href"),
  ).toBe("/workspace/chats/chat");
  const keys = invalidate.mock.calls.map(([filter]) =>
    JSON.stringify(filter?.queryKey),
  );
  expect(keys).toContain('["thread-messages","chat"]');
  expect(keys).toContain('["thread","chat"]');
  expect(keys).toContain('["artifact"]');
  expect(keys).toContain('["work-board"]');
  // One decision per experiment.
  expect(
    screen.queryByRole("button", { name: copy.results.accept }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: copy.results.decline }),
  ).toBeNull();
});

test("accepts another run's result instead", async () => {
  show();
  await screen.findByTestId("improve-result-agg1");
  const picker = screen.getByRole("combobox", {
    name: copy.results.compareWith,
  });
  fireEvent.keyDown(picker, { key: "Enter" });
  // The plain run and one more; the run that left nothing cannot be used.
  expect(screen.getAllByRole("option")).toHaveLength(2);
  fireEvent.keyDown(screen.getAllByRole("option")[1]!, { key: "Enter" });
  await screen.findByTestId("improve-result-inv1");
  fireEvent.click(button(copy.results.acceptRun(copy.run.names.habits(1, 1))));
  await screen.findByTestId("improve-decision");
  expect(JSON.parse(calls("/accept")[0]![1]!.body as string)).toEqual({
    label: "inv1",
  });
});

test("a result that is not whole is named and needs a confirmation", async () => {
  record = {
    ...finished,
    state: "failed",
    result: {
      outcome: "selection_failed",
      chosen: null,
      candidates: ["base1", "agg1"],
      rollouts: {
        base1: rollout("base1", { product: "valid", verified: true }),
        agg1: rollout("agg1", { product: "valid" }),
        inv1: rollout("inv1", {
          product: "partial",
          problems: [{ code: "missing_file", path: "outputs/a.csv" }],
        }),
      },
    },
  };
  show();
  // No result stands in for the choice that failed.
  await screen.findByTestId("improve-failure-selection_failed");
  expect(screen.queryByText(copy.results.offered)).toBeNull();
  expect(screen.getByTestId("improve-product-base1").textContent).toBe(
    copy.run.verified,
  );
  fireEvent.keyDown(
    screen.getByRole("combobox", { name: copy.results.compareWith }),
    { key: "Enter" },
  );
  fireEvent.keyDown(
    screen.getByRole("option", { name: copy.run.names.habits(1, 1) }),
    { key: "Enter" },
  );
  const card = await screen.findByTestId("improve-result-inv1");
  expect(within(card).getByText(copy.run.products.partial)).toBeTruthy();
  expect(
    within(card).getByTestId("improve-problems-inv1").textContent,
  ).toContain("outputs/a.csv");
  fireEvent.click(button(copy.results.acceptRun(copy.run.names.habits(1, 1))));
  expect(calls("/accept")).toHaveLength(0);
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: copy.results.acceptAnyway,
    }),
  );
  await screen.findByTestId("improve-decision");
  expect(JSON.parse(calls("/accept")[0]![1]!.body as string)).toEqual({
    label: "inv1",
    allow_incomplete: true,
  });
});

test("shows what each role cost and what makes it uncertain", async () => {
  const sum = (runs: number, calls: number, tokens: number) => ({
    runs,
    calls,
    failed_calls: runs === 5 ? 1 : 0,
    total_tokens: tokens,
    input_tokens: tokens,
    output_tokens: 0,
    cache_read_tokens: 0,
  });
  record = {
    ...finished,
    result: {
      ...finished.result,
      cost: {
        total: sum(5, 30, 250_000),
        to_result: sum(4, 25, 200_000),
        roles: { executor: sum(4, 25, 200_000), reflect: sum(1, 5, 0) },
        fallbacks: [
          // A session and the run of its harness share a label.
          ...["inv", "executor"].map((role) => ({
            label: "inv1",
            role,
            attempt: 1,
            reason: "the host used small",
          })),
        ],
        complete: false,
      },
    },
  };
  show();
  const cost = await screen.findByTestId("improve-spent");
  fireEvent.click(button(copy.cost.title));
  expect(
    within(cost).getByText(copy.cost.summary("250K", "200K")),
  ).toBeTruthy();
  const row = within(cost)
    .getByRole("rowheader", { name: copy.cost.roles.reflect })
    .closest("tr")!;
  // Use that nobody recorded is not zero.
  expect(row.textContent).toContain(copy.run.unknown);
  for (const text of [copy.cost.incomplete, copy.cost.failedCalls(1)]) {
    expect(within(cost).getByText(text)).toBeTruthy();
  }
  expect(within(cost).getByText(/the host used small/)).toBeTruthy();
});

test("says that nothing was written when files changed meanwhile", async () => {
  acceptAnswer = () =>
    Response.json(
      {
        detail: {
          code: "files_changed",
          message: "changed",
          files: ["workspace/a.py", "outputs/r.md"],
        },
      },
      { status: 409 },
    );
  show();
  await screen.findByTestId("improve-result-agg1");
  fireEvent.click(button(copy.results.accept));
  const conflict = await screen.findByTestId("improve-conflict");
  expect(conflict.getAttribute("role")).toBe("alert");
  expect(within(conflict).getByText("Nothing was written")).toBeTruthy();
  expect(
    within(conflict)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual(["workspace/a.py", "outputs/r.md"]);
  expect(screen.queryByTestId("improve-decision")).toBeNull();
});

test("declines only after a confirmation", async () => {
  show();
  await screen.findByTestId("improve-result-agg1");
  fireEvent.click(button(copy.results.decline));
  expect(calls("/decline")).toHaveLength(0);
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: copy.results.decline,
    }),
  );
  expect(await screen.findByText(copy.decision.declinedTitle)).toBeTruthy();
});

test.each([
  ["no_result", { state: "succeeded", outcome: "no_result" }],
  ["budget_exhausted", { state: "succeeded", outcome: "budget_exhausted" }],
  ["base_failed", { state: "failed", outcome: "base_failed" }],
  ["interrupted", { state: "interrupted", outcome: "running" }],
  ["cancelled", { state: "cancelled", outcome: "running" }],
  ["failed", { state: "failed", outcome: "running" }],
] as const)("explains %s and still offers the plain run", async (name, end) => {
  record = {
    ...base,
    state: end.state,
    error: "server text",
    result: { outcome: end.outcome, rollouts: { base1: rollout("base1") } },
  };
  show();
  const notice = await screen.findByTestId(`improve-failure-${name}`);
  expect(within(notice).getByText(copy.failures[name].title)).toBeTruthy();
  expect(within(notice).getByText(copy.chatUnchanged)).toBeTruthy();
  expect(within(notice).getByText(copy.plainUsable)).toBeTruthy();
  expect(within(notice).getByText(/server text/)).toBeTruthy();
  fireEvent.click(button(copy.results.acceptPlain));
  await screen.findByTestId("improve-decision");
  expect(JSON.parse(calls("/accept")[0]![1]!.body as string)).toEqual({
    label: "base1",
  });
});

test("offers nothing when no run left a result", async () => {
  record = {
    ...base,
    state: "failed",
    result: {
      outcome: "base_failed",
      rollouts: {
        base1: rollout("base1", {
          status: "error",
          final_text: "",
          error: "No model",
        }),
      },
    },
  };
  show();
  await screen.findByTestId("improve-failure-base_failed");
  expect(screen.queryByText(copy.plainUsable)).toBeNull();
  expect(screen.getByText(/No model/)).toBeTruthy();
  expect(
    screen.queryByRole("button", { name: copy.results.acceptPlain }),
  ).toBeNull();
});

test("polls while the work runs, stops after it, and can cancel", async () => {
  rs.useFakeTimers({ shouldAdvanceTime: true });
  const reads = () => calls("/experiments/hx_1").length;
  record = {
    ...base,
    state: "running",
    result: { outcome: "running", rollouts: { base1: rollout("base1") } },
  };
  show();
  const progress = await screen.findByTestId("improve-progress");
  expect(within(progress).getByText("1 of 8 steps finished")).toBeTruthy();
  expect(
    within(progress)
      .getByText(copy.progress.phases.edit)
      .closest("li")
      ?.getAttribute("aria-current"),
  ).toBe("step");
  // Nothing to decide on yet.
  expect(screen.queryByTestId("improve-result-base1")).toBeNull();

  const before = reads();
  await act(() => rs.advanceTimersByTimeAsync(HARNESS_SEARCH_POLL_MS + 100));
  expect(reads()).toBeGreaterThan(before);

  fireEvent.click(button(copy.progress.stop));
  await screen.findByTestId("improve-failure-cancelled");
  const after = reads();
  await act(() => rs.advanceTimersByTimeAsync(HARNESS_SEARCH_POLL_MS * 3));
  expect(reads()).toBe(after);
});

test("lets the user decide while the closing note is written", async () => {
  record = {
    ...finished,
    state: "running",
    result: { ...finished.result, outcome: "running" },
  };
  show();
  expect(await screen.findByText(copy.progress.readyEarly)).toBeTruthy();
  expect(button(copy.results.accept)).toBeTruthy();
});

test("keeps the technical record closed and can remove the lesson", async () => {
  record = { ...finished, lesson_id: "hl_1" };
  show();
  await screen.findByTestId("improve-result-agg1");
  expect(screen.queryByText(copy.technical.hint)).toBeNull();
  expect(calls("/lessons")).toHaveLength(0);
  fireEvent.click(button(copy.technical.title));
  expect(await screen.findByText("Check the totals")).toBeTruthy();
  fireEvent.click(button(copy.technical.removeLesson));
  fireEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", {
      name: copy.technical.removeLesson,
    }),
  );
  await waitFor(() => expect(calls("/lessons/hl_1")).toHaveLength(1));
});
