"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronRightIcon,
  FilesIcon,
  FolderIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
  Undo2Icon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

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
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  deletedFilesQueryKey,
  threadFilesQueryKey,
  useDeletedFiles,
  useRestoreFile,
  useThreadFiles,
} from "@/core/workbench/api";
import {
  buildFileTree,
  type FileNode,
  filterFiles,
} from "@/core/workbench/files";
import { env } from "@/env";
import { cn } from "@/lib/utils";

import { ArtifactFileList } from "../artifacts/artifact-file-list";
import { formatArtifactBytes } from "../artifacts/artifact-file-preview";
import { useArtifacts } from "../artifacts/context";
import { FileTypeIcon } from "../file-type-icon";
import { useThread } from "../messages/context";

import { useWorkbench } from "./context";

const isStaticSite = env.NEXT_PUBLIC_STATIC_WEBSITE_ONLY === "true";

export function FilesTab() {
  const { t } = useI18n();
  const { threadId } = useWorkbench();
  const { artifacts } = useArtifacts();
  const { thread, isMock } = useThread();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const live = !isStaticSite && !isMock;
  const { data, isPending, isError, isFetching, refetch } = useThreadFiles(
    threadId,
    live,
  );
  const running = thread.isLoading;
  const wasRunning = useRef(running);
  useEffect(() => {
    if (wasRunning.current && !running) {
      void queryClient.invalidateQueries({
        queryKey: threadFilesQueryKey(threadId),
      });
      void queryClient.invalidateQueries({
        queryKey: deletedFilesQueryKey(threadId),
      });
    }
    wasRunning.current = running;
  }, [queryClient, running, threadId]);

  const files = data?.files;
  const tree = useMemo(
    () => buildFileTree(filterFiles(files ?? [], query)),
    [files, query],
  );

  return (
    <div className="flex size-full min-h-0 flex-col overflow-y-auto p-3">
      {artifacts.length > 0 && (
        <section className="mb-5">
          <h3 className="text-muted-foreground mb-2 text-xs font-medium">
            {t.common.artifacts}
          </h3>
          <ArtifactFileList files={artifacts} threadId={threadId} />
        </section>
      )}
      {live && (
        <section>
          <div className="mb-2 flex items-center gap-2">
            <InputGroup className="h-8 flex-1">
              <InputGroupAddon>
                <SearchIcon />
              </InputGroupAddon>
              <InputGroupInput
                value={query}
                aria-label={t.workbench.files.search}
                placeholder={t.workbench.files.search}
                onChange={(event) => setQuery(event.target.value)}
              />
            </InputGroup>
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label={t.workbench.files.refresh}
              title={t.workbench.files.refresh}
              disabled={isFetching}
              onClick={() => void refetch()}
            >
              <RefreshCwIcon className={cn(isFetching && "animate-spin")} />
            </Button>
          </div>
          {isPending ? (
            <div className="flex flex-col gap-2">
              <Skeleton className="h-7" />
              <Skeleton className="h-7" />
              <Skeleton className="h-7" />
            </div>
          ) : isError ? (
            <p className="text-muted-foreground text-sm">
              {t.workbench.files.loadFailed}
            </p>
          ) : data.files.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <FilesIcon />
                </EmptyMedia>
                <EmptyTitle>{t.workbench.files.emptyTitle}</EmptyTitle>
                <EmptyDescription>
                  {t.workbench.files.emptyDescription}
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : tree.length === 0 ? (
            <p className="text-muted-foreground text-sm">
              {t.workbench.files.noMatch}
            </p>
          ) : (
            // A new search opens the folders again.
            <ul key={query} className="flex flex-col">
              {tree.map((node) => (
                <TreeNode
                  key={node.path}
                  node={node}
                  depth={0}
                  expanded={query !== ""}
                />
              ))}
            </ul>
          )}
          {data?.truncated && (
            <p className="text-muted-foreground mt-2 text-xs">
              {t.workbench.files.truncated(data.files.length)}
            </p>
          )}
          <DeletedFiles threadId={threadId} running={running} />
        </section>
      )}
    </div>
  );
}

/** What an agent deleted. It stays until the conversation is deleted. */
function DeletedFiles({
  threadId,
  running,
}: {
  threadId: string;
  running: boolean;
}) {
  const { t, locale } = useI18n();
  const copy = t.workbench.files;
  const { data, isError } = useDeletedFiles(threadId, true);
  const restore = useRestoreFile(threadId);
  if (isError) {
    return (
      <p className="text-muted-foreground mt-4 text-xs">
        {copy.deletedLoadFailed}
      </p>
    );
  }
  if (!data?.files.length) return null;
  return (
    <Collapsible className="mt-4">
      <CollapsibleTrigger className="group text-muted-foreground hover:bg-muted/60 focus-visible:ring-ring flex h-8 w-full items-center gap-1.5 rounded-md px-2 text-left text-xs font-medium outline-none focus-visible:ring-2">
        <ChevronRightIcon className="size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
        <Trash2Icon className="size-4 shrink-0" />
        {copy.deleted}
        <span className="tabular-nums">{data.files.length}</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="flex flex-col">
          {data.files.map((file) => {
            const path = file.path.replace("/mnt/user-data/", "");
            return (
              <li
                key={file.id}
                className="flex min-h-10 items-center gap-2 py-1 pr-1 pl-8 text-sm"
              >
                <span className="min-w-0 flex-1" title={path}>
                  <span className="block truncate">{path}</span>
                  <span className="text-muted-foreground block text-xs tabular-nums">
                    {formatArtifactBytes(file.size)} ·{" "}
                    {formatTimeAgo(file.deleted_at * 1000, locale)}
                  </span>
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={`${copy.restore}: ${path}`}
                  title={running ? copy.restoreBusy : undefined}
                  disabled={running || restore.isPending}
                  onClick={() =>
                    restore.mutate(file.id, {
                      onSuccess: (outcome) => {
                        if (outcome === null)
                          toast.success(copy.restored(path));
                        else if (outcome === "busy")
                          toast.error(copy.restoreBusy);
                        else if (outcome === "taken")
                          toast.error(copy.restoreTaken);
                        else toast.error(copy.restoreFailed);
                      },
                      onError: () => toast.error(copy.restoreFailed),
                    })
                  }
                >
                  <Undo2Icon />
                  {copy.restore}
                </Button>
              </li>
            );
          })}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}

function TreeNode({
  node,
  depth,
  expanded,
}: {
  node: FileNode;
  depth: number;
  expanded: boolean;
}) {
  const { showFile } = useWorkbench();
  const indent = { paddingLeft: `${depth * 16 + 8}px` };
  const file = node.file;
  const row =
    "hover:bg-muted/60 focus-visible:ring-ring flex h-8 w-full min-w-0 items-center gap-1.5 rounded-md pr-2 text-left text-sm outline-none focus-visible:ring-2";
  if (file) {
    return (
      <li>
        <button
          type="button"
          className={row}
          style={indent}
          title={node.path}
          onClick={() => showFile(node.path)}
        >
          <span className="size-4 shrink-0" />
          <FileTypeIcon filename={node.name} compact className="size-5" />
          <span className="min-w-0 flex-1 truncate">{node.name}</span>
          <span className="text-muted-foreground shrink-0 text-xs tabular-nums">
            {formatArtifactBytes(file.size)}
          </span>
        </button>
      </li>
    );
  }
  return (
    <li>
      <Collapsible defaultOpen={expanded || depth < 2}>
        <CollapsibleTrigger className={cn(row, "group")} style={indent}>
          <ChevronRightIcon className="text-muted-foreground size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
          <FolderIcon className="text-muted-foreground size-4 shrink-0" />
          <span className="truncate">{node.name}</span>
        </CollapsibleTrigger>
        <CollapsibleContent>
          <ul className="flex flex-col">
            {node.children.map((child) => (
              <TreeNode
                key={child.path}
                node={child}
                depth={depth + 1}
                expanded={expanded}
              />
            ))}
          </ul>
        </CollapsibleContent>
      </Collapsible>
    </li>
  );
}
