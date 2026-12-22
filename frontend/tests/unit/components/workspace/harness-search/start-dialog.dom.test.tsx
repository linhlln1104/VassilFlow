import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  maxK: 4,
  lastRequest: "Summarise the notes",
  mutate:
    rs.fn<
      (
        payload: unknown,
        options: { onSuccess: (item: { experiment_id: string }) => void },
      ) => void
    >(),
  error: null as Error | null,
}));
rs.mock("@/core/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "owner" } }),
}));
rs.mock("@/core/features/hooks", () => ({
  useHarnessSearchFeature: () => ({
    enabled: true,
    maxK: mocks.maxK,
    isLoading: false,
  }),
}));
rs.mock("@/core/harness-search/hooks", () => ({
  useStartExperiment: () => ({
    mutate: mocks.mutate,
    isPending: false,
    isError: mocks.error !== null,
    error: mocks.error,
  }),
  useLastUserRequest: (threadId: string | null) => ({
    data: threadId ? mocks.lastRequest : undefined,
  }),
}));
rs.mock("@/core/models/use-model-choices", () => ({
  useModelChoices: () => ({
    models: [
      { name: "big", display_name: "Big model" },
      { name: "small", display_name: "Small model" },
    ],
  }),
}));
rs.mock("@/core/settings", () => ({
  useThreadSettings: () => [{ context: { model_name: "big", mode: "pro" } }],
}));
rs.mock("@/core/threads/hooks", () => ({
  buildRunContext: () => ({
    thread_id: "t1",
    model_name: "big",
    is_plan_mode: true,
    subagent_enabled: false,
  }),
  useInfiniteThreads: () => ({
    isPending: false,
    isError: false,
    data: {
      pages: [
        [
          { thread_id: "t1", values: { title: "Notes" }, metadata: {} },
          {
            thread_id: "t2",
            values: { title: "Other agent" },
            metadata: { agent_name: "coder" },
          },
        ],
      ],
    },
  }),
}));

import {
  StartDialog,
  type StartSource,
} from "@/components/workspace/harness-search/start-dialog";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

const copy = enUS.improve.start;
const onStarted = rs.fn();
const onOpenChange = rs.fn();

beforeEach(() => {
  mocks.maxK = 4;
  mocks.error = null;
  mocks.mutate.mockReset();
  onStarted.mockReset();
  onOpenChange.mockReset();
});
afterEach(cleanup);

const fromChat: StartSource = {
  threadId: "t1",
  projectId: null,
  task: "Fix the report",
};

function show(source: StartSource | null = fromChat) {
  render(
    <I18nProvider initialLocale="en-US">
      <StartDialog
        open
        onOpenChange={onOpenChange}
        source={source}
        onStarted={onStarted}
      />
    </I18nProvider>,
  );
}

function choose(label: string, option: string) {
  const trigger = screen.getByRole("combobox", { name: label });
  fireEvent.keyDown(trigger, { key: "Enter" });
  const item = within(screen.getByRole("listbox")).getByRole("option", {
    name: option,
  });
  fireEvent.keyDown(item, { key: "Enter" });
}

const start = () =>
  screen.getByRole<HTMLButtonElement>("button", { name: copy.submit });

test("says what will happen and starts with the chat's settings", () => {
  show();
  for (const line of [copy.unchanged, copy.filesOnly, copy.takesLong]) {
    expect(screen.getByText(line)).toBeTruthy();
  }
  expect(screen.getByTestId("improve-cost").textContent).toContain(
    "4 full runs of the request",
  );
  // One final needs no choice between several.
  expect(screen.queryByRole("combobox", { name: copy.mode })).toBeNull();
  fireEvent.click(start());
  expect(mocks.mutate.mock.calls[0]![0]).toEqual({
    source_thread_id: "t1",
    task: "Fix the report",
    k: 1,
    mode: "parallel",
    editor_model: null,
    context: {
      model_name: "big",
      is_plan_mode: true,
      subagent_enabled: false,
    },
  });
  mocks.mutate.mock.calls[0]![1].onSuccess({ experiment_id: "hx_1" });
  expect(onOpenChange).toHaveBeenCalledWith(false);
  expect(onStarted).toHaveBeenCalledWith("hx_1");
});

test("sends the chosen size, mode and editing model and shows their cost", () => {
  show();
  choose(copy.size, copy.sizeOption(2, 8));
  expect(screen.getByTestId("improve-cost").textContent).toContain(
    "8 full runs of the request",
  );
  expect(screen.getByText("1 session to pick the best result")).toBeTruthy();
  choose(copy.mode, copy.modes.sequential);
  choose(copy.editorModel, "Small model");
  fireEvent.change(screen.getByRole("textbox", { name: copy.task }), {
    target: { value: "  Fix all reports  " },
  });
  fireEvent.click(start());
  expect(mocks.mutate.mock.calls[0]![0]).toMatchObject({
    task: "Fix all reports",
    k: 2,
    mode: "sequential",
    editor_model: "small",
  });
});

test("offers no size on a server that allows one only", () => {
  mocks.maxK = 1;
  show({ ...fromChat, k: 3 });
  expect(screen.queryByRole("combobox", { name: copy.size })).toBeNull();
  fireEvent.click(start());
  expect(mocks.mutate.mock.calls[0]![0]).toMatchObject({ k: 1 });
});

test("from the page it asks for a conversation and takes its last request", () => {
  show(null);
  expect(start().disabled).toBe(true);
  fireEvent.keyDown(screen.getByRole("combobox", { name: copy.chat }), {
    key: "Enter",
  });
  // The runs use the default agent, so another agent's chat is not offered.
  expect(
    screen.getAllByRole("option").map((option) => option.textContent),
  ).toEqual(["Notes"]);
  fireEvent.keyDown(screen.getByRole("option"), { key: "Enter" });
  expect(
    screen.getByRole<HTMLTextAreaElement>("textbox", { name: copy.task }).value,
  ).toBe("Summarise the notes");
  expect(start().disabled).toBe(false);
});

test("keeps the request and shows the server's reason after a refusal", () => {
  mocks.error = new Error("Another experiment is running");
  show();
  expect(screen.getByRole("alert").textContent).toContain(
    "Another experiment is running",
  );
  expect(
    screen.getByRole<HTMLTextAreaElement>("textbox", { name: copy.task }).value,
  ).toBe("Fix the report");
});
