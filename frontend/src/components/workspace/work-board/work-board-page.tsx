"use client";

import {
  ListChecksIcon,
  PlusIcon,
  SlidersHorizontalIcon,
  XIcon,
} from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { changeEach } from "@/core/agents/manage";
import { useI18n } from "@/core/i18n/hooks";
import { useLocalSettings } from "@/core/settings/hooks";
import {
  ALL_COLUMNS,
  assigneeName,
  BOARD_COLUMNS,
  canCancel,
  groupItemsIntoColumns,
  NONE_VALUE,
  searchWork,
  type BoardFilter,
} from "@/core/work-board/board";
import {
  cancelWorkItem,
  useInvalidateBoard,
  useWorkItems,
} from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { useOpenItem } from "./use-open-item";
import { useWorkLookups } from "./use-work-lookups";
import { WorkBoardColumns } from "./work-board-columns";
import { WorkItemDialog } from "./work-item-dialog";
import { WorkItemSheet } from "./work-item-sheet";
import { errorDescription } from "./work-item-state";
import { WorkItemsDeleteDialog } from "./work-items-delete-dialog";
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
  const [openItemId, setOpenItem] = useOpenItem();
  const [filter, setFilter] = useState<BoardFilter>("all");
  const [projectId, setProjectId] = useState<string>(NONE_VALUE);
  const [showCancelled, setShowCancelled] = useState(false);
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const [settings, setSettings] = useLocalSettings();
  const showSubtasks = settings.workSubtasks;
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<ReadonlySet<string> | null>(null);
  const [deleting, setDeleting] = useState<WorkItem[] | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const refresh = useInvalidateBoard();
  const lookups = useWorkLookups();
  const board = useWorkItems(projectId === NONE_VALUE ? null : projectId);
  const items = useMemo(() => board.data?.items ?? [], [board.data]);
  const { agentNames, teamNames } = lookups;
  const columns = useMemo(
    () =>
      groupItemsIntoColumns(items, filter, {
        showSubtasks,
        opened,
        matches: searchWork(query, (item) =>
          assigneeName(item, agentNames, teamNames),
        ),
      }),
    [agentNames, filter, items, opened, query, showSubtasks, teamNames],
  );
  const statuses = showCancelled ? ALL_COLUMNS : BOARD_COLUMNS;
  const agentsWorking = board.data?.agents_working ?? 0;
  // Only what the board shows can be picked, so nothing hidden is deleted.
  const shown = statuses
    .flatMap((status) => columns[status])
    .filter((item) => !item.parent_id);
  const chosen = picked ? shown.filter((item) => picked.has(item.id)) : [];
  const cancellable = chosen.filter(canCancel);
  const filtered = query.trim() !== "" || filter !== "all";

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

  const onPick = useCallback(
    ({ id }: WorkItem) =>
      setPicked((current) => {
        const next = new Set(current);
        if (!next.delete(id)) next.add(id);
        return next;
      }),
    [],
  );

  const onCancel = async (rows: WorkItem[]) => {
    setCancelling(true);
    const result = await changeEach(rows, cancelWorkItem);
    setCancelling(false);
    void refresh();
    if (result.done.length > 0) {
      toast.success(w.select.cancelled(result.done.length));
    }
    if (result.failed.length > 0) {
      toast.error(w.select.cancelFailed, {
        description: result.failed
          .map(({ item, error }) => `${item.key}: ${errorDescription(error)}`)
          .join("\n"),
      });
    }
  };

  return (
    <>
      <WorkQuickAdd
        projectId={projectId === NONE_VALUE ? null : projectId}
        lookups={lookups}
        onOpen={onOpen}
      />
      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label={w.search}
          placeholder={w.searchPlaceholder}
          className="h-8 w-full sm:w-56"
        />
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
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm">
              <SlidersHorizontalIcon />
              {w.display}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuCheckboxItem
              checked={showSubtasks}
              onCheckedChange={(checked) =>
                setSettings("workSubtasks", checked)
              }
              onSelect={(event) => event.preventDefault()}
            >
              {w.showSubtasks}
            </DropdownMenuCheckboxItem>
            <DropdownMenuCheckboxItem
              checked={showCancelled}
              onCheckedChange={setShowCancelled}
              onSelect={(event) => event.preventDefault()}
            >
              {w.showCancelled}
            </DropdownMenuCheckboxItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button
          variant={picked ? "secondary" : "outline"}
          size="sm"
          aria-pressed={picked !== null}
          disabled={!picked && shown.length === 0}
          onClick={() => setPicked(picked ? null : new Set())}
        >
          <ListChecksIcon />
          {w.select.start}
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

      {board.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm">
          <p className="text-destructive">
            {w.loadFailed}{" "}
            {board.error instanceof Error ? board.error.message : null}
          </p>
          <Button variant="outline" size="sm" onClick={() => board.refetch()}>
            {w.retry}
          </Button>
        </div>
      ) : board.isPending ? (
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
      ) : shown.length === 0 && filtered ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyTitle>{w.noMatchesTitle}</EmptyTitle>
            <EmptyDescription>{w.noMatchesDescription}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button
              variant="outline"
              onClick={() => {
                setQuery("");
                setFilter("all");
              }}
            >
              {w.clearFilters}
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
          picked={picked}
          onPick={onPick}
          onCancel={(rows) => void onCancel(rows)}
          onDelete={setDeleting}
        />
      )}

      {picked && (
        <div
          role="toolbar"
          aria-label={w.select.label}
          className="bg-popover flex flex-wrap items-center gap-2 self-center rounded-lg border px-3 py-2"
        >
          <span role="status" className="mr-2 text-sm font-medium">
            {chosen.length === 0
              ? w.select.hint
              : w.select.count(chosen.length)}
          </span>
          {chosen.length < shown.length && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setPicked(new Set(shown.map((item) => item.id)))}
            >
              {w.select.all(shown.length)}
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={cancelling || cancellable.length === 0}
            onClick={() => void onCancel(cancellable)}
          >
            {w.select.cancel(Math.max(1, cancellable.length))}
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="text-destructive"
            disabled={cancelling || chosen.length === 0}
            onClick={() => setDeleting(chosen)}
          >
            {w.sheet.delete}
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={w.select.stop}
            onClick={() => setPicked(null)}
          >
            <XIcon />
          </Button>
        </div>
      )}

      {deleting && (
        <WorkItemsDeleteDialog
          items={deleting}
          onClose={() => setDeleting(null)}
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
