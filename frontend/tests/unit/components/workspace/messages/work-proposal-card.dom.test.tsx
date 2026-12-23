import { afterEach, beforeEach, describe, expect, it, rs } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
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
  };
});
const board = rs.hoisted(() => ({ enabled: true, isLoading: false }));

rs.mock("@/core/work-board/api", () => ({
  ...api,
  createAgentTeam: rs.fn(),
  createWorkItem: rs.fn(),
  deleteAgentTeam: rs.fn(),
  deleteWorkItem: rs.fn(),
  fetchAgentRoster: async () => ({
    agents: [{ name: "checker", display_name: "Checker", model: null }],
  }),
  fetchAgentTeams: async () => [],
  fetchWorkInbox: rs.fn(),
  fetchWorkItems: rs.fn(),
  updateAgentTeam: rs.fn(),
}));
rs.mock("@/core/features/hooks", () => ({ useWorkBoardFeature: () => board }));
rs.mock("@/core/models/hooks", () => ({
  useModels: () => ({ models: [{ name: "small", display_name: "Small" }] }),
}));
rs.mock("@/core/projects/hooks", () => ({
  useProjects: () => ({ data: undefined }),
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
  doHere.mockReset();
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
    expect(row).toContain("Bạn đã viết: “Pick from a list, no pasting”");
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
