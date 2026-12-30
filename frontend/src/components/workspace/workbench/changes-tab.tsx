"use client";

import { useQueryClient } from "@tanstack/react-query";
import { FileDiffIcon, FilePenLineIcon, PlayIcon } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";

import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  type RunChanges,
  threadChangesQueryKey,
  useThreadChanges,
} from "@/core/workbench/api";
import { filesTouchedNow, groupByRequest } from "@/core/workbench/steps";
import { getChangedFileCount } from "@/core/workspace-changes/summary";

import { RunFiles } from "../changes/workspace-change-panel";
import { useThread } from "../messages/context";

import { useWorkbench } from "./context";

const NEWEST = "newest";
const ALL = "all";

export function ChangesTab() {
  const { t } = useI18n();
  const { threadId, tabs, show, showFile } = useWorkbench();
  const { thread } = useThread();
  const queryClient = useQueryClient();
  const running = thread.isLoading;
  const { data, isPending, isError, refetch } = useThreadChanges(
    threadId,
    true,
  );
  const wasRunning = useRef(running);
  useEffect(() => {
    if (wasRunning.current && !running) {
      void queryClient.invalidateQueries({
        queryKey: threadChangesQueryKey(threadId),
      });
    }
    wasRunning.current = running;
  }, [queryClient, running, threadId]);

  const messages = thread.messages;
  const touched = useMemo(
    () => (running ? filesTouchedNow(messages) : []),
    [messages, running],
  );
  const picked = tabs.find((tab) => tab.kind === "changes")?.runId ?? NEWEST;
  const requests = useMemo(
    () => groupByRequest(data?.runs ?? [], messages),
    [data, messages],
  );
  const chosen =
    picked === NEWEST
      ? requests[0]
      : requests.find((runs) => runs.some((run) => run.run_id === picked));
  // The card in the chat can name a run that is older than the list.
  const shown = chosen?.map((run) => run.run_id) ?? [picked];
  const value =
    picked === ALL
      ? ALL
      : picked === NEWEST || !chosen
        ? NEWEST
        : chosen[0]!.run_id;

  const labelOf = (runs: RunChanges[]) => {
    const total = (of: (summary: RunChanges["summary"]) => number) =>
      runs.reduce((sum, run) => sum + of(run.summary), 0);
    return `${formatTimeAgo(runs[0]!.created_at)} · ${t.workspaceChanges.badge(
      total(getChangedFileCount),
      total((summary) => summary.additions),
      total((summary) => summary.deletions),
    )}`;
  };
  // Within a request, what was done first stands first.
  const filesOf = (runIds: readonly string[]) => (
    <div className="flex flex-col gap-3">
      {[...runIds].reverse().map((runId) => (
        <RunFiles
          key={runId}
          threadId={threadId}
          runId={runId}
          onOpen={showFile}
          remarks
        />
      ))}
    </div>
  );

  return (
    <div className="flex size-full min-h-0 flex-col">
      <div className="flex shrink-0 items-center gap-2 border-b px-3 py-2">
        <Select
          value={value}
          onValueChange={(next) =>
            show("changes", { runId: next === NEWEST ? null : next })
          }
        >
          <SelectTrigger
            size="sm"
            className="min-w-0 flex-1"
            aria-label={t.workbench.changes.scope}
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NEWEST}>{t.workbench.changes.newest}</SelectItem>
            <SelectItem value={ALL}>{t.workbench.changes.all}</SelectItem>
            {requests.map((runs) => (
              <SelectItem key={runs[0]!.run_id} value={runs[0]!.run_id}>
                {labelOf(runs)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button size="sm" variant="outline" onClick={() => show("run")}>
          <PlayIcon />
          {t.workbench.tabs.run}
        </Button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {touched.length > 0 && (
          <section className="mb-3 rounded-lg border p-3" aria-live="polite">
            <h3 className="text-sm font-medium">
              {t.workbench.changes.working(touched.length)}
            </h3>
            <p className="text-muted-foreground mt-0.5 text-xs">
              {t.workbench.changes.workingHint}
            </p>
            <ul className="mt-2 flex flex-col">
              {touched.map((path) => (
                <li key={path}>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="max-w-full justify-start font-mono text-xs"
                    onClick={() => showFile(path)}
                  >
                    <FilePenLineIcon className="text-muted-foreground" />
                    <span className="truncate">
                      {path.replace("/mnt/user-data/", "")}
                    </span>
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        )}
        {isPending ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-10" />
            <Skeleton className="h-40" />
          </div>
        ) : isError ? (
          <div className="flex items-center gap-2 text-sm">
            <p className="text-muted-foreground">
              {t.workbench.changes.loadFailed}
            </p>
            <Button size="sm" variant="outline" onClick={() => void refetch()}>
              {t.workbench.changes.retry}
            </Button>
          </div>
        ) : picked === ALL && requests.length > 0 ? (
          <div className="flex flex-col gap-4">
            {requests.map((runs, index) => (
              <Collapsible key={runs[0]!.run_id} defaultOpen={index === 0}>
                <CollapsibleTrigger className="text-muted-foreground hover:text-foreground mb-2 text-left text-xs font-medium">
                  {labelOf(runs)}
                </CollapsibleTrigger>
                <CollapsibleContent>
                  {filesOf(runs.map((run) => run.run_id))}
                </CollapsibleContent>
              </Collapsible>
            ))}
            {data.has_more && (
              <p className="text-muted-foreground text-xs">
                {t.workbench.changes.olderLeftOut}
              </p>
            )}
          </div>
        ) : shown[0] !== NEWEST && shown[0] !== ALL ? (
          filesOf(shown)
        ) : (
          touched.length === 0 && (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <FileDiffIcon />
                </EmptyMedia>
                <EmptyTitle>{t.workbench.changes.emptyTitle}</EmptyTitle>
                <EmptyDescription>
                  {t.workbench.changes.emptyDescription}
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          )
        )}
      </div>
    </div>
  );
}
