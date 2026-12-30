"use client";

import { Loader2Icon, PlayIcon } from "lucide-react";
import { useId, useState } from "react";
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
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import {
  decodeAssignee,
  followDraft,
  NONE_VALUE,
  othersOnFiles,
  workDelivery,
} from "@/core/work-board/board";
import {
  useAssignWork,
  useCreateWorkItem,
  useWorkItems,
  WorkNotStartedError,
} from "@/core/work-board/hooks";
import type {
  WorkItem,
  WorkItemDetail,
  WorkLeftPoint,
} from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { errorDescription } from "./work-item-state";
import {
  AgentSelect,
  AssigneeSelect,
  Field,
  ModelSelect,
} from "./work-pickers";

const MAX_DESCRIPTION = 20000;

export interface FollowUp {
  /** The finished item, with its subtasks when they are known. */
  item: WorkItem & Partial<Pick<WorkItemDetail, "subtasks">>;
  points: readonly WorkLeftPoint[];
}

/**
 * Opens the item in which work goes on from a finished one. The user reads and
 * changes everything the agents get, so the click is the approval. Mount it
 * only while it is open: the form starts from `followUp` once.
 */
export function WorkFollowDialog({
  followUp: { item, points },
  lookups,
  onClose,
  onCreated,
}: {
  followUp: FollowUp;
  lookups: WorkLookups;
  onClose: () => void;
  /** The item exists, also when it could not start. */
  onCreated: () => void;
}) {
  const { t } = useI18n();
  const w = t.workBoard;
  const f = w.follow;
  const d = w.dialog;
  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const assign = useAssignWork();
  const create = useCreateWorkItem();
  const board = useWorkItems(null);
  const [draft, setDraft] = useState(() =>
    followDraft(item, points, lookups, {
      ...w.points,
      before: f.beforeProblem,
      titleFor: (count) => f.titleFor(count, item.key),
    }),
  );
  const change = (part: Partial<typeof draft>) =>
    setDraft((current) => ({ ...current, ...part }));

  const busy = assign.isPending || create.isPending;
  const tooLong = draft.description.length > MAX_DESCRIPTION;
  const canSend = draft.title.trim() !== "" && !tooLong && !busy;
  const fromChat = item.files_in_chat === true;
  const aside = fromChat ? (workDelivery(item)?.aside ?? []) : [];
  const others = fromChat
    ? othersOnFiles(board.data?.items ?? [], item).map(({ key }) => key)
    : [];
  const team = draft.assignee.startsWith("team:");

  const send = (run: boolean) => {
    if (!canSend) return;
    const choice = decodeAssignee(draft.assignee, "");
    const payload = {
      title: draft.title.trim(),
      description: draft.description.trim(),
      status: "todo" as const,
      priority: item.priority,
      assignee_kind: choice.kind,
      assignee: choice.assignee,
      // A team brings its own reviewer.
      reviewer_agent:
        team || draft.reviewer === NONE_VALUE ? null : draft.reviewer,
      model_name: draft.model,
      acceptance: true,
      follows: { item_id: item.id, points: points.map((point) => point.id) },
    };
    (run ? assign : create).mutate(payload, {
      onSuccess: ({ key }) => {
        toast.success(run ? w.quick.assigned(key) : f.kept(key));
        onCreated();
      },
      onError: (error) => {
        const description = errorDescription(error);
        if (error instanceof WorkNotStartedError) {
          // The item is on the board; a second try would make another one.
          toast.error(w.quick.notStarted(error.item.key), { description });
          onCreated();
          return;
        }
        toast.error(d.createFailed, { description });
      },
    });
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !busy) onClose();
      }}
    >
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{f.dialogTitle(item.key)}</DialogTitle>
          <DialogDescription>
            {fromChat
              ? f.fromChat
              : item.home_thread_id
                ? f.fromSession(item.key)
                : w.quick.noFiles}
          </DialogDescription>
        </DialogHeader>
        <form
          data-testid="work-follow-form"
          onSubmit={(event) => {
            event.preventDefault();
            send(true);
          }}
          className="flex flex-col gap-4"
        >
          <Field id={id("title")} label={d.titleLabel}>
            <Input
              id={id("title")}
              value={draft.title}
              maxLength={300}
              required
              autoFocus
              placeholder={d.titlePlaceholder}
              onChange={(event) => change({ title: event.target.value })}
            />
          </Field>
          <Field id={id("description")} label={d.descriptionLabel}>
            <Textarea
              id={id("description")}
              value={draft.description}
              rows={8}
              className="max-h-80"
              placeholder={d.descriptionPlaceholder}
              onChange={(event) => change({ description: event.target.value })}
            />
          </Field>
          {tooLong && (
            <p role="alert" className="text-destructive text-xs">
              {w.actions.notesTooLong}
            </p>
          )}
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id={id("assignee")} label={d.assignee}>
              <AssigneeSelect
                id={id("assignee")}
                value={draft.assignee}
                onChange={(assignee) => change({ assignee })}
                agents={lookups.agents}
                teams={lookups.teams}
                runnableOnly
              />
            </Field>
            {!team && (
              <Field id={id("reviewer")} label={d.reviewer}>
                <AgentSelect
                  id={id("reviewer")}
                  value={draft.reviewer}
                  onChange={(reviewer) => change({ reviewer })}
                  agents={lookups.agents}
                  noneLabel={d.reviewerNone}
                />
              </Field>
            )}
            <Field id={id("model")} label={d.model}>
              <ModelSelect
                id={id("model")}
                value={draft.model}
                onChange={(model) => change({ model })}
                models={lookups.models}
                defaultLabel={d.modelDefault}
              />
            </Field>
          </div>
          {draft.replaced && (
            <p role="status" className="text-sm">
              {f.replaced}
            </p>
          )}
          {others.length > 0 && (
            <p role="status" className="text-sm">
              {f.others(others.join(", "))}
            </p>
          )}
          {aside.length > 0 && (
            <p className="text-sm break-words">
              {f.aside(`outputs/${item.key}/`)}
            </p>
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={onClose}
            >
              {t.common.cancel}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={!canSend}
              onClick={() => send(false)}
            >
              {create.isPending ? f.keeping : f.keep}
            </Button>
            <Button type="submit" disabled={!canSend}>
              {assign.isPending ? (
                <Loader2Icon aria-hidden className="motion-safe:animate-spin" />
              ) : (
                <PlayIcon aria-hidden />
              )}
              {assign.isPending ? w.quick.assigning : w.quick.assign}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
