"use client";

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MeasuringStrategy,
  PointerSensor,
  pointerWithin,
  rectIntersection,
  useDndContext,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import {
  BanIcon,
  CheckIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  EllipsisVerticalIcon,
  PanelRightOpenIcon,
  Trash2Icon,
} from "lucide-react";
import { Fragment, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useI18n } from "@/core/i18n/hooks";
import {
  assigneeName,
  canCancel,
  canDrag,
  canDropOn,
  doneSubtasks,
  isFinished,
  isManualStatus,
  partOrder,
  positionAfter,
  subtaskProgress,
  subtasksOf,
} from "@/core/work-board/board";
import { useUpdateWorkItem } from "@/core/work-board/hooks";
import type { WorkItem, WorkItemStatus } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import type { WorkLookups } from "./use-work-lookups";
import { WorkItemCardBody, WorkSubtaskCardBody } from "./work-item-card";

interface CardContext {
  allItems: readonly WorkItem[];
  lookups: WorkLookups;
  /** Finished items whose subtasks the user opened. */
  opened: ReadonlySet<string>;
  onToggleSubtasks: (item: WorkItem) => void;
  /** The chosen items while the user picks several; null otherwise. */
  picked: ReadonlySet<string> | null;
  onPick: (item: WorkItem) => void;
  onCancel: (items: WorkItem[]) => void;
  onDelete: (items: WorkItem[]) => void;
}

function cardProps(
  item: WorkItem,
  { allItems, lookups }: Pick<CardContext, "allItems" | "lookups">,
) {
  return {
    item,
    assigneeName: assigneeName(item, lookups.agentNames, lookups.teamNames),
    projectName: item.project_id
      ? (lookups.projectNames.get(item.project_id) ?? null)
      : null,
    progress: subtaskProgress(item.id, allItems),
  };
}

function CardBody({ item, context }: { item: WorkItem; context: CardContext }) {
  const { allItems, lookups } = context;
  const parent = item.parent_id
    ? allItems.find((other) => other.id === item.parent_id)
    : undefined;
  const card = cardProps(item, context);
  if (!parent) return <WorkItemCardBody {...card} />;
  const siblings = subtasksOf(parent.id, allItems).filter(
    (other) => other.status !== "cancelled",
  );
  return (
    <WorkSubtaskCardBody
      item={item}
      parent={parent}
      assigneeName={card.assigneeName}
      after={partOrder(item, siblings).after}
      agentNames={lookups.agentNames}
    />
  );
}

/**
 * Beside the card, because a button inside another one is unreachable for some.
 * Menus that open a dialog are not modal here: when the dialog closes before
 * the menu's exit animation ends, a modal one leaves the page without clicks.
 */
function CardMenu({
  item,
  context,
  onOpen,
}: {
  item: WorkItem;
  context: CardContext;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const w = t.workBoard;
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={w.card.menu(item.key)}
          className="text-muted-foreground absolute top-1 right-1 size-8"
        >
          <EllipsisVerticalIcon />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => onOpen(item)}>
          <PanelRightOpenIcon />
          {w.card.openAction}
        </DropdownMenuItem>
        {canCancel(item) && (
          <DropdownMenuItem onSelect={() => context.onCancel([item])}>
            <BanIcon />
            {w.select.cancel(1)}
          </DropdownMenuItem>
        )}
        <DropdownMenuItem
          variant="destructive"
          onSelect={() => context.onDelete([item])}
        >
          <Trash2Icon />
          {w.sheet.delete}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** A card while several are picked. A subtask goes with its item. */
function PickableCard({
  item,
  context,
}: {
  item: WorkItem;
  context: CardContext;
}) {
  const { t } = useI18n();
  const chosen = context.picked?.has(item.id) === true;
  if (item.parent_id) {
    return (
      <div className="bg-card rounded-lg border border-dashed p-3 opacity-50">
        <CardBody item={item} context={context} />
      </div>
    );
  }
  return (
    <div
      role="checkbox"
      aria-checked={chosen}
      tabIndex={0}
      aria-label={t.workBoard.select.pick(item.key, item.title)}
      data-testid={`work-item-card-${item.key}`}
      onClick={() => context.onPick(item)}
      onKeyDown={(event) => {
        if (event.key !== " " && event.key !== "Enter") return;
        event.preventDefault();
        context.onPick(item);
      }}
      className={cn(
        "bg-card hover:bg-accent/60 focus-visible:ring-ring/50 relative cursor-pointer rounded-lg border p-3 text-left transition-colors outline-none focus-visible:ring-[3px]",
        chosen && "border-ring",
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute top-3 right-3 flex size-4 items-center justify-center rounded border",
          chosen && "bg-primary text-primary-foreground border-primary",
        )}
      >
        {chosen && <CheckIcon className="size-3" />}
      </span>
      <CardBody item={item} context={context} />
    </div>
  );
}

function DraggableCard({
  item,
  context,
  onOpen,
}: {
  item: WorkItem;
  context: CardContext;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const draggable = canDrag(item);
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: item.id,
    data: { item },
    disabled: !draggable,
  });
  return (
    <div
      ref={setNodeRef}
      {...attributes}
      {...listeners}
      role="button"
      tabIndex={0}
      // A card that cannot move still opens its sheet.
      aria-disabled={undefined}
      aria-label={t.workBoard.card.open(item.key, item.title)}
      data-testid={`work-item-card-${item.key}`}
      onClick={() => onOpen(item)}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          onOpen(item);
          return;
        }
        listeners?.onKeyDown?.(event);
      }}
      className={cn(
        "bg-card hover:bg-accent/60 focus-visible:ring-ring/50 rounded-lg border p-3 text-left transition-colors outline-none focus-visible:ring-[3px]",
        item.parent_id && "border-dashed",
        draggable ? "cursor-grab active:cursor-grabbing" : "cursor-pointer",
        isDragging && "opacity-40",
      )}
    >
      <CardBody item={item} context={context} />
    </div>
  );
}

/** Under an item that stands for subtasks: all of them, or the finished ones while it is open. */
function SubtasksToggle({
  item,
  context,
}: {
  item: WorkItem;
  context: CardContext;
}) {
  const { t } = useI18n();
  if (item.parent_id) return null;
  const finished = isFinished(item);
  const count = finished
    ? (subtaskProgress(item.id, context.allItems)?.total ?? 0)
    : doneSubtasks(item.id, context.allItems);
  if (count === 0) return null;
  const card = t.workBoard.card;
  const open = context.opened.has(item.id);
  const Icon = open ? ChevronDownIcon : ChevronRightIcon;
  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      aria-expanded={open}
      aria-label={
        finished
          ? card.subtasksOf(item.key, count)
          : card.doneSubtasksOf(item.key, count)
      }
      className="text-muted-foreground -mt-1 h-7 justify-start px-2 text-xs"
      onClick={() => context.onToggleSubtasks(item)}
    >
      <Icon aria-hidden />
      {finished ? card.subtaskCount(count) : card.doneSubtasks(count)}
    </Button>
  );
}

function BoardColumn({
  status,
  items,
  narrow,
  context,
  onOpen,
}: {
  status: WorkItemStatus;
  items: WorkItem[];
  /** An empty column is a strip until a card is dragged over it. */
  narrow: boolean;
  context: CardContext;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const { active, activatorEvent } = useDndContext();
  const dragged = (active?.data.current as { item?: WorkItem } | undefined)
    ?.item;
  const accepts = dragged ? canDropOn(dragged, status) : false;
  const w = t.workBoard;
  const label = w.columns[status];
  const own = items.filter((item) => !item.parent_id);
  const parts = items.length - own.length;
  // It opens under the pointer, and never moves other columns there before that:
  // a card that is let go where it was must stay. Keys need the full width.
  const strip =
    narrow &&
    items.length === 0 &&
    !(accepts && (isOver || activatorEvent instanceof KeyboardEvent));
  return (
    <section
      ref={setNodeRef}
      aria-label={w.columnLabel(label, own.length)}
      data-testid={`work-column-${status}`}
      className={cn(
        "bg-muted/40 flex max-h-full flex-col rounded-lg border transition-colors",
        strip ? "w-11 shrink-0" : "max-w-96 min-w-60 flex-1",
        dragged && accepts && "border-ring/60 border-dashed",
        dragged && accepts && isOver && "bg-accent",
        dragged && !accepts && "opacity-60",
      )}
    >
      <header
        className={cn(
          "flex items-center gap-2 px-3 pt-3 pb-2",
          strip && "h-full [writing-mode:vertical-rl]",
        )}
      >
        <h2
          className={cn(
            "text-sm font-medium whitespace-nowrap",
            strip && "text-muted-foreground",
          )}
        >
          {label}
        </h2>
        <span className="text-muted-foreground truncate text-xs tabular-nums">
          {own.length}
          {parts > 0 && ` · ${w.card.subtaskCount(parts)}`}
        </span>
        {!context.picked && own.length > 0 && isFinished({ status }) && (
          <DropdownMenu modal={false}>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={w.columnMenu(label)}
                className="text-muted-foreground -my-1.5 -mr-2 ml-auto shrink-0"
              >
                <EllipsisVerticalIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                variant="destructive"
                onSelect={() => context.onDelete(own)}
              >
                <Trash2Icon />
                {w.deleteColumn(own.length)}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </header>
      {/* relative: see WorkBoardColumns; here it keeps a long column from stretching the board. */}
      <div
        className={cn(
          "relative flex min-h-24 flex-col gap-2 overflow-y-auto px-2 pb-2",
          strip && "hidden",
        )}
      >
        {items.map((item) => (
          <Fragment key={item.id}>
            {context.picked ? (
              <PickableCard item={item} context={context} />
            ) : (
              <div className="relative">
                <DraggableCard item={item} context={context} onOpen={onOpen} />
                {!item.parent_id && (
                  <CardMenu item={item} context={context} onOpen={onOpen} />
                )}
              </div>
            )}
            <SubtasksToggle item={item} context={context} />
          </Fragment>
        ))}
        {items.length === 0 && (
          <p className="text-muted-foreground px-1 py-4 text-center text-xs">
            {dragged && accepts
              ? t.workBoard.dropHere
              : t.workBoard.emptyColumn}
          </p>
        )}
      </div>
    </section>
  );
}

/**
 * The column under the pointer takes the card. A card is wider than an empty
 * column, so its own area decides only for the keyboard.
 */
const columnUnderPointer: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length > 0 ? hits : rectIntersection(args);
};

/**
 * The Kanban columns. A card can be dropped only on Backlog, To do, Done and
 * Cancelled, and only while `canDropOn` allows it; the server enforces
 * the same rules and its refusal is shown as a toast.
 */
export function WorkBoardColumns({
  columns,
  statuses,
  onOpen,
  ...context
}: CardContext & {
  columns: Record<WorkItemStatus, WorkItem[]>;
  statuses: readonly WorkItemStatus[];
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const update = useUpdateWorkItem();
  const [dragged, setDragged] = useState<WorkItem | null>(null);
  const narrow = statuses.some((status) => columns[status].length > 0);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor),
  );

  const onDragStart = (event: DragStartEvent) => {
    const item = (event.active.data.current as { item?: WorkItem } | undefined)
      ?.item;
    setDragged(item ?? null);
  };

  const onDragEnd = (event: DragEndEvent) => {
    setDragged(null);
    const item = (event.active.data.current as { item?: WorkItem } | undefined)
      ?.item;
    const target = event.over?.id as WorkItemStatus | undefined;
    if (!item || !target || target === item.status) return;
    if (!isManualStatus(target) || !canDropOn(item, target)) {
      toast.error(t.workBoard.moveNotAllowed);
      return;
    }
    update.mutate(
      {
        itemId: item.id,
        payload: {
          status: target,
          position: positionAfter(columns[target].filter((c) => !c.parent_id)),
        },
      },
      {
        onError: (error) =>
          toast.error(t.workBoard.moveFailed, {
            description: error instanceof Error ? error.message : undefined,
          }),
      },
    );
  };

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={columnUnderPointer}
      // Empty columns widen during a drag, so their first size is wrong.
      measuring={{ droppable: { strategy: MeasuringStrategy.Always } }}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragCancel={() => setDragged(null)}
      accessibility={{
        screenReaderInstructions: { draggable: t.workBoard.dragInstructions },
      }}
    >
      {/* relative keeps the cards' sr-only labels inside this scroll area;
          without it they widen the whole page. */}
      <div
        role="region"
        aria-label={t.workBoard.boardLabel}
        className="relative flex min-h-0 flex-1 gap-3 overflow-x-auto pb-2"
        data-testid="work-board"
      >
        {statuses.map((status) => (
          <BoardColumn
            key={status}
            status={status}
            items={columns[status]}
            narrow={narrow}
            context={context}
            onOpen={onOpen}
          />
        ))}
      </div>
      <DragOverlay dropAnimation={null}>
        {dragged ? (
          <div className="bg-card w-68 rotate-1 rounded-lg border p-3 shadow-lg">
            <WorkItemCardBody {...cardProps(dragged, context)} />
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}
