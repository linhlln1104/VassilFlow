"use client";

import { SquareKanbanIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import {
  WorkspacePage,
  WorkspacePageHeading,
} from "@/components/workspace/workspace-page";
import { useWorkBoardFeature } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";
import { cn } from "@/lib/utils";

export function WorkBoardDisabled() {
  const { t } = useI18n();
  return (
    <div
      className="flex size-full flex-col items-center justify-center gap-3 p-6 text-center"
      data-testid="work-board-disabled"
    >
      <div className="bg-muted flex h-14 w-14 items-center justify-center rounded-full">
        <SquareKanbanIcon className="text-muted-foreground h-7 w-7" />
      </div>
      <div>
        <p className="font-medium">{t.workBoard.disabledTitle}</p>
        <p className="text-muted-foreground mt-1 max-w-md text-sm">
          {t.workBoard.disabledDescription}
        </p>
      </div>
    </div>
  );
}

const SECTIONS = [
  { key: "board", href: "/workspace/work" },
  { key: "agents", href: "/workspace/work/agents" },
  { key: "teams", href: "/workspace/work/teams" },
  { key: "inbox", href: "/workspace/work/inbox" },
] as const;

function WorkSectionNav() {
  const { t } = useI18n();
  const pathname = usePathname();
  return (
    <nav aria-label={t.workBoard.sections.label}>
      <ul className="bg-muted text-muted-foreground inline-flex h-9 items-center rounded-lg p-[3px]">
        {SECTIONS.map((section) => {
          const active = pathname === section.href;
          return (
            <li key={section.key}>
              <Link
                href={section.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "focus-visible:ring-ring/50 inline-flex h-[calc(100%-1px)] items-center rounded-md px-3 py-1 text-sm font-medium transition-colors focus-visible:ring-[3px] focus-visible:outline-none",
                  active
                    ? "bg-background text-foreground shadow-sm"
                    : "hover:text-foreground",
                )}
              >
                {t.workBoard.sections[section.key]}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/**
 * The shell of every work page: the workspace header, the feature gate, the
 * page heading and the section tabs. Children render only while the work
 * board is on, so no page calls `/api/work/*` against a server without it.
 */
export function WorkPageFrame({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  const feature = useWorkBoardFeature();

  useEffect(() => {
    document.title = `${title} - ${t.pages.appName}`;
  }, [t.pages.appName, title]);

  return (
    <WorkspaceContainer>
      <WorkspaceHeader />
      <WorkspaceBody>
        {feature.isLoading ? (
          <div className="flex w-full flex-col gap-3 px-4 py-5 sm:px-6">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-96 max-w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : !feature.enabled ? (
          <WorkBoardDisabled />
        ) : (
          <WorkspacePage className="min-h-0 flex-1">
            <WorkspacePageHeading
              title={title}
              description={description}
              actions={actions}
            />
            <WorkSectionNav />
            {children}
          </WorkspacePage>
        )}
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}
