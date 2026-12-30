import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";

const api = rs.hoisted(() => ({
  fetchWorkItems: rs.fn(),
  fetchWorkItem: rs.fn(),
  acceptWorkItem: rs.fn(),
}));
rs.mock("@/core/work-board/api", () => api);

import {
  WORK_BOARD_ACTIVE_POLL_MS,
  WORK_BOARD_IDLE_POLL_MS,
} from "@/core/work-board/board";
import {
  useAcceptWorkItem,
  useWorkItem,
  useWorkItems,
} from "@/core/work-board/hooks";
import { usePickedLeft } from "@/core/work-board/picked-points";

const client = new QueryClient();
const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
);
// The query library tells its observers in a timer of its own.
const pass = (ms: number) => act(() => rs.advanceTimersByTimeAsync(ms + 1));

beforeEach(() => {
  rs.useFakeTimers({
    toFake: [
      "setTimeout",
      "clearTimeout",
      "setInterval",
      "clearInterval",
      "Date",
    ],
  });
  for (const mock of Object.values(api)) mock.mockReset();
});
afterEach(() => {
  cleanup();
  rs.useRealTimers();
});

test("an idle board still notices work that a chat proposes, and then reads faster", async () => {
  api.fetchWorkItems
    .mockResolvedValueOnce({ items: [], agents_working: 0 })
    .mockResolvedValue({
      items: [{ running: true, phase: "working" }],
      agents_working: 1,
    });
  const { result } = renderHook(() => useWorkItems(null), { wrapper });
  await pass(0);
  expect(result.current.data?.items).toEqual([]);
  await pass(WORK_BOARD_IDLE_POLL_MS);
  expect(result.current.data?.items).toHaveLength(1);
  expect(api.fetchWorkItems).toHaveBeenCalledTimes(2);
  await pass(WORK_BOARD_ACTIVE_POLL_MS);
  expect(api.fetchWorkItems).toHaveBeenCalledTimes(3);
});

test("a finished card follows the item that goes on with it until that is done", async () => {
  const finished = (status: string) => ({
    id: "a",
    status: "done",
    subtasks: [],
    followed_by: [{ id: "b", key: "VF-2", title: "Next", status }],
  });
  api.fetchWorkItem
    .mockResolvedValueOnce(finished("in_progress"))
    .mockResolvedValue(finished("done"));
  const { result } = renderHook(() => useWorkItem("a"), { wrapper });
  await pass(0);
  expect(result.current.data?.followed_by?.[0]?.status).toBe("in_progress");
  await pass(WORK_BOARD_IDLE_POLL_MS);
  expect(result.current.data?.followed_by?.[0]?.status).toBe("done");
  await pass(WORK_BOARD_IDLE_POLL_MS * 2);
  expect(api.fetchWorkItem).toHaveBeenCalledTimes(2);
});

test("points to fix later stay picked when the card is gone before the server answers", async () => {
  const point = {
    kind: "note",
    file: "a.py",
    problem: "Plain",
    proof: "",
    fix: "",
  };
  const accepted = {
    id: "late",
    source_thread_id: null,
    left: [{ ...point, id: "p1", key: "VF-1", given_to: null }],
  };
  let answer = (_: unknown) => undefined as void;
  api.acceptWorkItem.mockReturnValue(
    new Promise((resolve) => (answer = resolve)),
  );
  const { result, unmount } = renderHook(() => useAcceptWorkItem(), {
    wrapper,
  });
  act(() => result.current.mutate({ itemId: "late", fixLater: [point] }));
  await pass(0);
  unmount();
  answer(accepted);
  await pass(0);
  const picks = renderHook(() => usePickedLeft(accepted), { wrapper });
  expect(picks.result.current.chosen.map(({ id }) => id)).toEqual(["p1"]);
});
