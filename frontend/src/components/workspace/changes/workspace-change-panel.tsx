"use client";

import {
  ExternalLinkIcon,
  FileDiffIcon,
  FileMinusIcon,
  FilePenLineIcon,
  FilePlusIcon,
  MessageSquarePlusIcon,
} from "lucide-react";
import { useMemo, useState } from "react";

import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { resolveArtifactURL } from "@/core/artifacts/utils";
import { useI18n } from "@/core/i18n/hooks";
import { numberDiffLines } from "@/core/workbench/diff";
import { useWorkspaceChanges } from "@/core/workspace-changes/hooks";
import {
  getWorkspaceChangeLineClass,
  type MergedChanges,
  sortWorkspaceChanges,
} from "@/core/workspace-changes/summary";
import type {
  DiffUnavailableReason,
  WorkspaceChangeStatus,
  WorkspaceFileChange,
} from "@/core/workspace-changes/types";
import { cn } from "@/lib/utils";

import { RemarkBox } from "../workbench/remark-box";

export function WorkspaceChangePanel({
  threadId,
  changes,
}: {
  threadId: string;
  changes: MergedChanges;
}) {
  const { t } = useI18n();
  return (
    <SheetContent className="w-[min(92vw,900px)] gap-0 p-0 sm:max-w-[900px]">
      <SheetHeader className="border-border border-b px-5 py-4">
        <SheetTitle className="flex items-center gap-2 text-base">
          <FileDiffIcon className="text-muted-foreground size-4" />
          {t.workspaceChanges.title}
        </SheetTitle>
        <SheetDescription>
          {t.workspaceChanges.badge(
            changes.count,
            changes.additions,
            changes.deletions,
          )}
        </SheetDescription>
      </SheetHeader>
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-5 py-4">
        {changes.runIds.map((runId) => (
          <RunFiles key={runId} threadId={threadId} runId={runId} />
        ))}
      </div>
    </SheetContent>
  );
}

/** The files that one run changed, with their lines. */
export function RunFiles({
  threadId,
  runId,
  onOpen,
  remarks,
}: {
  threadId: string;
  runId: string;
  onOpen?: (path: string) => void;
  remarks?: boolean;
}) {
  const { t } = useI18n();
  const { data, isPending, isError } = useWorkspaceChanges({ threadId, runId });
  if (isPending) return <Skeleton className="h-40 shrink-0" />;
  if (isError) {
    return (
      <p className="text-muted-foreground text-sm">
        {t.workbench.changes.loadFailed}
      </p>
    );
  }
  const files = sortWorkspaceChanges(data.files);
  if (files.length === 0) {
    return (
      <p className="text-muted-foreground text-sm">
        {t.workspaceChanges.noChanges}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      {data.summary.truncated && (
        <p className="text-muted-foreground text-xs">
          {t.workspaceChanges.truncatedSummary}
        </p>
      )}
      {files.map((file) => (
        <WorkspaceChangeFile
          key={`${file.status}:${file.path}`}
          file={file}
          threadId={threadId}
          onOpen={onOpen}
          remarks={remarks}
        />
      ))}
    </div>
  );
}

export function WorkspaceChangeFile({
  file,
  threadId,
  onOpen,
  remarks = false,
}: {
  file: WorkspaceFileChange;
  threadId: string;
  /** Opens the file beside the chat; without it the file opens in a window. */
  onOpen?: (path: string) => void;
  /** Lets the user pick a line and put a remark on it into the chat box. */
  remarks?: boolean;
}) {
  const { t } = useI18n();
  const hasDiff = file.diff.length > 0;
  const openUrl = resolveArtifactURL(file.path, threadId);
  const canOpenFile = file.status !== "deleted" && !file.sensitive;

  return (
    <Collapsible defaultOpen={hasDiff}>
      <div className="border-border/70 bg-background rounded-lg border">
        <CollapsibleTrigger className="flex w-full items-start justify-between gap-3 px-3 py-2 text-left">
          <div className="flex min-w-0 items-start gap-2">
            <StatusIcon status={file.status} />
            <div className="min-w-0">
              <div className="text-foreground truncate font-mono text-xs">
                {file.path}
              </div>
              <div className="text-muted-foreground mt-1 flex items-center gap-2 text-xs">
                <span>{statusLabel(file.status, t)}</span>
                {(file.additions > 0 || file.deletions > 0) && (
                  <span>
                    <span className="text-emerald-500">+{file.additions}</span>{" "}
                    <span className="text-red-500">-{file.deletions}</span>
                  </span>
                )}
              </div>
            </div>
          </div>
          {canOpenFile && (
            <a
              href={openUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="text-muted-foreground hover:text-foreground rounded-md p-1 transition-colors"
              title={t.workspaceChanges.openFile}
              onClick={(event) => {
                event.stopPropagation();
                if (!onOpen || event.ctrlKey || event.metaKey) return;
                event.preventDefault();
                onOpen(file.path);
              }}
            >
              <ExternalLinkIcon className="size-3.5" />
            </a>
          )}
        </CollapsibleTrigger>
        <CollapsibleContent>
          {hasDiff ? (
            <WorkspaceDiff
              diff={file.diff}
              remarksOn={remarks ? file.path : undefined}
            />
          ) : (
            <div className="border-border/70 text-muted-foreground border-t px-3 py-3 text-xs">
              {unavailableLabel(file.diff_unavailable_reason, t)}
            </div>
          )}
        </CollapsibleContent>
      </div>
    </Collapsible>
  );
}

export function WorkspaceDiff({
  diff,
  remarksOn,
}: {
  diff: string;
  /** Path of the file whose lines take remarks. */
  remarksOn?: string;
}) {
  if (remarksOn) return <DiffWithRemarks diff={diff} path={remarksOn} />;
  return (
    <pre className="border-border/70 bg-muted/30 max-h-[520px] overflow-auto border-t p-0 font-mono text-xs leading-5">
      {diff.split("\n").map((line, index) => (
        <div
          key={`${index}:${line}`}
          className={cn(
            "min-w-max px-3 whitespace-pre",
            diffLineClassName(line),
          )}
        >
          {line || " "}
        </div>
      ))}
    </pre>
  );
}

function DiffWithRemarks({ diff, path }: { diff: string; path: string }) {
  const { t } = useI18n();
  const rows = useMemo(() => numberDiffLines(diff), [diff]);
  const [picked, setPicked] = useState<number | null>(null);
  const name = path.replace("/mnt/user-data/", "");
  return (
    <div className="border-border/70 bg-muted/30 @container max-h-[70vh] overflow-auto border-t font-mono text-xs leading-5">
      <div className="min-w-max">
        {rows.map((row, index) => (
          <div key={index}>
            <div
              className={cn(
                "group/line flex whitespace-pre",
                diffLineClassName(row.text),
              )}
            >
              {row.line === null ? (
                <span className="w-16 shrink-0" />
              ) : (
                <button
                  type="button"
                  className="text-muted-foreground hover:text-foreground focus-visible:ring-ring flex w-16 shrink-0 items-center justify-end gap-1 pr-2 tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-inset"
                  aria-label={t.workbench.remark.onLine(row.line)}
                  aria-expanded={picked === index}
                  onClick={() => setPicked(picked === index ? null : index)}
                >
                  <MessageSquarePlusIcon className="size-3.5 opacity-0 group-focus-within/line:opacity-100 group-hover/line:opacity-100" />
                  {row.line}
                </button>
              )}
              <span className="pr-3">{row.text || " "}</span>
            </div>
            {picked === index && row.line !== null && (
              <div className="sticky left-0 w-[min(32rem,100cqw)] px-3">
                <RemarkBox
                  where={`${name}:L${row.line}`}
                  quote={rows
                    .slice(Math.max(0, index - 2), index + 3)
                    .map((near) => near.text)
                    .join("\n")}
                  onClose={() => setPicked(null)}
                />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function StatusIcon({ status }: { status: WorkspaceChangeStatus }) {
  const className = "mt-0.5 size-4 shrink-0";
  if (status === "created") {
    return <FilePlusIcon className={cn(className, "text-emerald-500")} />;
  }
  if (status === "deleted") {
    return <FileMinusIcon className={cn(className, "text-red-500")} />;
  }
  return <FilePenLineIcon className={cn(className, "text-sky-500")} />;
}

function statusLabel(
  status: WorkspaceChangeStatus,
  t: ReturnType<typeof useI18n>["t"],
) {
  if (status === "created") {
    return t.workspaceChanges.created;
  }
  if (status === "deleted") {
    return t.workspaceChanges.deleted;
  }
  return t.workspaceChanges.modified;
}

function unavailableLabel(
  reason: DiffUnavailableReason | null,
  t: ReturnType<typeof useI18n>["t"],
) {
  if (reason === "binary") {
    return t.workspaceChanges.binaryUnavailable;
  }
  if (reason === "large") {
    return t.workspaceChanges.largeUnavailable;
  }
  if (reason === "sensitive") {
    return t.workspaceChanges.sensitiveUnavailable;
  }
  if (reason === "truncated") {
    return t.workspaceChanges.truncatedUnavailable;
  }
  if (reason === "symlink") {
    return t.workspaceChanges.symlinkUnavailable;
  }
  return t.workspaceChanges.diffUnavailable;
}

function diffLineClassName(line: string) {
  const lineClass = getWorkspaceChangeLineClass(line);
  if (lineClass === "addition") {
    return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300";
  }
  if (lineClass === "deletion") {
    return "bg-red-500/10 text-red-700 dark:text-red-300";
  }
  if (lineClass === "hunk") {
    return "bg-sky-500/10 text-sky-700 dark:text-sky-300";
  }
  if (lineClass === "meta") {
    return "text-muted-foreground";
  }
  return "text-foreground";
}
