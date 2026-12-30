"use client";

import { FileDiffIcon, PlayIcon } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { useI18n } from "@/core/i18n/hooks";
import { useRequestChanges } from "@/core/workspace-changes/hooks";
import type { WorkspaceFileChange } from "@/core/workspace-changes/types";
import { cn } from "@/lib/utils";

import { useMaybeWorkbench } from "../workbench/context";

import { WorkspaceChangePanel } from "./workspace-change-panel";

// What the run tab can start: a Python web program or a page.
const RUNNABLE = /\.(?:py|html?)$/i;

export function WorkspaceChangeBadge({
  threadId,
  runIds,
  disabled,
}: {
  threadId: string;
  /** The runs of the request that the message answers, oldest first. */
  runIds: readonly string[];
  disabled?: boolean;
}) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const anyWorkbench = useMaybeWorkbench();
  // A worker's messages show in the panel of the conversation that started it.
  const workbench = anyWorkbench?.threadId === threadId ? anyWorkbench : null;
  const changes = useRequestChanges(threadId, runIds, !disabled);
  if (!changes || changes.count === 0) {
    return null;
  }
  const { files } = changes;

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <div className="border-border/70 bg-muted/20 mt-3 overflow-hidden rounded-xl border">
        <div className="border-border/70 flex flex-wrap items-center justify-between gap-3 border-b p-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="bg-background/80 flex size-10 shrink-0 items-center justify-center rounded-lg">
              <FileDiffIcon className="text-muted-foreground size-4" />
            </div>
            <div className="min-w-0">
              <div className="text-foreground text-sm font-semibold">
                {t.workspaceChanges.editedTitle(changes.count)}
              </div>
              <SummaryDelta
                additions={changes.additions}
                deletions={changes.deletions}
                className="text-xs font-semibold"
              />
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
            {workbench &&
              files.some(
                (file) => file.status !== "deleted" && RUNNABLE.test(file.path),
              ) && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => workbench.show("run")}
                >
                  <PlayIcon />
                  {t.workbench.tabs.run}
                </Button>
              )}
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                workbench
                  ? workbench.show("changes", { runId: changes.runIds.at(-1) })
                  : setOpen(true)
              }
            >
              {t.workspaceChanges.viewChanges}
            </Button>
          </div>
        </div>

        <div className="py-1">
          {files.map((file) => (
            <WorkspaceChangeSummaryRow
              key={`${file.status}:${file.path}`}
              file={file}
            />
          ))}
        </div>
      </div>
      <WorkspaceChangePanel threadId={threadId} changes={changes} />
    </Sheet>
  );
}

function WorkspaceChangeSummaryRow({ file }: { file: WorkspaceFileChange }) {
  const pathParts = formatWorkspacePath(file.path);

  return (
    <div className="flex items-center justify-between gap-3 px-3 py-2.5">
      <div className="min-w-0 truncate text-sm" title={file.path}>
        {pathParts.dirname && (
          <span className="text-muted-foreground">{pathParts.dirname}/</span>
        )}
        <span className="text-foreground font-medium">
          {pathParts.basename}
        </span>
      </div>
      <SummaryDelta
        additions={file.additions}
        deletions={file.deletions}
        className="text-sm font-semibold"
      />
    </div>
  );
}

function SummaryDelta({
  additions,
  deletions,
  className,
}: {
  additions: number;
  deletions: number;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 tabular-nums",
        className,
      )}
    >
      <span className="text-emerald-500">+{additions}</span>
      <span className="text-red-500">-{deletions}</span>
    </span>
  );
}

function formatWorkspacePath(path: string) {
  const compact = path
    .replace(/^\/mnt\/user-data\/workspace\//, "")
    .replace(/^\/mnt\/user-data\/outputs\//, "outputs/");
  const lastSlash = compact.lastIndexOf("/");
  if (lastSlash < 0) {
    return { dirname: "", basename: compact };
  }
  return {
    dirname: compact.slice(0, lastSlash),
    basename: compact.slice(lastSlash + 1),
  };
}
