"use client";

import { Trash2Icon } from "lucide-react";
import Link from "next/link";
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
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  assigneeName,
  changedFiles,
  excerpt,
  formatTokens,
  historyNewestFirst,
  isItemActive,
  pathOfWorkItem,
  planChange,
  readStop,
  stringList,
  waitOf,
  workAttempts,
  workPoints,
} from "@/core/work-board/board";
import {
  useDeleteWorkItem,
  useUpdateWorkItem,
  useWorkItem,
} from "@/core/work-board/hooks";
import type {
  WorkHistoryEntry,
  WorkItem,
  WorkItemDetail,
  WorkItemUpdatePayload,
} from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { WorkItemActions, WorkPartTake } from "./work-item-actions";
import { decisionTitle, WorkAttemptList } from "./work-item-attempts";
import { AssigneeLabel, PriorityIcon } from "./work-item-card";
import { WorkItemEditDialog } from "./work-item-edit-dialog";
import { WorkPartList } from "./work-item-parts";
import {
  WorkBlockedReason,
  WorkPointList,
  WorkStopText,
} from "./work-item-reason";
import { WorkItemDelivery, WorkItemResult } from "./work-item-result";
import {
  errorDescription,
  SessionLink,
  verdictLabel,
  WorkStateBadge,
} from "./work-item-state";
import { ModelSelect } from "./work-pickers";

function historyTitle(
  entry: WorkHistoryEntry,
  names: WorkLookups["agentNames"],
  t: Translations,
): string {
  const h = t.workBoard.history;
  const round = typeof entry.round === "number" ? entry.round : 1;
  switch (entry.kind) {
    case "started":
      return entry.resume ? h.resumed : h.started;
    case "work":
      return h.work(round);
    case "review":
      return h.review(round);
    case "done":
      return h.done;
    case "blocked":
      return h.blocked;
    case "planned":
      return h.planned(
        Array.isArray(entry.subtasks) ? entry.subtasks.length : 0,
      );
    case "plan_rejected":
      return h.planRejected(
        typeof entry.attempt === "number" ? entry.attempt : 1,
      );
    case "replanned":
      if (planChange(entry)) {
        return h.planChanged(typeof entry.key === "string" ? entry.key : "");
      }
      return h.replanned(
        typeof entry.key === "string" ? entry.key : "",
        Array.isArray(entry.subtasks) ? entry.subtasks.length : 0,
      );
    case "needs_user":
      return h.needsUser;
    case "merged":
      return h.merged(typeof entry.key === "string" ? entry.key : "");
    case "merge_conflict":
      return h.mergeConflict;
    case "combined_review":
      return h.combinedReview;
    case "stopped":
      return h.stopped;
    case "interrupted":
      return h.interrupted;
    case "proposed":
      return h.proposed;
    case "approved":
      return h.userApproved;
    case "ready":
      return h.ready;
    case "accepted":
      return entry.by_itself ? h.acceptedByItself : h.accepted;
    case "declined":
      return h.declined;
    case "feedback":
      return h.feedback;
    default:
      return decisionTitle(entry, names, t) ?? h.unknown(String(entry.kind));
  }
}

function decisionLabel(decision: string | null | undefined, t: Translations) {
  const h = t.workBoard.history;
  if (decision === "APPROVE") return h.approved;
  if (decision === "CHANGES") return h.changesRequested;
  return h.noDecision;
}

function HistoryEntryView({
  entry,
  lookups,
}: {
  entry: WorkHistoryEntry;
  lookups: WorkLookups;
}) {
  const { t, locale } = useI18n();
  const h = t.workBoard.history;
  const isReview = entry.kind === "review" || entry.kind === "combined_review";
  const agent =
    typeof entry.agent === "string"
      ? (lookups.agentNames.get(entry.agent) ?? entry.agent)
      : null;
  const files = entry.kind === "merged" ? [] : changedFiles(entry);
  const meta: string[] = [];
  if (agent && (entry.kind === "work" || isReview)) {
    meta.push(h.by(agent));
  }
  if (entry.kind === "work") {
    if (entry.status) meta.push(h.runStatus(entry.status));
    if (entry.verdict) meta.push(h.verdict(verdictLabel(entry.verdict, t)));
  }
  if (files.length > 0) meta.push(h.changedFiles(files.length));
  if (entry.kind === "accepted" && entry.delivered) {
    meta.push(h.delivered(stringList(entry.files).length));
  }
  const aside = stringList(entry.aside);
  if (aside.length > 0) meta.push(h.aside(aside.join(", ")));
  if (entry.kind === "merged" && Array.isArray(entry.files)) {
    meta.push(h.changedFiles(entry.files.length));
  }
  if (entry.kind === "merge_conflict" && Array.isArray(entry.files)) {
    meta.push(entry.files.map(String).join(", "));
  }
  if (typeof entry.total_tokens === "number") {
    const card = t.workBoard.card;
    meta.push(
      entry.model ?? card.unknownModel,
      card.tokens(formatTokens(entry.total_tokens, locale)),
    );
  }
  const plan = entry.kind === "replanned" ? planChange(entry) : null;
  if (plan && plan.added.length > 0) {
    meta.push(h.planAdded(plan.added.join(", ")));
  }
  if (plan && plan.kept.length > 0) {
    meta.push(h.planKept(plan.kept.join(", ")));
  }
  const stop = entry.kind === "blocked" ? readStop(entry.stop) : null;
  const points =
    isReview || entry.kind === "taken" ? workPoints(entry.points) : [];
  const refused = Array.isArray(entry.refused_tools)
    ? entry.refused_tools.map(String).join(", ")
    : "";
  const text =
    entry.kind === "work"
      ? entry.reply
      : isReview || entry.kind === "merge_conflict" || entry.kind === "feedback"
        ? points.length > 0
          ? null
          : entry.notes
        : // A stop has words of its own, and the part of a changed plan too.
          (entry.kind === "blocked" && !stop) ||
            (entry.kind === "replanned" && !plan) ||
            entry.kind === "continued" ||
            entry.kind === "replaced"
          ? entry.reason
          : entry.kind === "plan_rejected"
            ? entry.error
            : entry.kind === "needs_user"
              ? entry.question
              : null;
  const textLabel = entry.kind === "work" ? h.reply : isReview ? h.notes : null;
  return (
    <li className="relative flex flex-col gap-1 border-l pb-4 pl-4 last:pb-0">
      <span
        aria-hidden
        className="bg-border absolute top-1.5 -left-[5px] size-2.5 rounded-full"
      />
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-sm font-medium">
          {historyTitle(entry, lookups.agentNames, t)}
        </span>
        {isReview && (
          <span
            className={
              entry.decision === "APPROVE"
                ? "text-foreground text-xs font-medium"
                : "text-muted-foreground text-xs font-medium"
            }
          >
            {decisionLabel(entry.decision, t)}
          </span>
        )}
        <span className="text-muted-foreground text-xs">
          {formatTimeAgo(entry.at, locale)}
        </span>
      </div>
      {meta.length > 0 && (
        <p className="text-muted-foreground text-xs break-words">
          {meta.join(" · ")}
        </p>
      )}
      {refused && (
        <p className="text-foreground text-xs break-words">
          {h.refusedTools(refused)}
        </p>
      )}
      {plan?.dropped.map(({ key, reason }) => (
        <p
          key={key}
          className="text-muted-foreground text-xs break-words whitespace-pre-wrap"
        >
          {h.planDropped(key, excerpt(reason, 400))}
        </p>
      ))}
      {stop && (
        <div className="text-muted-foreground text-xs">
          <WorkStopText stop={stop} lookups={lookups} withPoints={false} />
        </div>
      )}
      {points.length > 0 && (
        <WorkPointList points={points} className="text-xs" />
      )}
      {text && (
        <p className="text-muted-foreground text-xs break-words whitespace-pre-wrap">
          {textLabel && (
            <span className="text-foreground font-medium">{textLabel}: </span>
          )}
          {excerpt(text, 400)}
        </p>
      )}
      {typeof entry.thread_id === "string" && entry.thread_id && (
        <SessionLink
          threadId={entry.thread_id}
          label={t.workBoard.sheet.openThread}
        />
      )}
    </li>
  );
}

function DetailRow({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-2 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  );
}

function DeleteItemDialog({
  item,
  open,
  onOpenChange,
  onDeleted,
}: {
  item: WorkItem;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted: () => void;
}) {
  const { t } = useI18n();
  const s = t.workBoard.sheet;
  const remove = useDeleteWorkItem();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{s.deleteTitle(item.key)}</DialogTitle>
          <DialogDescription>{s.deleteBody}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={remove.isPending}
          >
            {t.common.cancel}
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutate(item.id, {
                onSuccess: () => {
                  toast.success(s.deleted);
                  onOpenChange(false);
                  onDeleted();
                },
                onError: (error) =>
                  toast.error(s.deleteFailed, {
                    description: errorDescription(error),
                  }),
              })
            }
          >
            {remove.isPending ? s.deleting : s.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** The callout of a blocked item: what the user decides on, or why it stopped. */
function WaitNotice({
  item,
  lookups,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const p = t.workBoard.proposal;
  const wait = waitOf(item);
  if (!wait) return null;
  return (
    <div
      role="status"
      className="border-run-attention/50 flex flex-col gap-2 rounded-lg border p-3 text-sm"
    >
      <p className="font-medium">{t.workBoard.waits[wait]}</p>
      {wait === "approval" && (
        <p className="text-muted-foreground">
          {p.approvalNote} {item.acceptance ? p.acceptanceOn : p.acceptanceOff}
        </p>
      )}
      {wait === "acceptance" && (
        <WorkItemResult item={item} lookups={lookups} />
      )}
      {(wait === "user" || wait === "subtask") && (
        <WorkBlockedReason item={item} lookups={lookups} />
      )}
    </div>
  );
}

function ItemDetail({
  item,
  lookups,
  onClose,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
  onClose: () => void;
}) {
  const { t, locale } = useI18n();
  const s = t.workBoard.sheet;
  const update = useUpdateWorkItem();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const modelId = useId();
  const active = isItemActive(item);
  const closed = item.status === "done" || item.status === "cancelled";
  const reviewer = item.reviewer_agent
    ? (lookups.agentNames.get(item.reviewer_agent) ?? item.reviewer_agent)
    : null;
  const project = item.project_id
    ? (lookups.projectNames.get(item.project_id) ?? item.project_id)
    : null;
  const history = historyNewestFirst(item.history);
  const change = (payload: WorkItemUpdatePayload) =>
    update.mutate(
      { itemId: item.id, payload },
      {
        onError: (error) =>
          toast.error(s.updateFailed, { description: errorDescription(error) }),
      },
    );

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 pb-6">
      <WaitNotice item={item} lookups={lookups} />
      {item.parent_id ? (
        <>
          <WorkPartTake part={item} />
          <p className="text-sm">
            {/* A subtask is started, answered and accepted with its item. */}
            <Link
              href={pathOfWorkItem(item.parent_id)}
              className="font-medium underline-offset-2 hover:underline"
            >
              {s.openParent}
            </Link>
          </p>
        </>
      ) : (
        <WorkItemActions
          key={item.id}
          item={item}
          onEdit={() => setEditOpen(true)}
          trailing={
            <Button
              variant="ghost"
              size="sm"
              className="ml-auto"
              disabled={active}
              title={active ? s.stopBeforeDelete : undefined}
              onClick={() => setDeleteOpen(true)}
            >
              <Trash2Icon />
              {s.delete}
            </Button>
          }
        />
      )}

      {item.status === "done" && (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium">{t.workBoard.result.title}</h3>
          <WorkItemDelivery item={item} />
        </section>
      )}

      <dl className="flex flex-col gap-2">
        <DetailRow label={s.status}>
          <WorkStateBadge item={item} />
        </DetailRow>
        <DetailRow label={s.priority}>
          <span className="inline-flex items-center gap-1.5">
            <PriorityIcon priority={item.priority} />
            {t.workBoard.priorities[item.priority]}
          </span>
        </DetailRow>
        <DetailRow label={s.assignee}>
          <AssigneeLabel
            item={item}
            name={assigneeName(item, lookups.agentNames, lookups.teamNames)}
          />
        </DetailRow>
        <DetailRow label={s.reviewer}>{reviewer ?? s.noReviewer}</DetailRow>
        <DetailRow label={s.model}>
          <ModelSelect
            id={modelId}
            value={item.model_name}
            onChange={(model_name) => change({ model_name })}
            models={lookups.models}
            defaultLabel={
              item.parent_id
                ? t.workBoard.dialog.modelInherit
                : t.workBoard.dialog.modelDefault
            }
            disabled={active || closed || update.isPending}
            ariaLabel={s.model}
          />
        </DetailRow>
        {!item.parent_id && (
          <DetailRow label={s.acceptance}>
            <Switch
              checked={item.acceptance}
              onCheckedChange={(acceptance) => change({ acceptance })}
              // The result is already waiting, or there is none to wait for.
              disabled={
                active ||
                closed ||
                waitOf(item) === "acceptance" ||
                update.isPending
              }
              aria-label={s.acceptance}
            />
          </DetailRow>
        )}
        {project && <DetailRow label={s.project}>{project}</DetailRow>}
        {item.usage && item.usage.models.length > 0 && (
          <DetailRow label={s.usage}>
            <ul className="flex flex-col gap-0.5">
              {item.usage.models.map((entry) => (
                <li
                  key={entry.model ?? ""}
                  className="font-mono text-xs leading-5 break-words tabular-nums"
                >
                  {s.usageRow(
                    entry.model ?? t.workBoard.card.unknownModel,
                    entry.total_tokens.toLocaleString(locale),
                    entry.runs,
                  )}
                </li>
              ))}
            </ul>
          </DetailRow>
        )}
        {item.home_thread_id && (
          <DetailRow label={s.homeThread}>
            <SessionLink threadId={item.home_thread_id} label={s.openThread} />
          </DetailRow>
        )}
        {item.source_thread_id && (
          <DetailRow label={s.sourceThread}>
            <SessionLink threadId={item.source_thread_id} label={s.openChat} />
          </DetailRow>
        )}
      </dl>

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">{s.description}</h3>
        <p className="text-muted-foreground text-sm break-words whitespace-pre-wrap">
          {item.description.trim() || s.noDescription}
        </p>
      </section>

      {(item.assignee_kind === "team" || item.subtasks.length > 0) && (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium">{s.subtasks}</h3>
          {item.subtasks.length === 0 ? (
            <p className="text-muted-foreground text-sm">{s.noSubtasks}</p>
          ) : (
            <div className="rounded-lg border">
              <WorkPartList
                item={item}
                parts={item.subtasks}
                lookups={lookups}
              />
            </div>
          )}
        </section>
      )}

      {workAttempts(item.history).length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium">{t.workBoard.attempts.title}</h3>
          <WorkAttemptList item={item} lookups={lookups} />
        </section>
      )}

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">{s.history}</h3>
        {history.length === 0 ? (
          <p className="text-muted-foreground text-sm">{s.noHistory}</p>
        ) : (
          <ol className="ml-1 flex flex-col">
            {history.map((entry, index) => (
              <HistoryEntryView
                key={`${entry.at}-${entry.kind}-${index}`}
                entry={entry}
                lookups={lookups}
              />
            ))}
          </ol>
        )}
      </section>

      <WorkItemEditDialog
        item={item}
        lookups={lookups}
        open={editOpen}
        onOpenChange={setEditOpen}
      />
      <DeleteItemDialog
        item={item}
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        onDeleted={onClose}
      />
    </div>
  );
}

/** The side sheet of one item; it reads the item with its subtasks. */
export function WorkItemSheet({
  itemId,
  onOpenChange,
  lookups,
}: {
  itemId: string | null;
  onOpenChange: (open: boolean) => void;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const s = t.workBoard.sheet;
  const query = useWorkItem(itemId);
  const item = query.data?.id === itemId ? query.data : null;
  return (
    <Sheet open={itemId !== null} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="w-full gap-0 sm:max-w-xl"
        data-testid="work-item-sheet"
      >
        <SheetHeader className="pr-10">
          <SheetDescription className="font-mono text-xs">
            {item?.key ?? "\u00a0"}
          </SheetDescription>
          <SheetTitle className="break-words">
            {item?.title ?? (query.isError ? s.notFound : s.loading)}
          </SheetTitle>
        </SheetHeader>
        {item ? (
          <ItemDetail
            item={item}
            lookups={lookups}
            onClose={() => onOpenChange(false)}
          />
        ) : query.isError ? (
          <p role="alert" className="text-muted-foreground px-4 text-sm">
            {errorDescription(query.error) ?? s.notFound}
          </p>
        ) : (
          <div className="flex flex-col gap-3 px-4">
            <Skeleton className="h-8 w-32" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
