import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";

const api = rs.hoisted(() => ({ fetchWorkItems: rs.fn() }));
rs.mock("@/core/work-board/api", () => api);

import {
  WORK_BOARD_ACTIVE_POLL_MS,
  WORK_BOARD_IDLE_POLL_MS,
} from "@/core/work-board/board";
import { useWorkItems } from "@/core/work-board/hooks";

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
  api.fetchWorkItems.mockReset();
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
