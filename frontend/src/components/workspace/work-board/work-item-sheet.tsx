"use client";

import {
  ExternalLinkIcon,
  Loader2Icon,
  PlayIcon,
  SquareIcon,
  Trash2Icon,
} from "lucide-react";
import Link from "next/link";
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
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  assigneeName,
  canStart,
  canStop,
  changedFiles,
  excerpt,
  formatTokens,
  historyNewestFirst,
  isItemActive,
  isWaitingForUser,
} from "@/core/work-board/board";
import {
  useDeleteWorkItem,
  useStartWorkItem,
  useStopWorkItem,
  useWorkItem,
} from "@/core/work-board/hooks";
import type {
  WorkHistoryEntry,
  WorkItem,
  WorkItemDetail,
} from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { AssigneeLabel, PriorityIcon, UsageLabel } from "./work-item-card";

function errorDescription(error: unknown): string | undefined {
  return error instanceof Error ? error.message : undefined;
}

function ThreadLink({ threadId, label }: { threadId: string; label: string }) {
  return (
    <Link
      href={pathOfThread(threadId)}
      className="text-foreground inline-flex items-center gap-1 text-xs underline-offset-2 hover:underline"
    >
      <ExternalLinkIcon aria-hidden className="size-3.5" />
      {label}
    </Link>
  );
}

function historyTitle(entry: WorkHistoryEntry, t: Translations): string {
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
      return h.replanned(
        typeof entry.key === "string" ? entry.key : "",
        Array.isArray(entry.subtasks) ? entry.subtasks.length : 0,
      );
    case "needs_user":
      return h.needsUser;
    case "replaced":
      return h.replaced;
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
    default:
      return h.unknown(String(entry.kind));
  }
}

/** Keys of the unfinished siblings a subtask waits for, or "". */
function waitsFor(child: WorkItem, siblings: readonly WorkItem[]): string {
  const ids = Array.isArray(child.depends_on) ? child.depends_on : [];
  return siblings
    .filter((item) => ids.includes(item.id) && item.status !== "done")
    .map((item) => item.key)
    .join(", ");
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
    if (entry.verdict) meta.push(h.verdict(entry.verdict));
  }
  if (entry.kind === "work" || entry.kind === "done") {
    if (files.length > 0) meta.push(h.changedFiles(files.length));
  }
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
  const refused = Array.isArray(entry.refused_tools)
    ? entry.refused_tools.map(String).join(", ")
    : "";
  const text =
    entry.kind === "work"
      ? entry.reply
      : isReview || entry.kind === "merge_conflict"
        ? entry.notes
        : entry.kind === "blocked" || entry.kind === "replanned"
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
        <span className="text-sm font-medium">{historyTitle(entry, t)}</span>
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
        <p className="text-muted-foreground text-xs">{meta.join(" · ")}</p>
      )}
      {refused && (
        <p className="text-foreground text-xs break-words">
          {h.refusedTools(refused)}
        </p>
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
        <ThreadLink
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
  const start = useStartWorkItem();
  const stop = useStopWorkItem();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const startable = canStart(item);
  const stoppable = canStop(item);
  const needsAssignee =
    !item.parent_id &&
    !isItemActive(item) &&
    ["backlog", "todo", "blocked"].includes(item.status) &&
    !startable;
  const reviewer = item.reviewer_agent
    ? (lookups.agentNames.get(item.reviewer_agent) ?? item.reviewer_agent)
    : null;
  const project = item.project_id
    ? (lookups.projectNames.get(item.project_id) ?? item.project_id)
    : null;
  const history = historyNewestFirst(item.history);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 pb-6">
      <div className="flex flex-wrap items-center gap-2">
        {stoppable ? (
          <Button
            variant="outline"
            size="sm"
            disabled={stop.isPending}
            onClick={() =>
              stop.mutate(item.id, {
                onSuccess: () => toast.success(s.stopped),
                onError: (error) =>
                  toast.error(s.stopFailed, {
                    description: errorDescription(error),
                  }),
              })
            }
          >
            {stop.isPending ? (
              <Loader2Icon className="motion-safe:animate-spin" />
            ) : (
              <SquareIcon />
            )}
            {stop.isPending ? s.stopping : s.stop}
          </Button>
        ) : (
          !item.parent_id && (
            <Button
              size="sm"
              disabled={!startable || start.isPending}
              onClick={() =>
                start.mutate(item.id, {
                  onSuccess: () => toast.success(s.started),
                  onError: (error) =>
                    toast.error(s.startFailed, {
                      description: errorDescription(error),
                    }),
                })
              }
            >
              {start.isPending ? (
                <Loader2Icon className="motion-safe:animate-spin" />
              ) : (
                <PlayIcon />
              )}
              {start.isPending
                ? s.starting
                : item.status === "blocked"
                  ? s.resume
                  : s.start}
            </Button>
          )
        )}
        {!item.parent_id && (
          <Button
            variant="ghost"
            size="sm"
            className="ml-auto"
            disabled={isItemActive(item)}
            title={isItemActive(item) ? s.stopBeforeDelete : undefined}
            onClick={() => setDeleteOpen(true)}
          >
            <Trash2Icon />
            {s.delete}
          </Button>
        )}
      </div>
      {needsAssignee && (
        <p className="text-muted-foreground text-xs">{s.startNeedsAssignee}</p>
      )}

      {item.status === "blocked" && (
        <div
          role="status"
          className="border-destructive/40 flex flex-col gap-1 rounded-lg border p-3"
        >
          <p className="text-destructive text-sm font-medium">
            {s.blockedReason}
          </p>
          {item.blocked_reason && (
            <p className="text-sm break-words whitespace-pre-wrap">
              {item.blocked_reason}
            </p>
          )}
          {isWaitingForUser(item) && (
            <p className="text-muted-foreground text-xs">{s.waitingForYou}</p>
          )}
        </div>
      )}

      <dl className="flex flex-col gap-2">
        <DetailRow label={s.status}>
          {t.workBoard.columns[item.status]}
        </DetailRow>
        {item.phase && <DetailRow label={s.phase}>{item.phase}</DetailRow>}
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
            <ThreadLink threadId={item.home_thread_id} label={s.openThread} />
          </DetailRow>
        )}
        {item.source_thread_id && (
          <DetailRow label={s.sourceThread}>
            <ThreadLink threadId={item.source_thread_id} label={s.openThread} />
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
            <ul className="flex flex-col divide-y rounded-lg border">
              {item.subtasks.map((child) => (
                <li
                  key={child.id}
                  className="flex min-w-0 flex-col gap-0.5 px-3 py-2"
                >
                  <div className="flex min-w-0 items-center gap-2 text-sm">
                    <span className="text-muted-foreground font-mono text-xs">
                      {child.key}
                    </span>
                    <span className="min-w-0 flex-1 truncate">
                      {child.title}
                    </span>
                    <span className="text-muted-foreground shrink-0 text-xs">
                      {t.workBoard.columns[child.status]}
                    </span>
                  </div>
                  <div className="text-muted-foreground flex flex-wrap gap-x-3 text-xs">
                    <AssigneeLabel
                      item={child}
                      name={assigneeName(
                        child,
                        lookups.agentNames,
                        lookups.teamNames,
                      )}
                    />
                    {child.phase && <span>{child.phase}</span>}
                    {child.status !== "done" &&
                      waitsFor(child, item.subtasks) && (
                        <span>
                          {t.workBoard.history.after(
                            waitsFor(child, item.subtasks),
                          )}
                        </span>
                      )}
                    <UsageLabel usage={child.usage} />
                    {/* A subtask's question is answered in its own thread. */}
                    {child.home_thread_id && (
                      <ThreadLink
                        threadId={child.home_thread_id}
                        label={s.openThread}
                      />
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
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
