import { afterEach, beforeEach, describe, expect, it, rs } from "@rstest/core";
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

import { WorkProposalCard } from "@/components/workspace/messages/work-proposal-card";
import { GatewayApiError } from "@/core/api/errors";
import { I18nProvider } from "@/core/i18n/context";
import { setLocaleInCookie } from "@/core/i18n/cookies";
import { enUS } from "@/core/i18n/locales/en-US";
import { viVN } from "@/core/i18n/locales/vi-VN";
import type { WorkItem, WorkItemDetail } from "@/core/work-board/types";

import { expectNoRawIdentifiers } from "../../../helpers/readable";

const api = rs.hoisted(() => {
  class WorkFilesChangedError extends Error {
    constructor(
      message: string,
      readonly files: string[],
    ) {
      super(message);
    }
  }
  return {
    WorkFilesChangedError,
    fetchWorkItem: rs.fn(),
    startWorkItem: rs.fn(),
    stopWorkItem: rs.fn(),
    acceptWorkItem: rs.fn(),
    redoWorkItem: rs.fn(),
    declineWorkItem: rs.fn(),
    takeWorkPart: rs.fn(),
    updateWorkItem: rs.fn(),
    runWorkChecks: rs.fn(),
    createWorkItem: rs.fn(),
    fetchWorkItems: rs.fn(),
  };
});
const projects = rs.hoisted(() => ({
  list: undefined as unknown[] | undefined,
  environments: undefined as
    | { name: string; description: string }[]
    | undefined,
  create: rs.fn(),
}));
const board = rs.hoisted(() => ({ enabled: true, isLoading: false }));

rs.mock("@/core/work-board/api", () => ({
  ...api,
  createAgentTeam: rs.fn(),
  deleteAgentTeam: rs.fn(),
  deleteWorkItem: rs.fn(),
  fetchAgentRoster: async () => ({
    agents: [{ name: "checker", display_name: "Checker", model: null }],
  }),
  fetchAgentTeams: async () => [
    {
      id: "t1",
      name: "Web team",
      description: "",
      lead_agent: "lead",
      reviewer_agent: "checker",
      members: [{ agent: "builder", role: "Pages" }],
    },
  ],
  fetchWorkInbox: rs.fn(),
  updateAgentTeam: rs.fn(),
}));
rs.mock("@/core/features/hooks", () => ({ useWorkBoardFeature: () => board }));
rs.mock("@/core/models/hooks", () => ({
  useModels: () => ({ models: [{ name: "small", display_name: "Small" }] }),
}));
rs.mock("@/core/projects/hooks", () => ({
  useProjects: () => ({ data: projects.list }),
  useProjectsConfig: () => ({
    data: { check_environments: projects.environments },
  }),
  useCreateProject: () => ({ mutate: projects.create, isPending: false }),
}));
rs.mock("@/core/threads/delivery", () => ({ refreshDeliveredThread: rs.fn() }));

const at = "2026-12-22T10:00:00Z";
const copy = enUS.workBoard;
const proposal = { id: "item", key: "VF-1", title: "Weekly report" };

function part(overrides: Partial<WorkItem>): WorkItem {
  return {
    id: "a",
    number: 2,
    key: "VF-2",
    title: "Collect the numbers",
    description: "",
    project_id: null,
    parent_id: "item",
    depends_on: [],
    status: "todo",
    priority: "medium",
    position: 1,
    assignee_kind: "agent",
    assignee: "lead_agent",
    assignee_model: "small",
    reviewer_agent: "checker",
    source_thread_id: null,
    home_thread_id: null,
    phase: null,
    waiting_on: null,
    blocked_reason: null,
    acceptance: true,
    model_name: null,
    history: [],
    running: false,
    created_at: at,
    updated_at: at,
    ...overrides,
  };
}

function detail(overrides: Partial<WorkItemDetail> = {}): WorkItemDetail {
  return {
    ...part({
      id: "item",
      number: 1,
      key: "VF-1",
      title: "Weekly report",
      description: "One page for the team.",
      parent_id: null,
      status: "blocked",
      waiting_on: "approval",
      source_thread_id: "chat",
    }),
    subtasks: [
      part({}),
      part({
        id: "b",
        key: "VF-3",
        title: "Draw the chart",
        reviewer_agent: null,
      }),
      part({
        id: "c",
        key: "VF-4",
        title: "Write the page",
        depends_on: ["a", "b"],
        assignee: "checker",
      }),
    ],
    ...overrides,
  };
}

async function show(item: WorkItemDetail) {
  api.fetchWorkItem.mockResolvedValue(item);
  renderCard();
  await screen.findByTestId("work-item-actions");
}

const doHere = rs.fn();

function renderCard(superseded = false) {
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <I18nProvider initialLocale="en-US">
        <WorkProposalCard
          proposal={proposal}
          superseded={superseded}
          onDoHere={doHere}
        />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

const button = (name: string) => screen.queryByRole("button", { name });
const cardState = () =>
  screen.getByTestId("work-proposal-card").getAttribute("data-state");

beforeEach(() => {
  board.enabled = true;
  projects.list = undefined;
  projects.environments = [{ name: "Python", description: "" }];
  doHere.mockReset();
  projects.create.mockReset();
  for (const mock of Object.values(api)) {
    if ("mockReset" in mock) mock.mockReset();
  }
});
afterEach(() => {
  cleanup();
  setLocaleInCookie("en-US");
});

describe("WorkProposalCard", () => {
  it("lists the parts with agent, model, reviewer and order, and approves with one click", async () => {
    await show(detail());
    expect(cardState()).toBe("approval");
    const rows = within(screen.getByTestId("work-parts")).getAllByRole(
      "listitem",
    );
    expect(rows).toHaveLength(3);
    expect(rows[0]?.textContent).toContain(copy.defaultAgent);
    expect(rows[0]?.textContent).toContain(copy.parts.model("Small"));
    expect(rows[0]?.textContent).toContain(copy.parts.reviewer("Checker"));
    expect(rows[1]?.textContent).toContain(copy.dialog.reviewerNone);
    expect(rows[0]?.textContent).toContain(copy.parts.together("VF-3"));
    expect(rows[2]?.textContent).toContain("Checker");
    expect(rows[2]?.textContent).toContain(copy.history.after("VF-2, VF-3"));
    expectNoRawIdentifiers(document.body.textContent ?? "");

    api.startWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.approve)!);
    await waitFor(() =>
      expect(api.startWorkItem).toHaveBeenCalledWith("item", {}),
    );
    expect(button(copy.actions.edit)).toBeTruthy();
    expect(button(copy.actions.drop)).toBeTruthy();
    expect(button(copy.actions.accept)).toBeNull();
  });

  it("approves a proposal whose result comes in by itself", async () => {
    await show(detail());
    api.startWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.approveAndTake)!);
    await waitFor(() =>
      expect(api.startWorkItem).toHaveBeenCalledWith("item", {
        acceptance: false,
      }),
    );
    cleanup();
    // The user has already said so in the editor.
    await show(detail({ acceptance: false }));
    expect(button(copy.actions.approve)).toBeTruthy();
    expect(button(copy.actions.approveAndTake)).toBeNull();
  });

  it("waits for other work, runs now, or is told to wait", async () => {
    const base = { id: "b", key: "VF-9", title: "The shop" };
    const waits = detail({
      waiting_on: "items",
      waits_for: [
        { ...base, state: "open" },
        { ...base, id: "r", key: "VF-8", state: "ready" },
      ],
    });
    await show(waits);
    const card = screen.getByTestId("work-proposal-card").textContent ?? "";
    expect(card).toContain(copy.card.waitsFor("VF-9"));
    expect(card).toContain(copy.proposal.startsAfter("VF-9"));
    expect(card).toContain("The shop");
    expect(button(copy.actions.approve)).toBeNull();
    expect(button(copy.actions.drop)).toBeTruthy();
    api.startWorkItem.mockResolvedValue(waits);
    fireEvent.click(button(copy.actions.runNow)!);
    await waitFor(() =>
      expect(api.startWorkItem).toHaveBeenCalledWith("item", { after: ["r"] }),
    );
    cleanup();
    // The agent forgot to say so on its proposal.
    await show(detail({ could_wait_for: [base] }));
    fireEvent.click(button(copy.actions.waitFor("VF-9"))!);
    await waitFor(() =>
      expect(api.startWorkItem).toHaveBeenLastCalledWith("item", {
        after: ["b"],
      }),
    );
  });

  it("hands a proposal back to the chat only after it is dropped", async () => {
    await show(detail());
    api.declineWorkItem.mockRejectedValueOnce(new Error("offline"));
    fireEvent.click(button(copy.actions.doHere)!);
    await waitFor(() => expect(api.declineWorkItem).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect((button(copy.actions.doHere) as HTMLButtonElement).disabled).toBe(
        false,
      ),
    );
    expect(doHere).not.toHaveBeenCalled();
    api.declineWorkItem.mockResolvedValue(detail({ status: "cancelled" }));
    fireEvent.click(button(copy.actions.doHere)!);
    await waitFor(() => expect(doHere).toHaveBeenCalledWith("Weekly report"));
  });

  it("drops a proposal", async () => {
    await show(detail());
    api.declineWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.drop)!);
    await waitFor(() =>
      expect(api.declineWorkItem).toHaveBeenCalledWith("item"),
    );
  });

  it("saves only what the user changed, and retries only the rest", async () => {
    await show(detail());
    fireEvent.click(button(copy.actions.edit)!);
    const dialog = screen.getByRole("dialog");
    const titles = within(dialog).getAllByLabelText(copy.dialog.titleLabel);
    fireEvent.change(titles[0]!, { target: { value: "Short report" } });
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: copy.proposal.remove("VF-3"),
      }),
    );
    api.updateWorkItem
      .mockResolvedValueOnce(detail())
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValue(detail());
    const save = within(dialog).getByRole("button", {
      name: copy.proposal.save,
    });
    fireEvent.click(save);
    await waitFor(() => expect(api.updateWorkItem).toHaveBeenCalledTimes(2));
    await waitFor(() =>
      expect((save as HTMLButtonElement).disabled).toBe(false),
    );
    fireEvent.click(save);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(api.updateWorkItem.mock.calls).toEqual([
      ["item", { title: "Short report" }],
      ["b", { status: "cancelled" }],
      ["b", { status: "cancelled" }],
    ]);
  });

  it("says who divides the work of a team, and lets one agent have it instead", async () => {
    await show(
      detail({
        assignee_kind: "team",
        assignee: "t1",
        reviewer_agent: null,
        subtasks: [],
      }),
    );
    expect(
      await screen.findByText(
        copy.proposal.teamPlans("lead", "builder", "Checker"),
      ),
    ).toBeTruthy();
    fireEvent.click(button(copy.actions.edit)!);
    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog).getByLabelText(copy.dialog.assignee).textContent,
    ).toBe("Web team");
    expect(within(dialog).getByText(copy.proposal.teamHint)).toBeTruthy();
    // The team brings its own reviewer.
    expect(within(dialog).queryByLabelText(copy.dialog.reviewer)).toBeNull();
  });

  it("shows what the user added in the chat and whether it is in the plan", async () => {
    const history = [
      {
        at,
        kind: "feedback",
        live: true,
        notes: "In blue\n\n(x)",
        said: "In blue",
      },
      { at, kind: "replanned", heard: 1, by_owner: true },
      { at, kind: "feedback", live: true, notes: "With a footer" },
    ];
    await show(
      detail({
        status: "in_progress",
        waiting_on: null,
        running: true,
        history,
      }),
    );
    const [first, second] = screen
      .getByText(copy.proposal.youAdded)
      .parentElement!.querySelectorAll("li");
    expect(first!.textContent).toBe(`In blue${copy.proposal.takenIn}`);
    expect(second!.textContent).toBe(
      `With a footer${copy.proposal.waitsForStep}`,
    );
  });

  it("shows the running phase and stops", async () => {
    await show(
      detail({
        status: "in_progress",
        waiting_on: null,
        running: true,
        phase: "subtasks VF-2, VF-3",
      }),
    );
    expect(screen.getByRole("status").textContent).toBe(
      copy.phaseSubtasks("VF-2, VF-3"),
    );
    api.stopWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.sheet.stop)!);
    await waitFor(() => expect(api.stopWorkItem).toHaveBeenCalledWith("item"));
  });

  it("answers a question, never with an empty text", async () => {
    await show(
      detail({ waiting_on: "user", blocked_reason: "Which week is it?" }),
    );
    expect(screen.getByText("Which week is it?")).toBeTruthy();
    expect(button(copy.sheet.resume)).toBeTruthy();
    const send = button(copy.actions.sendAnswer) as HTMLButtonElement;
    const box = screen.getByLabelText(copy.actions.answerLabel);
    fireEvent.change(box, { target: { value: "   " } });
    expect(send.disabled).toBe(true);
    fireEvent.change(box, { target: { value: " Week 51 " } });
    // The chat list removes a card that scrolls away; the text survives it.
    cleanup();
    renderCard();
    await screen.findByTestId("work-item-actions");
    expect(
      screen.getByLabelText<HTMLTextAreaElement>(copy.actions.answerLabel)
        .value,
    ).toBe(" Week 51 ");
    api.redoWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.sendAnswer)!);
    await waitFor(() =>
      expect(api.redoWorkItem).toHaveBeenCalledWith("item", "Week 51"),
    );
  });

  const ready = detail({
    waiting_on: "acceptance",
    home_thread_id: "home",
    history: [
      {
        at,
        kind: "combined_review",
        agent: "checker",
        decision: "APPROVE",
        notes: "Numbers match.",
      },
      { at, kind: "ready", changed: ["outputs/report.md"] },
    ],
  });

  it("links the changed files and accepts the result", async () => {
    await show(ready);
    const file = screen.getByRole("link", { name: "outputs/report.md" });
    expect(file.getAttribute("href")).toContain("/threads/home/artifacts/");
    expect(screen.getByText(/Numbers match/)).toBeTruthy();
    api.acceptWorkItem.mockResolvedValue(detail({ status: "done" }));
    fireEvent.click(button(copy.actions.accept)!);
    await waitFor(() =>
      expect(api.acceptWorkItem).toHaveBeenCalledWith("item", {
        keepBoth: false,
      }),
    );
  });

  it("shows the report without files and why it was not delivered by itself", async () => {
    await show(
      detail({
        subtasks: [],
        waiting_on: "acceptance",
        blocked_reason: "The conversation is working on an answer",
        history: [
          { at, kind: "work", status: "success", reply: "Sales rose by 4%." },
          { at, kind: "ready", changed: [] },
        ],
      }),
    );
    expect(screen.getByTestId("work-reports").textContent).toContain(
      "Sales rose by 4%.",
    );
    expect(
      screen.getByText("The conversation is working on an answer"),
    ).toBeTruthy();
    expect(button(copy.actions.accept)).toBeTruthy();
  });

  it("offers to keep both versions when the chat changed the same files", async () => {
    await show(ready);
    api.acceptWorkItem
      .mockRejectedValueOnce(
        new api.WorkFilesChangedError("changed", ["outputs/report.md"]),
      )
      .mockResolvedValue(detail({ status: "done" }));
    fireEvent.click(button(copy.actions.accept)!);
    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("outputs/report.md");
    expect(dialog.textContent).toContain("outputs/VF-1/");
    fireEvent.click(
      within(dialog).getByRole("button", {
        name: copy.filesChanged.keepBoth,
      }),
    );
    await waitFor(() =>
      expect(api.acceptWorkItem).toHaveBeenLastCalledWith("item", {
        keepBoth: true,
      }),
    );
  });

  it("shows once what the reviewer still asks for and suggests to fix it", async () => {
    const objection = "The total is still wrong.";
    await show(
      detail({
        waiting_on: "acceptance",
        blocked_reason: objection,
        home_thread_id: "home",
        history: [
          {
            at,
            kind: "combined_review",
            agent: "checker",
            decision: "CHANGES",
            notes: objection,
          },
          { at, kind: "ready", changed: ["outputs/report.md"], objection },
        ],
      }),
    );
    expect(screen.getByText(copy.result.objection)).toBeTruthy();
    expect(screen.getAllByText(new RegExp(objection))).toHaveLength(1);
    expect(button(copy.actions.accept)).toBeTruthy();
    expect(button(copy.actions.drop)).toBeTruthy();

    fireEvent.click(button(copy.actions.redo)!);
    const box = screen.getByLabelText<HTMLTextAreaElement>(
      copy.actions.redoLabel,
    );
    expect(box.value).toBe(copy.actions.redoObjection);
    // What the user types goes after the sentence that is already there.
    box.blur();
    box.setSelectionRange(0, 0);
    box.focus();
    expect(box.selectionStart).toBe(box.value.length);
    fireEvent.change(box, { target: { value: "Only fix the total" } });
    api.redoWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.sendRedo)!);
    await waitFor(() =>
      expect(api.redoWorkItem).toHaveBeenCalledWith(
        "item",
        "Only fix the total",
      ),
    );
  });

  it("asks for notes before it sends a result back", async () => {
    await show(ready);
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(button(copy.actions.redo)!);
    const send = button(copy.actions.sendRedo) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    // Drop keeps its place, so a double click on Redo cannot hit it.
    fireEvent.click(button(copy.actions.redo)!);
    expect(screen.getByRole("textbox")).toBe(document.activeElement);
    fireEvent.change(screen.getByLabelText(copy.actions.redoLabel), {
      target: { value: "Shorter" },
    });
    api.redoWorkItem.mockResolvedValue(detail());
    fireEvent.click(send);
    await waitFor(() =>
      expect(api.redoWorkItem).toHaveBeenCalledWith("item", "Shorter"),
    );
  });

  const openPoint = {
    kind: "request",
    file: "web/picker.tsx",
    problem: "The picker shows ids.",
    proof: "Pick from a list, no pasting",
    fix: "",
  };

  it("says in the user's language why a part stopped, and only names it on the item", async () => {
    api.fetchWorkItem.mockResolvedValue(
      detail({
        waiting_on: "subtask",
        blocked_reason: "Subtask VF-2 is blocked: raw words",
        history: [
          { at, kind: "blocked", stop: { code: "subtasks", keys: ["VF-2"] } },
        ],
        subtasks: [
          part({
            status: "blocked",
            waiting_on: "user",
            blocked_reason: "raw words",
            history: [
              { at, kind: "continued", files: 9, before: ["VF-80"] },
              {
                at,
                kind: "blocked",
                reason: "raw words",
                stop: {
                  code: "rounds",
                  agent: "checker",
                  rounds: 6,
                  fixed: 9,
                  points: [openPoint],
                },
              },
            ],
          }),
          part({
            id: "b",
            key: "VF-3",
            status: "blocked",
            waiting_on: "user",
            blocked_reason: "Stored by an earlier version",
          }),
        ],
      }),
    );
    setLocaleInCookie("vi-VN");
    renderCard();
    await screen.findByText(viVN.workBoard.stops.subtasks("VF-2", 1));
    const [row, old] = within(screen.getByTestId("work-parts"))
      .getAllByText(/^VF-[23]$/)
      .map((key) => key.closest("li")!.textContent);
    expect(row).toContain(
      "Đã sửa xong 9 điểm. Còn 1 điểm chặn và đã hết số vòng.",
    );
    expect(row).toContain("Trái yêu cầu");
    expect(row).toContain("The picker shows ids.");
    expect(row).toContain("web/picker.tsx");
    expect(row).toContain("Theo yêu cầu của bạn: Pick from a list, no pasting");
    expect(row).toContain(
      "Trưởng nhóm sửa kế hoạch: thêm VF-80 làm trước, giữ nguyên 9 tệp của phần này",
    );
    expect(old).toContain("Stored by an earlier version");
    expect(document.body.textContent).not.toContain("raw words");
  });

  it("takes a blocked part as it is and reads the item again", async () => {
    const stuck = part({
      status: "blocked",
      waiting_on: "user",
      blocked_reason: "Failed",
      home_thread_id: "session",
      can_take: true,
      history: [{ at, kind: "work", changed: ["workspace/app.py"] }],
    });
    await show(
      detail({
        waiting_on: "subtask",
        subtasks: [stuck, part({ id: "b", key: "VF-3" })],
      }),
    );
    expect(screen.getAllByTestId("work-part-take")).toHaveLength(1);
    fireEvent.click(button(copy.actions.showFiles(1))!);
    expect(
      screen
        .getByRole("link", { name: "workspace/app.py" })
        .getAttribute("href"),
    ).toContain("/threads/session/artifacts/");
    expect(button(copy.actions.hideFiles)?.getAttribute("aria-expanded")).toBe(
      "true",
    );

    const take = () =>
      button(`${copy.actions.take} (VF-2)`) as HTMLButtonElement;
    api.takeWorkPart.mockRejectedValueOnce(new Error("Still running"));
    fireEvent.click(take());
    await waitFor(() => expect(api.takeWorkPart).toHaveBeenCalledWith("a"));
    await waitFor(() => expect(take().disabled).toBe(false));
    const reads = api.fetchWorkItem.mock.calls.length;
    api.takeWorkPart.mockResolvedValue(detail());
    fireEvent.click(take());
    await waitFor(() =>
      expect(api.fetchWorkItem.mock.calls.length).toBeGreaterThan(reads),
    );
  });

  const remarks = (readyAt: string) =>
    detail({
      waiting_on: "acceptance",
      home_thread_id: "home",
      history: [
        {
          at: readyAt,
          kind: "ready",
          changed: ["outputs/report.md"],
          not_run: true,
          points: [
            {
              kind: "note",
              key: "VF-3",
              file: "web/queue.tsx",
              problem: "The queue has no refresh button.",
              proof: "",
              fix: "Add one",
            },
            { ...openPoint, key: "VF-2" },
          ],
        },
      ],
    });

  it("sends the picked points back with what the user typed", async () => {
    await show(remarks("2026-12-24T10:00:00Z"));
    expect(screen.getByText(copy.result.notRun)).toBeTruthy();
    const group = screen.getByRole("group", { name: copy.result.points(2) });
    const [queue, picker] =
      within(group).getAllByRole<HTMLInputElement>("checkbox");
    expect([queue!.checked, picker!.checked]).toEqual([false, false]);
    expect(button(copy.actions.redo)).toBeTruthy();
    fireEvent.click(queue!);
    fireEvent.click(picker!);
    fireEvent.click(picker!);
    expect(button(copy.actions.redo)).toBeNull();
    expect(button(copy.actions.fixPicked(1))).toBeTruthy();

    // The choice survives a card that scrolls away.
    cleanup();
    renderCard();
    await screen.findByTestId("work-item-actions");
    expect(
      screen.getAllByRole<HTMLInputElement>("checkbox").map((b) => b.checked),
    ).toEqual([true, false]);

    fireEvent.click(button(copy.actions.addNote)!);
    // One button sends both, so there is no second one in the form.
    expect(button(copy.actions.sendRedo)).toBeNull();
    fireEvent.change(screen.getByLabelText(copy.actions.addNote), {
      target: { value: "Same style as the list" },
    });
    api.redoWorkItem.mockResolvedValue(detail());
    fireEvent.click(button(copy.actions.fixPicked(1))!);
    await waitFor(() =>
      expect(api.redoWorkItem).toHaveBeenCalledWith(
        "item",
        "- The queue has no refresh button.\n  File: web/queue.tsx\n  Fix: Add one\n\nSame style as the list",
      ),
    );
    await waitFor(() =>
      expect(
        screen.getAllByRole<HTMLInputElement>("checkbox").map((b) => b.checked),
      ).toEqual([false, false]),
    );
  });

  it("does not send words from a closed box, nor more than the server takes", async () => {
    await show(remarks("2026-12-24T11:00:00Z"));
    fireEvent.click(button(copy.actions.redo)!);
    fireEvent.change(screen.getByLabelText(copy.actions.redoLabel), {
      target: { value: "x".repeat(8000) },
    });
    fireEvent.click(screen.getAllByRole("checkbox")[1]!);
    const send = () => button(copy.actions.fixPicked(1)) as HTMLButtonElement;
    expect(send().disabled).toBe(true);
    expect(screen.getByRole("alert").textContent).toBe(
      copy.actions.notesTooLong,
    );
    fireEvent.click(button(enUS.common.cancel)!);
    expect(send().disabled).toBe(false);
    api.redoWorkItem.mockResolvedValue(detail());
    fireEvent.click(send());
    await waitFor(() =>
      expect(api.redoWorkItem).toHaveBeenCalledWith(
        "item",
        "- The picker shows ids.\n  File: web/picker.tsx",
      ),
    );
  });

  const queue = {
    id: "p1",
    key: "VF-3",
    kind: "note",
    file: "web/queue.tsx",
    problem: "The queue has no refresh button.",
    proof: "",
    fix: "Add one",
    given_to: null,
  };
  const finished = (overrides: Partial<WorkItemDetail> = {}) =>
    detail({
      status: "done",
      waiting_on: null,
      history: [
        { at, kind: "accepted", delivered: true, files: ["outputs/report.md"] },
      ],
      left: [queue],
      follows: null,
      followed_by: [],
      files_in_chat: true,
      ...overrides,
    });
  const form = () => screen.findByTestId("work-follow-form");
  /** The button waits for the lists of agents and teams. */
  const openForm = async () => {
    const open = () => button(f.startPicked(1)) as HTMLButtonElement | null;
    await waitFor(() => expect(open()?.disabled).toBe(false));
    fireEvent.click(open()!);
  };
  const f = copy.follow;

  it("accepts a result and gives the picked points to a new item", async () => {
    await show({ ...remarks("2026-12-24T12:00:00Z"), left: [] });
    expect(button(copy.actions.accept)).toBeTruthy();
    fireEvent.click(screen.getAllByRole("checkbox")[0]!);
    api.fetchWorkItems.mockResolvedValue({
      agents_working: 1,
      items: [
        part({
          id: "other",
          key: "VF-8",
          parent_id: null,
          status: "in_progress",
          source_thread_id: "chat",
        }),
      ],
    });
    const accepted = finished();
    api.acceptWorkItem.mockResolvedValue(accepted);
    api.fetchWorkItem.mockResolvedValue(accepted);
    fireEvent.click(button(f.acceptLater)!);

    const fields = within(await form());
    expect(
      fields.getByLabelText<HTMLInputElement>(copy.dialog.titleLabel).value,
    ).toBe(queue.problem);
    const description = fields.getByLabelText<HTMLTextAreaElement>(
      copy.dialog.descriptionLabel,
    );
    expect(description.value).toBe(
      "- The queue has no refresh button.\n  File: web/queue.tsx\n  Fix: Add one",
    );
    expect(await fields.findByText(f.others("VF-8"))).toBeTruthy();
    fireEvent.change(description, { target: { value: "Add the button" } });

    const next = part({ id: "next", key: "VF-9", parent_id: null });
    api.createWorkItem.mockResolvedValue(next);
    api.startWorkItem.mockResolvedValue(next);
    fireEvent.click(fields.getByRole("button", { name: copy.quick.assign }));
    await waitFor(() => expect(api.startWorkItem).toHaveBeenCalledWith("next"));
    expect(api.createWorkItem).toHaveBeenCalledTimes(1);
    expect(api.createWorkItem.mock.calls[0]![0]).toMatchObject({
      title: queue.problem,
      description: "Add the button",
      status: "todo",
      acceptance: true,
      follows: { item_id: "item", points: ["p1"] },
    });
    expect(api.createWorkItem.mock.calls[0]![0]).not.toHaveProperty(
      "source_thread_id",
    );
    await waitFor(() =>
      expect(screen.queryByTestId("work-follow-form")).toBeNull(),
    );
  });

  it("keeps the picked points when the form is closed, and can leave the item in To do", async () => {
    await show(
      finished({
        left: [{ ...queue, id: "p2" }],
        history: [
          {
            at,
            kind: "accepted",
            delivered: true,
            files: [],
            aside: ["outputs/VF-1/notes.md"],
          },
        ],
      }),
    );
    // A new request can start from the result without any point.
    expect(button(f.start)).toBeTruthy();
    const box = () => screen.getByRole<HTMLInputElement>("checkbox");
    fireEvent.click(box());
    await openForm();
    const fields = within(await form());
    expect(fields.getByText(f.aside("outputs/VF-1/"))).toBeTruthy();
    fireEvent.click(fields.getByRole("button", { name: enUS.common.cancel }));
    await waitFor(() =>
      expect(screen.queryByTestId("work-follow-form")).toBeNull(),
    );
    expect(box().checked).toBe(true);

    await openForm();
    api.createWorkItem.mockResolvedValue(part({ id: "next", key: "VF-9" }));
    fireEvent.click(within(await form()).getByRole("button", { name: f.keep }));
    await waitFor(() => expect(box().checked).toBe(false));
    expect(api.createWorkItem).toHaveBeenCalledTimes(1);
    expect(api.startWorkItem).not.toHaveBeenCalled();
  });

  it("closes the form when the item was made but could not start", async () => {
    await show(finished({ left: [{ ...queue, id: "p3" }] }));
    fireEvent.click(screen.getByRole("checkbox"));
    await openForm();
    api.createWorkItem.mockRejectedValueOnce(new Error("down"));
    const send = async () =>
      within(await form()).getByRole("button", { name: copy.quick.assign });
    fireEvent.click(await send());
    await waitFor(() => expect(api.createWorkItem).toHaveBeenCalledTimes(1));
    // Nothing was made, so the form stays for another try.
    await waitFor(async () =>
      expect(((await send()) as HTMLButtonElement).disabled).toBe(false),
    );
    api.createWorkItem.mockResolvedValue(part({ id: "next", key: "VF-9" }));
    api.startWorkItem.mockRejectedValue(new Error("busy"));
    fireEvent.click(await send());
    await waitFor(() =>
      expect(screen.queryByTestId("work-follow-form")).toBeNull(),
    );
    expect(api.createWorkItem).toHaveBeenCalledTimes(2);
  });

  it("says who has a point that was given away", async () => {
    await show(
      finished({
        left: [
          { ...queue, kind: "broken", id: "p4", given_to: "next" },
          { ...queue, kind: "before", id: "p5", problem: "tests/a.py::old" },
        ],
        followed_by: [
          { id: "next", key: "VF-9", title: "Refresh", status: "in_progress" },
        ],
      }),
    );
    const left = within(screen.getByTestId("work-item-left"));
    expect(left.getByRole("group", { name: f.open(1) })).toBeTruthy();
    expect(left.getByRole("group", { name: f.before(1) })).toBeTruthy();
    expect(left.getAllByRole("checkbox")).toHaveLength(1);
    expect(
      left
        .getByRole("link", { name: f.given("VF-9", copy.columns.in_progress) })
        .getAttribute("href"),
    ).toContain("next");
    // An older server knows nothing of this and gets no such request.
    cleanup();
    await show(finished({ left: undefined, followed_by: undefined }));
    expect(screen.queryByTestId("work-item-left")).toBeNull();
    expect(button(f.start)).toBeNull();
  });

  const checked = (checks: unknown, overrides: Partial<WorkItemDetail> = {}) =>
    detail({
      waiting_on: "acceptance",
      history: [
        { at, kind: "work", status: "success", verdict: "unverified" },
        { at, kind: "checks", decision: null, checks },
        { at, kind: "ready", changed: ["app.py"], not_run: true, checks },
      ],
      subtasks: [],
      ...overrides,
    });
  const notRun = (why: string, overrides?: Partial<WorkItemDetail>) =>
    checked({ tests: { state: "not_run", why } }, overrides);
  const c = copy.checks;
  const block = () => screen.getByTestId("work-checks");
  const runButton = () => button(c.run) as HTMLButtonElement | null;
  const alpha = (environment: string | null) => ({
    id: "p1",
    name: "Alpha",
    checks: { environment, entry: null },
  });

  it("shows what the server found when it ran the result", async () => {
    await show(
      checked({
        tests: {
          state: "failed",
          folder: "workspace/shop",
          failed: 2,
          passed: 20,
          old_failures: ["test_old"],
          removed: ["test_gone"],
          skipped: ["test_skipped"],
          failed_tests: ["test_total"],
          unstable: ["test_shaky"],
          missing: ["pandas"],
          offline: ["test_mail"],
        },
        pages: {
          state: "failed",
          opened: ["/"],
          problems: [{ page: "/", text: "load is not defined" }],
          unsure: [{ page: "/map", text: "tiles is undefined" }],
          old: [{ page: "/help", text: "menu is null" }],
        },
      }),
    );
    for (const text of [
      c.title,
      c.testsFailed(2, 20),
      "workspace/shop",
      c.oldFailures(1, "test_old"),
      c.removed(1, "test_gone"),
      c.skipped(1, "test_skipped"),
      c.failedTests(1, "test_total"),
      c.unstable(1, "test_shaky"),
      c.missing(1, "pandas"),
      c.offline(1, "test_mail"),
      c.pagesFailed,
      "load is not defined",
      c.pagesUnsure,
      "tiles is undefined",
      c.pagesOld,
      "menu is null",
    ]) {
      expect(block().textContent).toContain(text);
    }
    expect(runButton()).toBeNull();
    // Both would contradict the block.
    expect(document.body.textContent).not.toContain(copy.result.notRun);
    expect(document.body.textContent).not.toContain(copy.verdicts.unverified);
    cleanup();

    await show(
      checked({
        tests: { state: "passed", passed: 22 },
        pages: { state: "passed", opened: ["/", "/login"] },
      }),
    );
    expect(block().textContent).toContain(c.testsPassed(22));
    expect(block().textContent).toContain(c.pagesPassed(2));
  });

  it("says why no tests ran, and offers another run where it can help", async () => {
    const reasons = {
      no_tests: false,
      too_big: false,
      // The operator may have given the project a better environment since.
      missing_library: true,
      unavailable: true,
      timeout: true,
    } as const;
    for (const [why, retry] of Object.entries(reasons)) {
      await show(
        checked({ tests: { state: "not_run", why, detail: "numpy" } }),
      );
      expect(block().textContent).toContain(
        c.notRun[why as keyof typeof reasons]("numpy"),
      );
      expect(runButton() !== null).toBe(retry);
      expect(document.body.textContent).not.toContain(copy.result.notRun);
      cleanup();
    }
    // A reason of a newer Gateway falls back to the plain sentence.
    await show(notRun("moon_phase"));
    expect(block().textContent).toContain(copy.result.notRun);
    cleanup();

    await show(
      checked(
        {
          tests: { state: "passed", passed: 3 },
          pages: { state: "not_run", why: "no_entry" },
        },
        { project_id: "p1" },
      ),
    );
    expect(block().textContent).toContain(c.pagesNotRun.no_entry());
    expect(
      screen.getByRole("link", { name: c.openSettings }).getAttribute("href"),
    ).toBe("/workspace/projects/p1?tab=settings");
    expect(runButton()).toBeTruthy();
    cleanup();

    // The server's own words tell what to change.
    await show(
      checked({
        tests: { state: "passed", passed: 3 },
        pages: { state: "not_run", why: "no_start", detail: "KeyError: 'DB'" },
      }),
    );
    expect(block().textContent).toContain(
      c.pagesNotRun.no_start("KeyError: 'DB'"),
    );
    expect(runButton()).toBeTruthy();
    cleanup();

    await show(
      checked({
        tests: { state: "passed", passed: 3 },
        pages: { state: "not_run", why: "outside", opened: ["/"] },
      }),
    );
    expect(block().textContent).toContain(c.pagesNotRun.outside());
    expect(runButton()).toBeNull();
  });

  it("gives the item a project in place and then runs the result", async () => {
    projects.list = [alpha("Python"), { id: "p2", name: "Beta" }];
    await show(notRun("no_project"));
    expect(block().textContent).toContain(c.notRun.no_project(""));
    expect(runButton()).toBeNull();

    api.updateWorkItem.mockResolvedValue(detail());
    api.fetchWorkItem.mockResolvedValue(
      notRun("no_project", { project_id: "p1" }),
    );
    fireEvent.keyDown(screen.getByRole("combobox", { name: c.pickProject }), {
      key: "ArrowDown",
    });
    fireEvent.click(await screen.findByRole("option", { name: "Alpha" }));
    await waitFor(() =>
      expect(api.updateWorkItem).toHaveBeenCalledWith("item", {
        project_id: "p1",
      }),
    );
    // The changed project alone reads the item again.
    await screen.findByText(c.projectOn("Alpha"));
    expect(block().textContent).not.toContain(c.notRun.no_project(""));

    api.runWorkChecks.mockRejectedValueOnce(new Error("The item is running"));
    fireEvent.click(runButton()!);
    expect((await screen.findByRole("alert")).textContent).toBe(
      `${c.runFailed}: The item is running`,
    );

    let finish = (_: unknown) => undefined as void;
    api.runWorkChecks.mockReturnValueOnce(
      new Promise((resolve) => (finish = resolve)),
    );
    fireEvent.click(runButton()!);
    const running = await screen.findByRole<HTMLButtonElement>("button", {
      name: c.running,
    });
    expect(running.disabled).toBe(true);
    expect(screen.queryByRole("alert")).toBeNull();
    api.fetchWorkItem.mockResolvedValue(
      checked({ tests: { state: "passed", passed: 22 } }, { project_id: "p1" }),
    );
    finish(detail());
    await waitFor(() =>
      expect(block().textContent).toContain(c.testsPassed(22)),
    );
    expect(api.runWorkChecks.mock.calls).toEqual([["item"], ["item"]]);
  });

  it("creates the first project and puts the item into it", async () => {
    projects.list = [];
    await show(notRun("no_project"));
    fireEvent.click(button(enUS.projects.newProject)!);
    fireEvent.change(screen.getByLabelText(enUS.projects.namePlaceholder), {
      target: { value: " Shop " },
    });
    fireEvent.click(button(enUS.projects.create)!);
    expect(projects.create.mock.calls[0]?.[0]).toEqual({ name: "Shop" });
    act(() => {
      projects.create.mock.calls[0]?.[1].onSuccess({ id: "new" });
    });
    await waitFor(() =>
      expect(api.updateWorkItem).toHaveBeenCalledWith("item", {
        project_id: "new",
      }),
    );
  });

  it("leads to the settings of a project that is switched off", async () => {
    projects.list = [alpha(null)];
    await show(notRun("off", { project_id: "p1" }));
    const settings = () => screen.queryByRole("link", { name: c.openSettings });
    expect(block().textContent).toContain(c.notRun.off(""));
    expect(settings()?.getAttribute("href")).toBe(
      "/workspace/projects/p1?tab=settings",
    );
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(runButton()).toBeTruthy();
    cleanup();

    // Its environment is gone, which is the same as off.
    projects.list = [alpha("Old")];
    await show(notRun("off", { project_id: "p1" }));
    expect(settings()).toBeTruthy();
    cleanup();

    // Switched on since that run.
    projects.list = [alpha("Python")];
    await show(notRun("off", { project_id: "p1" }));
    expect(settings()).toBeNull();
    expect(block().textContent).toContain(c.projectOn("Alpha"));
    cleanup();

    // The settings show no switch on such a server.
    projects.environments = [];
    projects.list = [alpha(null)];
    await show(notRun("off", { project_id: "p1" }));
    expect(settings()).toBeNull();
    expect(block().textContent).toContain(c.noEnvironment);
  });

  it("does not call the open parts of a dropped item still to do", async () => {
    await show(
      detail({
        status: "cancelled",
        waiting_on: null,
        subtasks: [
          part({ status: "done" }),
          part({ id: "b", key: "VF-3", title: "Draw the chart" }),
        ],
      }),
    );
    const [done, open] = within(screen.getByTestId("work-parts"))
      .getAllByRole("listitem")
      .map((row) => row.textContent);
    expect(done).toContain(copy.columns.done);
    expect(open).not.toContain(copy.columns.todo);
    expect(button(copy.actions.approve)).toBeNull();
  });

  it("links delivered files into the chat the work came from", async () => {
    await show(
      detail({
        status: "done",
        waiting_on: null,
        home_thread_id: "home",
        history: [
          {
            at,
            kind: "accepted",
            delivered: true,
            files: ["outputs/report.md"],
            aside: ["outputs/VF-1/notes.md"],
          },
        ],
      }),
    );
    for (const name of ["outputs/report.md", "outputs/VF-1/notes.md"]) {
      expect(screen.getByRole("link", { name }).getAttribute("href")).toContain(
        "/threads/chat/artifacts/",
      );
    }
    expect(button(copy.actions.accept)).toBeNull();
  });

  it("is one quiet line when the item is gone, shown below or unavailable", async () => {
    api.fetchWorkItem.mockRejectedValue(
      new GatewayApiError({
        message: "Work item not found",
        status: 404,
        code: null,
        params: {},
        rawMessage: "Work item not found",
      }),
    );
    renderCard();
    await screen.findByText(copy.proposal.deleted);
    expect(cardState()).toBe("deleted");
    cleanup();

    api.fetchWorkItem.mockClear();
    renderCard(true);
    expect(screen.getByText(copy.proposal.newerBelow)).toBeTruthy();
    cleanup();

    board.enabled = false;
    renderCard();
    expect(screen.getByText(copy.proposal.boardOff)).toBeTruthy();
    expect(api.fetchWorkItem).not.toHaveBeenCalled();
  });
});
