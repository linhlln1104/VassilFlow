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
import { deleteExperiment } from "@/core/harness-search/api";
import { shortTask } from "@/core/harness-search/experiment";
import { useInvalidateExperiments } from "@/core/harness-search/hooks";
import type { ExperimentSummary } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";

import { errorDescription } from "./improve-page-frame";

/**
 * Asks before it deletes `items`, one after the other. It closes when all went
 * well; otherwise it keeps the refused ones with the server's reason.
 */
export function ExperimentsDeleteDialog({
  items,
  onClose,
}: {
  items: ExperimentSummary[];
  onClose: () => void;
}) {
  const { t } = useI18n();
  const copy = t.improve.remove;
  const refresh = useInvalidateExperiments();
  const [rows, setRows] = useState(items);
  const [done, setDone] = useState<number | null>(null);
  const [failed, setFailed] = useState<BulkResult<ExperimentSummary>["failed"]>(
    [],
  );
  const running = done !== null;

  async function remove() {
    setDone(0);
    setFailed([]);
    const result = await changeEach(rows, async (row) => {
      await deleteExperiment(row.experiment_id);
      setDone((count) => (count ?? 0) + 1);
    });
    setDone(null);
    void refresh();
    if (result.done.length > 0) {
      toast.success(copy.removed(result.done.length));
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
          <DialogTitle className="[overflow-wrap:anywhere]">
            {copy.title(shortTask(rows[0]?.task ?? ""), rows.length)}
          </DialogTitle>
          <DialogDescription>{copy.body}</DialogDescription>
        </DialogHeader>
        {rows.length > 1 && (
          <ul className="flex max-h-48 list-disc flex-col gap-1 overflow-y-auto pl-5 text-sm">
            {rows.map((row) => (
              <li key={row.experiment_id} className="[overflow-wrap:anywhere]">
                {shortTask(row.task)}
              </li>
            ))}
          </ul>
        )}
        {failed.length > 0 && (
          <div role="alert" className="flex flex-col gap-1 text-sm">
            <p className="text-destructive font-medium">{copy.failed}</p>
            <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto">
              {failed.map(({ item, error }) => (
                <li
                  key={item.experiment_id}
                  className="[overflow-wrap:anywhere]"
                >
                  {shortTask(item.task)}:{" "}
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
            disabled={running}
            onClick={() => void remove()}
          >
            {running
              ? copy.removing(done, rows.length)
              : copy.confirm(rows.length)}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
