import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { useEffect } from "react";

import {
  ArtifactsProvider,
  useArtifacts,
} from "@/components/workspace/artifacts/context";
import {
  BrowserViewProvider,
  useBrowserView,
} from "@/components/workspace/browser-view/context";
import { WorkerPanelProvider } from "@/components/workspace/coordination/context";
import { MessageDetailsProvider } from "@/components/workspace/message-details/context";
import {
  useWorkbench,
  WorkbenchProvider,
} from "@/components/workspace/workbench/context";
import {
  WorkbenchStartPage,
  WorkbenchTabBar,
  WorkbenchTrigger,
} from "@/components/workspace/workbench/workbench-tab-bar";
import {
  ArtifactDraftsProvider,
  useArtifactDraftOwner,
} from "@/core/artifacts/draft-context";
import { I18nProvider } from "@/core/i18n/context";

rs.mock("next/navigation", () => ({ usePathname: () => "/workspace/chats/t" }));
rs.mock("@/components/ui/sidebar", () => ({
  useSidebar: () => ({ setOpen: () => undefined }),
}));
rs.mock("@/core/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1" } }),
}));
rs.mock("@/components/workspace/workbench/preview-api", () => ({
  stopPreview: () => Promise.resolve(),
}));

let surfaces: {
  artifacts: ReturnType<typeof useArtifacts>;
  browser: ReturnType<typeof useBrowserView>;
  workbench: ReturnType<typeof useWorkbench>;
};

function Probe() {
  useArtifactDraftOwner("u1");
  const artifacts = useArtifacts();
  const browser = useBrowserView();
  const workbench = useWorkbench();
  useEffect(() => {
    surfaces = { artifacts, browser, workbench };
  });
  return (
    <>
      <WorkbenchTrigger />
      {workbench.open && <WorkbenchTabBar canMaximize />}
      {workbench.open && !workbench.activeTab && <WorkbenchStartPage />}
    </>
  );
}

function show() {
  return render(
    <I18nProvider initialLocale="en-US">
      <ArtifactDraftsProvider>
        <ArtifactsProvider>
          <BrowserViewProvider>
            <MessageDetailsProvider>
              <WorkerPanelProvider tasks={[]} onOpen={() => undefined}>
                <WorkbenchProvider threadId="t" browserEnabled>
                  <Probe />
                </WorkbenchProvider>
              </WorkerPanelProvider>
            </MessageDetailsProvider>
          </BrowserViewProvider>
        </ArtifactsProvider>
      </ArtifactDraftsProvider>
    </I18nProvider>,
  );
}

const tabs = () =>
  screen
    .queryAllByRole("tab")
    .map((tab) =>
      tab.getAttribute("aria-selected") === "true"
        ? `[${tab.textContent}]`
        : tab.textContent,
    );

const agentWrites = (path: string) =>
  act(() => {
    surfaces.artifacts.select(path, true);
    surfaces.artifacts.setOpen(true);
  });

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});
afterEach(cleanup);

test("starts with choices, then keeps what was opened as tabs", () => {
  show();
  fireEvent.click(screen.getByTestId("workbench-trigger"));
  fireEvent.click(screen.getByRole("button", { name: /^Changes/ }));
  expect(tabs()).toEqual(["[Changes]"]);

  act(() => surfaces.workbench.showFile("/mnt/user-data/workspace/app.py"));
  expect(tabs()).toEqual(["Changes", "[app.py]"]);

  fireEvent.click(screen.getByRole("tab", { name: "Changes" }));
  expect(tabs()).toEqual(["[Changes]", "app.py"]);
  expect(surfaces.artifacts.open).toBe(false);

  fireEvent.click(screen.getByTestId("workbench-trigger"));
  expect(surfaces.workbench.open).toBe(false);
  fireEvent.click(screen.getByTestId("workbench-trigger"));
  expect(tabs()).toEqual(["[Changes]", "app.py"]);

  const row = screen.getByRole("tablist");
  fireEvent.click(within(row).getByRole("button", { name: "Close Changes" }));
  expect(tabs()).toEqual(["[app.py]"]);
  fireEvent.click(within(row).getByRole("button", { name: "Close app.py" }));
  expect(surfaces.workbench.open).toBe(false);
});

test("the agent's own files and pages do not take the panel from the user", () => {
  show();
  act(() => surfaces.workbench.show("log"));
  agentWrites("/mnt/user-data/workspace/a.py");
  act(() => surfaces.browser.pushFrame({ screenshot: "/one.jpg" }));
  expect(tabs()).toEqual(["[Activity]", "a.py", "Agent browser"]);

  act(() => surfaces.browser.openPanel());
  expect(tabs()).toEqual(["Activity", "a.py", "[Agent browser]"]);
});

test("one tab follows the files that the agent writes", () => {
  show();
  agentWrites("/mnt/user-data/workspace/a.py");
  agentWrites("/mnt/user-data/workspace/b.py");
  expect(tabs()).toEqual(["[b.py]"]);
});

test("closing a file with unsaved text asks and drops only that draft", () => {
  show();
  const draft = (path: string) => ({
    path,
    baselineContent: "a",
    baselineSha256: "x",
    draftContent: "b",
    conflict: false,
  });
  act(() => surfaces.workbench.showFile("/one.md"));
  act(() => surfaces.workbench.showFile("/two.md"));
  act(() =>
    surfaces.artifacts.setDrafts({
      "/one.md": draft("/one.md"),
      "/two.md": draft("/two.md"),
    } as never),
  );
  const confirm = rs.spyOn(window, "confirm").mockReturnValue(false);
  const close = () =>
    fireEvent.click(screen.getByRole("button", { name: "Close two.md" }));
  close();
  expect(tabs()).toEqual(["one.md", "[two.md]"]);
  confirm.mockReturnValue(true);
  close();
  expect(tabs()).toEqual(["[one.md]"]);
  expect(Object.keys(surfaces.artifacts.drafts)).toEqual(["/one.md"]);
  confirm.mockRestore();
});

test("a thread's tabs come back, and its last own tab opens again", () => {
  const first = show();
  act(() => surfaces.workbench.showFile("/one.md"));
  act(() => surfaces.workbench.show("changes", { runId: "run-1" }));
  first.unmount();
  show();
  expect(tabs()).toEqual(["one.md", "[Changes]"]);
  expect(surfaces.workbench.activeTab?.runId).toBe("run-1");
});
