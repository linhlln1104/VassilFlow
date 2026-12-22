import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, render, screen } from "@testing-library/react";

import { WorkspaceHeader } from "@/components/workspace/workspace-container";
import { enUS } from "@/core/i18n/locales/en-US";
import { viVN } from "@/core/i18n/locales/vi-VN";

let pathname = "/workspace";
let t = viVN;

rs.mock("next/navigation", () => ({ usePathname: () => pathname }));
rs.mock("@/core/i18n/hooks", () => ({ useI18n: () => ({ t }) }));
rs.mock("@/components/workspace/workspace-sidebar-trigger", () => ({
  WorkspaceSidebarTrigger: () => null,
}));
rs.mock("@/components/workspace/tooltip", () => ({
  Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

afterEach(cleanup);

test.each([
  ["/workspace/projects/p1", viVN, "Dự án"],
  ["/workspace/trash", viVN, "Thùng rác"],
  ["/workspace/work", viVN, viVN.sidebar.work],
  ["/workspace/improve/hx_1", viVN, viVN.improve.name],
  ["/workspace/projects/p1", enUS, "Projects"],
  ["/workspace/trash", enUS, enUS.trash.title],
])(
  "names the section of %s in the interface language",
  (path, locale, name) => {
    pathname = path;
    t = locale;
    render(<WorkspaceHeader />);
    expect(screen.getByRole("navigation").textContent).toContain(name);
  },
);
