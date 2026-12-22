import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, render, screen } from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  enabled: true,
  useExperiments: rs.fn<() => unknown>(),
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

import { ImprovePage } from "@/components/workspace/harness-search/improve-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

afterEach(() => {
  cleanup();
  mocks.enabled = true;
  mocks.useExperiments.mockReset();
});

function show() {
  render(
    <I18nProvider initialLocale="en-US">
      <ImprovePage />
    </I18nProvider>,
  );
}

test("lists experiments with their state and a link to each", () => {
  mocks.useExperiments.mockReturnValue({
    data: [
      { experiment_id: "hx_2", task: "New", state: "running" },
      { experiment_id: "hx_1", task: "Old", state: "succeeded", chosen: "c1" },
    ],
  });
  show();
  const links = screen.getAllByRole("link");
  expect(links.map((link) => link.getAttribute("href"))).toEqual([
    "/workspace/improve/hx_2",
    "/workspace/improve/hx_1",
  ]);
  expect(links[0]!.textContent).toContain(enUS.improve.statuses.running);
  expect(links[1]!.textContent).toContain(enUS.improve.statuses.ready);
});

test("explains an empty list and a switched-off feature", () => {
  mocks.useExperiments.mockReturnValue({ data: [] });
  show();
  expect(screen.getByText(enUS.improve.emptyTitle)).toBeTruthy();
  cleanup();
  mocks.useExperiments.mockClear();
  mocks.enabled = false;
  show();
  expect(screen.getByTestId("improve-disabled")).toBeTruthy();
  expect(mocks.useExperiments).not.toHaveBeenCalled();
});
