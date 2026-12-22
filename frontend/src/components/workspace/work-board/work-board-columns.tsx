"use client";

import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useDndContext,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { useState } from "react";
import { toast } from "sonner";

import { useI18n } from "@/core/i18n/hooks";
import {
  assigneeName,
  canDropOn,
  isItemActive,
  isManualStatus,
  positionAfter,
  subtaskProgress,
} from "@/core/work-board/board";
import { useUpdateWorkItem } from "@/core/work-board/hooks";
import type { WorkItem, WorkItemStatus } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import type { WorkLookups } from "./use-work-lookups";
import { WorkItemCardBody } from "./work-item-card";

interface CardContext {
  allItems: readonly WorkItem[];
  lookups: WorkLookups;
}

function cardProps(item: WorkItem, { allItems, lookups }: CardContext) {
  return {
    item,
    assigneeName: assigneeName(item, lookups.agentNames, lookups.teamNames),
    projectName: item.project_id
      ? (lookups.projectNames.get(item.project_id) ?? null)
      : null,
    progress:
      item.assignee_kind === "team" ? subtaskProgress(item.id, allItems) : null,
  };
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
  const draggable = !isItemActive(item);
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
      // The card still opens its sheet while the board drives the item.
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
        draggable ? "cursor-grab active:cursor-grabbing" : "cursor-pointer",
        isDragging && "opacity-40",
      )}
    >
      <WorkItemCardBody {...cardProps(item, context)} />
    </div>
  );
}

function BoardColumn({
  status,
  items,
  context,
  onOpen,
}: {
  status: WorkItemStatus;
  items: WorkItem[];
  context: CardContext;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const { active } = useDndContext();
  const dragged = (active?.data.current as { item?: WorkItem } | undefined)
    ?.item;
  const accepts = dragged ? canDropOn(dragged, status) : false;
  const label = t.workBoard.columns[status];
  return (
    <section
      ref={setNodeRef}
      aria-label={t.workBoard.columnLabel(label, items.length)}
      data-testid={`work-column-${status}`}
      className={cn(
        "bg-muted/40 flex max-h-full w-72 shrink-0 flex-col rounded-lg border transition-colors",
        dragged && accepts && "border-ring/60 border-dashed",
        dragged && accepts && isOver && "bg-accent",
        dragged && !accepts && "opacity-60",
      )}
    >
      <header className="flex items-center gap-2 px-3 pt-3 pb-2">
        <h2 className="text-sm font-medium">{label}</h2>
        <span className="text-muted-foreground text-xs tabular-nums">
          {items.length}
        </span>
      </header>
      <div className="flex min-h-24 flex-col gap-2 overflow-y-auto px-2 pb-2">
        {items.map((item) => (
          <DraggableCard
            key={item.id}
            item={item}
            context={context}
            onOpen={onOpen}
          />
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
 * The Kanban columns. A card can be dropped only on Backlog, To do, Done and
 * Cancelled, and only while the board is not driving it; the server enforces
 * the same rules and its refusal is shown as a toast.
 */
export function WorkBoardColumns({
  columns,
  statuses,
  allItems,
  lookups,
  onOpen,
}: {
  columns: Record<WorkItemStatus, WorkItem[]>;
  statuses: readonly WorkItemStatus[];
  allItems: readonly WorkItem[];
  lookups: WorkLookups;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const update = useUpdateWorkItem();
  const [dragged, setDragged] = useState<WorkItem | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor),
  );
  const context: CardContext = { allItems, lookups };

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
        payload: { status: target, position: positionAfter(columns[target]) },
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
