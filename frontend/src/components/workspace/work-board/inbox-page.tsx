"use client";

import { ArrowRightIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import {
  groupInboxEntries,
  INBOX_GROUPS,
  nextInboxItem,
  WORK_BOARD_IDLE_POLL_MS,
} from "@/core/work-board/board";
import {
  cancelWorkItem,
  useInvalidateBoard,
  useWorkInbox,
  useWorkItems,
} from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";

import { InboxRow } from "./inbox-row";
import { useOpenItem } from "./use-open-item";
import { useWorkLookups } from "./use-work-lookups";
import { WorkItemSheet } from "./work-item-sheet";
import { errorDescription } from "./work-item-state";
import { WorkItemsDeleteDialog } from "./work-items-delete-dialog";
import { WorkPageFrame } from "./work-page-frame";

function InboxContent() {
  const { t } = useI18n();
  const inbox = t.workBoard.inbox;
  const query = useWorkInbox({ pollMs: WORK_BOARD_IDLE_POLL_MS });
  const board = useWorkItems(null).data?.items;
  const lookups = useWorkLookups();
  const refresh = useInvalidateBoard();
  const [openItemId, setOpenItem] = useOpenItem();
  const [deleting, setDeleting] = useState<WorkItem | null>(null);
  const items = useMemo(() => board ?? [], [board]);
  const byId = useMemo(
    () => new Map(items.map((item) => [item.id, item])),
    [items],
  );
  const groups = useMemo(
    () => groupInboxEntries(query.data?.entries ?? []),
    [query.data],
  );
  const order = useMemo(
    () =>
      INBOX_GROUPS.flatMap((group) => groups[group])
        .filter((entry) => entry.kind === "work_item")
        .map((entry) => entry.id),
    [groups],
  );
  // Where the open item stood: it leaves the list once it is dealt with.
  const [stood, setStood] = useState<{ id: string; order: string[] } | null>(
    null,
  );
  if (
    openItemId &&
    order.includes(openItemId) &&
    (stood?.id !== openItemId || stood.order !== order)
  ) {
    setStood({ id: openItemId, order });
  }
  const next =
    query.data && openItemId && !order.includes(openItemId)
      ? nextInboxItem(
          stood?.id === openItemId ? stood.order : [],
          openItemId,
          order,
        )
      : null;

  const onCancel = async (item: WorkItem) => {
    try {
      await cancelWorkItem(item);
      toast.success(t.workBoard.actions.dropped);
    } catch (error) {
      toast.error(t.workBoard.actions.dropFailed, {
        description: errorDescription(error),
      });
    }
    void refresh();
  };

  let list;
  if (query.isError && !query.data) {
    list = (
      <div role="alert" className="flex flex-col items-start gap-2 text-sm">
        <p className="text-destructive">
          {t.workBoard.loadFailed}{" "}
          {query.error instanceof Error ? query.error.message : null}
        </p>
        <Button variant="outline" size="sm" onClick={() => query.refetch()}>
          {t.workBoard.retry}
        </Button>
      </div>
    );
  } else if (query.isPending) {
    list = <Skeleton className="h-48 w-full" />;
  } else if (query.data?.entries.length === 0) {
    list = (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{inbox.emptyTitle}</EmptyTitle>
          <EmptyDescription>{inbox.emptyDescription}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  } else {
    list = (
      <div className="flex flex-col gap-6" data-testid="work-inbox">
        {INBOX_GROUPS.filter((group) => groups[group].length > 0).map(
          (group) => (
            <section
              key={group}
              aria-labelledby={`inbox-${group}`}
              className="flex flex-col gap-2"
            >
              <h2 id={`inbox-${group}`} className="text-sm font-medium">
                {inbox.groups[group]}{" "}
                <span className="text-muted-foreground font-normal tabular-nums">
                  {groups[group].length}
                </span>
              </h2>
              <ul className="divide-y rounded-lg border">
                {groups[group].map((entry) => (
                  <InboxRow
                    key={`${entry.kind}:${entry.id}`}
                    entry={entry}
                    item={
                      entry.kind === "work_item"
                        ? byId.get(entry.id)
                        : undefined
                    }
                    items={items}
                    lookups={lookups}
                    open={entry.id === openItemId}
                    onCancel={(item) => void onCancel(item)}
                    onDelete={setDeleting}
                  />
                ))}
              </ul>
            </section>
          ),
        )}
      </div>
    );
  }

  return (
    <>
      {list}
      {deleting && (
        <WorkItemsDeleteDialog
          items={[deleting]}
          onClose={() => setDeleting(null)}
        />
      )}
      <WorkItemSheet
        itemId={openItemId}
        onOpenChange={(open) => {
          if (!open) setOpenItem(null);
        }}
        lookups={lookups}
        footer={
          next && (
            <Button
              variant="outline"
              className="self-end"
              onClick={() => setOpenItem(next)}
            >
              {inbox.next}
              <ArrowRightIcon />
            </Button>
          )
        }
      />
    </>
  );
}

export function InboxPage() {
  const { t } = useI18n();
  return (
    <WorkPageFrame
      title={t.sidebar.inbox}
      description={t.workBoard.inbox.description}
    >
      <InboxContent />
    </WorkPageFrame>
  );
}
