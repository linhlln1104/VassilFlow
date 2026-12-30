"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { changeEach, type BulkResult } from "@/core/agents/manage";
import { useI18n } from "@/core/i18n/hooks";
import { deleteWorkItem } from "@/core/work-board/api";
import {
  isItemActive,
  itemsWaitingFor,
  subtaskProgress,
} from "@/core/work-board/board";
import { useInvalidateBoard, useWorkItems } from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";

import { errorDescription } from "./work-item-state";

/**
 * Asks before it deletes `items`, one after the other. Items that run are left
 * out. It closes when all went well; otherwise it keeps the refused ones, each
 * with the server's reason, so that the user can try them again.
 */
export function WorkItemsDeleteDialog({
  items,
  onClose,
  onDeleted,
}: {
  items: WorkItem[];
  onClose: () => void;
  onDeleted?: (ids: string[]) => void;
}) {
  const { t } = useI18n();
  const s = t.workBoard.sheet;
  const refresh = useInvalidateBoard();
  // Of all projects: an item elsewhere can wait for one of these.
  const board = useWorkItems(null).data?.items;
  const [rows, setRows] = useState(items);
  const [done, setDone] = useState<number | null>(null);
  const [failed, setFailed] = useState<BulkResult<WorkItem>["failed"]>([]);
  const running = done !== null;
  const now = new Map(board?.map((item) => [item.id, item]));
  const active = rows.filter((row) => isItemActive(now.get(row.id) ?? row));
  const deletable = rows.filter((row) => !active.includes(row));
  const waiting = itemsWaitingFor(
    new Set(deletable.map((row) => row.id)),
    board ?? [],
  );

  async function remove() {
    setDone(0);
    setFailed([]);
    const result = await changeEach(deletable, async (row) => {
      await deleteWorkItem(row.id);
      setDone((count) => (count ?? 0) + 1);
    });
    setDone(null);
    void refresh();
    if (result.done.length > 0) {
      toast.success(s.deleted(result.done.length));
      onDeleted?.(result.done.map((row) => row.id));
    }
    if (result.failed.length === 0) {
      onClose();
      return;
    }
    setRows(result.failed.map(({ item }) => item));
    setFailed(result.failed);
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !running && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {s.deleteTitle(rows.map((row) => row.key).join(", "), rows.length)}
          </DialogTitle>
          <DialogDescription>{s.deleteBody}</DialogDescription>
        </DialogHeader>
        <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto text-sm">
          {rows.map((row) => {
            const parts = subtaskProgress(row.id, board ?? []);
            return (
              <li key={row.id} className="[overflow-wrap:anywhere]">
                <span className="text-muted-foreground font-mono text-xs">
                  {row.key}
                </span>{" "}
                {row.title}
                {parts && (
                  <span className="text-muted-foreground">
                    {" · "}
                    {t.workBoard.card.subtaskCount(parts.total)}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
        {active.length > 0 && (
          <p className="text-sm font-medium">
            {s.deleteRunning(active.map((row) => row.key).join(", "))}
          </p>
        )}
        {waiting.length > 0 && (
          <p className="text-sm font-medium">
            {s.deleteWaiting(waiting.map((item) => item.key).join(", "))}
          </p>
        )}
        {failed.length > 0 && (
          <div role="alert" className="flex flex-col gap-1 text-sm">
            <p className="text-destructive font-medium">{s.deleteFailed}</p>
            <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto">
              {failed.map(({ item, error }) => (
                <li key={item.id} className="[overflow-wrap:anywhere]">
                  <span className="font-medium">{item.key}</span>
                  {": "}
                  <span className="text-muted-foreground">
                    {errorDescription(error)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={running}>
            {t.common.cancel}
          </Button>
          <Button
            variant="destructive"
            disabled={running || deletable.length === 0}
            onClick={() => void remove()}
          >
            {running
              ? s.deleting(done, deletable.length)
              : s.deleteAction(Math.max(1, deletable.length))}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
