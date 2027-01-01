import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import { FilesTab } from "@/components/workspace/workbench/files-tab";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

const state = { running: false };
const toast = { success: rs.fn(), error: rs.fn() };
const fetcher = rs.fn();

rs.mock("sonner", () => ({
  toast: {
    success: (text: string) => toast.success(text),
    error: (text: string) => toast.error(text),
  },
}));
rs.mock("@/core/api/fetcher", () => ({
  fetch: (...args: unknown[]) => fetcher(...args) as unknown,
}));
rs.mock("@/components/workspace/workbench/context", () => ({
  useWorkbench: () => ({ threadId: "t", showFile: () => undefined }),
}));
rs.mock("@/components/workspace/artifacts/context", () => ({
  useArtifacts: () => ({ artifacts: [] }),
}));
rs.mock("@/components/workspace/artifacts/artifact-file-list", () => ({
  ArtifactFileList: () => null,
}));
rs.mock("@/components/workspace/messages/context", () => ({
  useThread: () => ({ thread: { isLoading: state.running }, isMock: false }),
}));

const copy = enUS.workbench.files;
const gone = {
  id: "1700000000000-0123abcd",
  path: "/mnt/user-data/outputs/old.txt",
  size: 3,
  deleted_at: 1700000000,
};
let restore: Response;
let deleted: (typeof gone)[];

function show() {
  render(
    <I18nProvider initialLocale="en-US">
      <QueryClientProvider client={new QueryClient()}>
        <FilesTab />
      </QueryClientProvider>
    </I18nProvider>,
  );
}

beforeEach(() => {
  state.running = false;
  deleted = [gone];
  restore = Response.json({ path: gone.path });
  for (const mock of [toast.success, toast.error, fetcher]) mock.mockReset();
  fetcher.mockImplementation((url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      if (restore.ok) deleted = [];
      return Promise.resolve(restore);
    }
    return Promise.resolve(
      Response.json(
        url.endsWith("/deleted-files")
          ? { files: deleted }
          : { files: [], truncated: false },
      ),
    );
  });
});
afterEach(cleanup);

const button = () =>
  screen.getByRole<HTMLButtonElement>("button", { name: /old\.txt/ });

test("restores a deleted file and then shows no deleted ones", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: /^Deleted/ }));
  fireEvent.click(button());
  await waitFor(() => expect(toast.success).toHaveBeenCalledTimes(1));
  expect(fetcher).toHaveBeenCalledWith(
    expect.stringMatching(
      /\/api\/threads\/t\/deleted-files\/1700000000000-0123abcd\/restore$/,
    ),
    { method: "POST" },
  );
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: /^Deleted/ })).toBeNull(),
  );
});

test("says why a file stays deleted", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: /^Deleted/ }));
  for (const [code, text] of [
    ["name_taken", copy.restoreTaken],
    ["run_in_flight", copy.restoreBusy],
  ]) {
    restore = Response.json({ detail: { code } }, { status: 409 });
    await waitFor(() => expect(button().disabled).toBe(false));
    fireEvent.click(button());
    await waitFor(() => expect(toast.error).toHaveBeenLastCalledWith(text));
  }
  expect(toast.success).not.toHaveBeenCalled();
});

test("waits with a restore while the agent works", async () => {
  state.running = true;
  show();
  fireEvent.click(await screen.findByRole("button", { name: /^Deleted/ }));
  expect(button().disabled).toBe(true);
});
