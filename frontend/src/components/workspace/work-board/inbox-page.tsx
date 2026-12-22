"use client";

import {
  FlaskConicalIcon,
  MessageCircleQuestionIcon,
  SquareKanbanIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { pathOfExperiment } from "@/core/harness-search/experiment";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";
import { sortInboxEntries } from "@/core/work-board/board";
import { useWorkInbox } from "@/core/work-board/hooks";
import type { InboxEntry, InboxEntryKind } from "@/core/work-board/types";

import { WorkPageFrame } from "./work-page-frame";

const KIND_ICONS: Record<InboxEntryKind, LucideIcon> = {
  work_item: SquareKanbanIcon,
  thread: MessageCircleQuestionIcon,
  harness_result: FlaskConicalIcon,
};

/** Thread and result reasons are codes; a work item's reason is the board's own text. */
function reasonText(entry: InboxEntry, t: Translations): string | null {
  const inbox = t.workBoard.inbox;
  if (entry.reason === "waiting_for_input") return inbox.waitingForInput;
  if (entry.reason === "approval") return inbox.approval;
  if (entry.reason === "review_result") return inbox.reviewResult;
  return entry.reason;
}

function InboxRow({ entry }: { entry: InboxEntry }) {
  const { t, locale } = useI18n();
  const inbox = t.workBoard.inbox;
  const Icon = KIND_ICONS[entry.kind] ?? SquareKanbanIcon;
  const reason = reasonText(entry, t);
  return (
    <li className="flex min-w-0 items-start gap-3 px-4 py-3">
      <span className="bg-muted flex size-8 shrink-0 items-center justify-center rounded-full">
        <Icon aria-hidden className="text-muted-foreground size-4" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
          <span className="text-muted-foreground text-xs">
            {inbox.kinds[entry.kind] ?? entry.kind}
          </span>
          {entry.key && (
            <span className="text-muted-foreground font-mono text-xs">
              {entry.key}
            </span>
          )}
          {entry.updated_at && (
            <span className="text-muted-foreground text-xs">
              {formatTimeAgo(entry.updated_at, locale)}
            </span>
          )}
          {entry.waiting_on === "user" && (
            <span className="border-destructive/40 text-destructive rounded-full border px-2 text-xs font-medium">
              {inbox.waitingForYou}
            </span>
          )}
        </div>
        <p className="truncate text-sm font-medium">{entry.title}</p>
        {reason && (
          <p className="text-muted-foreground line-clamp-3 text-sm break-words whitespace-pre-wrap">
            {reason}
          </p>
        )}
      </div>
      {entry.kind === "work_item" && (
        <Button asChild variant="outline" size="sm" className="shrink-0">
          <Link href={`/workspace/work?item=${encodeURIComponent(entry.id)}`}>
            {inbox.openItem}
          </Link>
        </Button>
      )}
      {entry.kind === "harness_result" && (
        <Button asChild variant="outline" size="sm" className="shrink-0">
          <Link href={pathOfExperiment(entry.id)}>{inbox.openResult}</Link>
        </Button>
      )}
      {entry.kind !== "harness_result" && entry.thread_id && (
        <Button asChild variant="outline" size="sm" className="shrink-0">
          <Link href={pathOfThread(entry.thread_id)}>{inbox.openThread}</Link>
        </Button>
      )}
    </li>
  );
}

function InboxContent() {
  const { t } = useI18n();
  const inbox = t.workBoard.inbox;
  const query = useWorkInbox();
  const entries = useMemo(
    () => sortInboxEntries(query.data?.entries ?? []),
    [query.data],
  );

  if (query.isError) {
    return (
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
  }
  if (query.isPending) {
    return <Skeleton className="h-48 w-full" />;
  }
  if (entries.length === 0) {
    return (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{inbox.emptyTitle}</EmptyTitle>
          <EmptyDescription>{inbox.emptyDescription}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }
  return (
    <ul
      className="divide-y rounded-lg border"
      data-testid="work-inbox"
      aria-label={t.sidebar.inbox}
    >
      {entries.map((entry) => (
        <InboxRow key={`${entry.kind}:${entry.id}`} entry={entry} />
      ))}
    </ul>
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
