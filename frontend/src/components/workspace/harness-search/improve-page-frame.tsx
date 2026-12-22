"use client";

import { FlaskConicalIcon } from "lucide-react";
import { useEffect } from "react";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import { useHarnessSearchFeature } from "@/core/features/hooks";
import type { ExperimentStatus } from "@/core/harness-search/experiment";
import { useI18n } from "@/core/i18n/hooks";
import { isStaticWebsiteOnly } from "@/core/static-mode";

export function errorDescription(error: unknown): string | undefined {
  return error instanceof Error ? error.message : undefined;
}

const STATUS_VARIANTS: Partial<
  Record<ExperimentStatus, React.ComponentProps<typeof Badge>["variant"]>
> = {
  ready: "default",
  base_failed: "destructive",
  failed: "destructive",
};

export function StatusBadge({ status }: { status: ExperimentStatus }) {
  const { t } = useI18n();
  return (
    <Badge variant={STATUS_VARIANTS[status] ?? "secondary"}>
      {t.improve.statuses[status]}
    </Badge>
  );
}

function ImproveDisabled() {
  const { t } = useI18n();
  return (
    <div
      className="flex size-full flex-col items-center justify-center gap-3 p-6 text-center"
      data-testid="improve-disabled"
    >
      <div className="bg-muted flex h-14 w-14 items-center justify-center rounded-full">
        <FlaskConicalIcon
          aria-hidden
          className="text-muted-foreground h-7 w-7"
        />
      </div>
      <div>
        <p className="font-medium">{t.improve.disabledTitle}</p>
        <p className="text-muted-foreground mt-1 max-w-md text-sm">
          {t.improve.disabledDescription}
        </p>
      </div>
    </div>
  );
}

/**
 * The shell of both pages: the workspace header and the feature gate. Children
 * render only while harness search is on, so no page calls
 * `/api/harness-search/*` against a server without it.
 */
export function ImprovePageFrame({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const feature = useHarnessSearchFeature();

  useEffect(() => {
    document.title = `${t.improve.name} - ${t.pages.appName}`;
  }, [t.improve.name, t.pages.appName]);

  return (
    <WorkspaceContainer>
      <WorkspaceHeader />
      <WorkspaceBody className="overflow-y-auto">
        {feature.isLoading ? (
          <div className="flex w-full max-w-6xl flex-col gap-3 px-4 py-5 sm:px-6">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-96 max-w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : !feature.enabled || isStaticWebsiteOnly() ? (
          <ImproveDisabled />
        ) : (
          <div className="mx-auto flex w-full max-w-6xl min-w-0 flex-col gap-5 px-4 py-5 sm:px-6">
            {children}
          </div>
        )}
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}
