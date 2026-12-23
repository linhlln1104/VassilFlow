"use client";

import { PlusIcon } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useId, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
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
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useI18n } from "@/core/i18n/hooks";
import { useLocalSettings } from "@/core/settings/hooks";
import {
  ALL_COLUMNS,
  BOARD_COLUMNS,
  groupItemsIntoColumns,
  NONE_VALUE,
  type BoardFilter,
} from "@/core/work-board/board";
import { useWorkItems } from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { useWorkLookups } from "./use-work-lookups";
import { WorkBoardColumns } from "./work-board-columns";
import { WorkItemDialog } from "./work-item-dialog";
import { WorkItemSheet } from "./work-item-sheet";
import { WorkPageFrame } from "./work-page-frame";
import { WorkQuickAdd } from "./work-quick-add";

const FILTERS: BoardFilter[] = ["all", "agents", "teams", "mine"];

function BoardContent({
  createOpen,
  setCreateOpen,
}: {
  createOpen: boolean;
  setCreateOpen: (open: boolean) => void;
}) {
  const { t } = useI18n();
  const w = t.workBoard;
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const openItemId = searchParams.get("item");
  const [filter, setFilter] = useState<BoardFilter>("all");
  const [projectId, setProjectId] = useState<string>(NONE_VALUE);
  const [showCancelled, setShowCancelled] = useState(false);
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const [settings, setSettings] = useLocalSettings();
  const showSubtasks = settings.workSubtasks;
  const subtasksId = useId();
  const lookups = useWorkLookups();
  const query = useWorkItems(projectId === NONE_VALUE ? null : projectId);
  const items = useMemo(() => query.data?.items ?? [], [query.data]);
  const columns = useMemo(
    () => groupItemsIntoColumns(items, filter, { showSubtasks, opened }),
    [filter, items, opened, showSubtasks],
  );
  const statuses = showCancelled ? ALL_COLUMNS : BOARD_COLUMNS;
  const agentsWorking = query.data?.agents_working ?? 0;

  const setOpenItem = useCallback(
    (itemId: string | null) => {
      const params = new URLSearchParams(searchParams.toString());
      if (itemId) params.set("item", itemId);
      else params.delete("item");
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const onOpen = useCallback(
    (item: WorkItem) => setOpenItem(item.id),
    [setOpenItem],
  );

  const onToggleSubtasks = useCallback(
    ({ id }: WorkItem) =>
      setOpened((current) => {
        const next = new Set(current);
        if (!next.delete(id)) next.add(id);
        return next;
      }),
    [],
  );

  return (
    <>
      <WorkQuickAdd
        projectId={projectId === NONE_VALUE ? null : projectId}
        lookups={lookups}
        onOpen={onOpen}
      />
      <div className="flex flex-wrap items-center gap-3">
        <ToggleGroup
          type="single"
          value={filter}
          onValueChange={(value) => {
            if (value) setFilter(value as BoardFilter);
          }}
          aria-label={w.filters.label}
          size="sm"
          spacing={1}
          className="flex-wrap"
        >
          {FILTERS.map((value) => (
            <ToggleGroupItem
              key={value}
              value={value}
              className="data-[state=on]:bg-secondary rounded-full px-3"
            >
              {w.filters[value]}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <Select value={projectId} onValueChange={setProjectId}>
          <SelectTrigger
            size="sm"
            className="w-48"
            aria-label={w.projectFilter}
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NONE_VALUE}>{w.allProjects}</SelectItem>
            {lookups.projects.map((project) => (
              <SelectItem key={project.id} value={project.id}>
                {project.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <div className="flex items-center gap-2">
          <Switch
            id={subtasksId}
            checked={showSubtasks}
            onCheckedChange={(checked) => setSettings("workSubtasks", checked)}
          />
          <label htmlFor={subtasksId} className="text-sm">
            {w.showSubtasks}
          </label>
        </div>
        <Button
          variant="ghost"
          size="sm"
          aria-pressed={showCancelled}
          onClick={() => setShowCancelled((value) => !value)}
        >
          {showCancelled ? w.hideCancelled : w.showCancelled}
        </Button>
        <span
          role="status"
          data-testid="work-agents-working"
          className={cn(
            "ml-auto inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs",
            agentsWorking > 0 ? "text-foreground" : "text-muted-foreground",
          )}
        >
          <span
            aria-hidden
            className={cn(
              "size-2 rounded-full",
              agentsWorking > 0
                ? "bg-run-completed motion-safe:animate-pulse"
                : "bg-muted-foreground/40",
            )}
          />
          {w.agentsWorking(agentsWorking)}
        </span>
      </div>

      {query.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm">
          <p className="text-destructive">
            {w.loadFailed}{" "}
            {query.error instanceof Error ? query.error.message : null}
          </p>
          <Button variant="outline" size="sm" onClick={() => query.refetch()}>
            {w.retry}
          </Button>
        </div>
      ) : query.isPending ? (
        <div className="flex gap-3 overflow-hidden">
          {BOARD_COLUMNS.map((status) => (
            <Skeleton key={status} className="h-72 w-72 shrink-0" />
          ))}
        </div>
      ) : items.length === 0 && projectId === NONE_VALUE ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyTitle>{w.emptyTitle}</EmptyTitle>
            <EmptyDescription>{w.emptyDescription}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button onClick={() => setCreateOpen(true)}>
              <PlusIcon />
              {w.newItem}
            </Button>
          </EmptyContent>
        </Empty>
      ) : (
        <WorkBoardColumns
          columns={columns}
          statuses={statuses}
          allItems={items}
          lookups={lookups}
          opened={opened}
          onToggleSubtasks={onToggleSubtasks}
          onOpen={onOpen}
        />
      )}

      <WorkItemDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        defaultProjectId={projectId === NONE_VALUE ? null : projectId}
        lookups={lookups}
        onCreated={(item) => setOpenItem(item.id)}
      />
      <WorkItemSheet
        itemId={openItemId}
        onOpenChange={(open) => {
          if (!open) setOpenItem(null);
        }}
        lookups={lookups}
      />
    </>
  );
}

/**
 * The Kanban board. Data hooks live in `BoardContent`, which the frame mounts
 * only while the work board is on.
 */
export function WorkBoardPage() {
  const { t } = useI18n();
  const [createOpen, setCreateOpen] = useState(false);
  return (
    <WorkPageFrame
      title={t.sidebar.work}
      description={t.workBoard.description}
      wide
      actions={
        <Button onClick={() => setCreateOpen(true)}>
          <PlusIcon />
          {t.workBoard.newItem}
        </Button>
      }
    >
      <BoardContent createOpen={createOpen} setCreateOpen={setCreateOpen} />
    </WorkPageFrame>
  );
}
