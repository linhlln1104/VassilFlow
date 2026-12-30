"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronRightIcon,
  FilesIcon,
  FolderIcon,
  RefreshCwIcon,
  SearchIcon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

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
import { threadFilesQueryKey, useThreadFiles } from "@/core/workbench/api";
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
        </section>
      )}
    </div>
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
