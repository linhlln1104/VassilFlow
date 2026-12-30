"use client";

import {
  BanIcon,
  EllipsisVerticalIcon,
  EyeOffIcon,
  FlaskConicalIcon,
  MessageCircleQuestionIcon,
  MessageSquareIcon,
  PlayIcon,
  SendIcon,
  SquareKanbanIcon,
  Trash2Icon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Textarea } from "@/components/ui/textarea";
import { pathOfExperiment, shortTask } from "@/core/harness-search/experiment";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  assigneeName,
  canCancel,
  inboxWait,
  itemActions,
  pathOfInboxItem,
  readStop,
  subtaskProgress,
} from "@/core/work-board/board";
import {
  useHideInboxChat,
  useRedoWorkItem,
  useStartWorkItem,
} from "@/core/work-board/hooks";
import type {
  InboxEntry,
  InboxEntryKind,
  WorkItem,
} from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import type { WorkLookups } from "./use-work-lookups";
import { MAX_NOTES, unsentNotes } from "./work-item-actions";
import { stopSummary } from "./work-item-reason";
import { errorDescription } from "./work-item-state";

const KIND_ICONS: Record<InboxEntryKind, LucideIcon> = {
  work_item: SquareKanbanIcon,
  thread: MessageCircleQuestionIcon,
  harness_result: FlaskConicalIcon,
};

/** Thread and result reasons are codes; a work item has a stop, or else the board's own text. */
function reasonText(
  entry: InboxEntry,
  names: WorkLookups["agentNames"],
  t: Translations,
): string | null {
  const inbox = t.workBoard.inbox;
  if (entry.kind === "work_item") {
    const stop = readStop(entry.stop);
    return stop ? stopSummary(stop, names, t) : entry.reason;
  }
  if (entry.reason === "waiting_for_input") return inbox.waitingForInput;
  if (entry.reason === "approval") return inbox.approval;
  if (entry.reason === "review_result") return inbox.reviewResult;
  return entry.reason;
}

/** The answer to a stopped item, sent from its row. */
function InboxAnswer({ item, asks }: { item: WorkItem; asks: boolean }) {
  const { t } = useI18n();
  const a = t.workBoard.actions;
  const redo = useRedoWorkItem();
  const start = useStartWorkItem();
  const id = useId();
  const [text, setText] = useState(() => unsentNotes.get(item.id) ?? "");
  const busy = redo.isPending || start.isPending;
  const change = (value: string) => {
    setText(value);
    if (value) unsentNotes.set(item.id, value);
    else unsentNotes.delete(item.id);
  };
  // Awaited, because the row can be gone before the callbacks of `mutate` run.
  const run = async (
    work: Promise<unknown>,
    done: string,
    failed: string,
    then?: () => void,
  ) => {
    try {
      await work;
      then?.();
      toast.success(done);
    } catch (error) {
      toast.error(failed, { description: errorDescription(error) });
    }
  };
  return (
    <form
      className="relative mt-1 flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (busy || !text.trim()) return;
        void run(
          redo.mutateAsync({ itemId: item.id, notes: text.trim() }),
          a.redoStarted,
          a.redoFailed,
          () => change(""),
        );
      }}
    >
      <label htmlFor={id} className="sr-only">
        {a.answerLabel}
      </label>
      <Textarea
        id={id}
        value={text}
        rows={2}
        maxLength={MAX_NOTES}
        placeholder={a.answerPlaceholder}
        className="min-h-0"
        onChange={(event) => change(event.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          size="sm"
          variant="outline"
          disabled={busy || !text.trim()}
        >
          <SendIcon />
          {redo.isPending ? a.sending : a.sendAnswer}
        </Button>
        {/* A question needs words; after an error it can simply go on. */}
        {!asks && itemActions(item).start && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() =>
              void run(
                start.mutateAsync({ itemId: item.id }),
                t.workBoard.sheet.started,
                t.workBoard.sheet.startFailed,
              )
            }
          >
            <PlayIcon />
            {t.workBoard.sheet.resume}
          </Button>
        )}
      </div>
    </form>
  );
}

function useHideChat(entry: InboxEntry) {
  const { t } = useI18n();
  const inbox = t.workBoard.inbox;
  const hide = useHideInboxChat();
  const threadId = entry.thread_id;
  const runId = entry.run_id;
  if (entry.kind !== "thread" || !threadId || !runId) return null;
  const failed = (error: unknown) =>
    toast.error(inbox.hideFailed, { description: errorDescription(error) });
  const change = (hidden: string | null) =>
    hide.mutateAsync({ threadId, runId: hidden });
  // As above: the row leaves the list when its question is hidden.
  return () =>
    void change(runId).then(
      () =>
        toast.success(inbox.hidden, {
          action: {
            label: inbox.undo,
            onClick: () => void change(null).catch(failed),
          },
        }),
      failed,
    );
}

export interface InboxRowProps {
  entry: InboxEntry;
  /** The entry's item on the board; missing while the board loads. */
  item: WorkItem | undefined;
  items: readonly WorkItem[];
  lookups: Pick<WorkLookups, "agentNames" | "teamNames">;
  /** Its sheet is open and has the same answer box. */
  open: boolean;
  onCancel: (item: WorkItem) => void;
  onDelete: (item: WorkItem) => void;
}

/**
 * One thing that waits for the user. The title is a link that covers the row;
 * everything else to click lies above it.
 */
export function InboxRow({
  entry,
  item,
  items,
  lookups,
  open,
  onCancel,
  onDelete,
}: InboxRowProps) {
  const { t, locale } = useI18n();
  const inbox = t.workBoard.inbox;
  const card = t.workBoard.card;
  const Icon = KIND_ICONS[entry.kind] ?? SquareKanbanIcon;
  const hideChat = useHideChat(entry);
  const wait = inboxWait(entry);
  const reason = reasonText(entry, lookups.agentNames, t);
  const code = readStop(entry.stop)?.code;
  const asks = code === "asks" || code === "lead_asks";
  // An approval and a question of the chat kind are answered in the session.
  const inSession = code === "asks_in_thread" || code === "approval_open";
  const can = item ? itemActions(item) : null;
  const answerable = can?.redo === true && !can.accept && !inSession;
  const parts =
    entry.kind === "work_item" ? subtaskProgress(entry.id, items) : null;
  const href =
    entry.kind === "work_item"
      ? pathOfInboxItem(entry.id)
      : entry.kind === "harness_result"
        ? pathOfExperiment(entry.id)
        : pathOfThread(entry.thread_id ?? entry.id);
  const action = wait
    ? answerable
      ? null
      : inbox.open[wait]
    : entry.kind === "harness_result"
      ? inbox.openResult
      : inbox.openThread;
  const meta: ReactNode[] = [
    entry.key ? (
      <span key="key" className="font-mono">
        {entry.key}
      </span>
    ) : (
      (inbox.kinds[entry.kind] ?? entry.kind)
    ),
    item && assigneeName(item, lookups.agentNames, lookups.teamNames),
    parts && card.subtasks(parts.done, parts.total),
    entry.updated_at && formatTimeAgo(entry.updated_at, locale),
  ].filter(Boolean);
  const session =
    (wait === "user" || wait === "subtask") && entry.thread_id
      ? entry.thread_id
      : null;
  const hasMenu =
    hideChat !== null ||
    item !== undefined ||
    session !== null ||
    Boolean(entry.source_thread_id);

  return (
    <li className="hover:bg-muted/40 relative flex min-w-0 flex-wrap items-start gap-3 py-3 pr-12 pl-4 transition-colors sm:flex-nowrap">
      <span className="bg-muted flex size-8 shrink-0 items-center justify-center rounded-full">
        <Icon aria-hidden className="text-muted-foreground size-4" />
      </span>
      {/* On a phone the text takes the whole line and the button the next one. */}
      <div className="flex min-w-0 flex-1 flex-col gap-1 max-sm:basis-[calc(100%-2.75rem)]">
        <Link
          href={href}
          scroll={false}
          className="focus-visible:after:ring-ring/50 text-sm font-medium break-words outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:ring-[3px]"
        >
          {entry.kind === "harness_result"
            ? shortTask(entry.title)
            : entry.title}
        </Link>
        <p className="text-muted-foreground flex min-w-0 flex-wrap gap-x-1.5 text-xs">
          {meta.map((part, index) => (
            <span key={index} className="min-w-0 break-words">
              {index > 0 && <span aria-hidden>· </span>}
              {part}
            </span>
          ))}
        </p>
        {reason && (
          <p
            className={cn(
              "text-sm break-words whitespace-pre-wrap",
              asks ? "max-h-60 overflow-y-auto" : "line-clamp-3",
              !asks && "text-muted-foreground",
              // Long questions scroll, so they have to lie above the link.
              asks && "relative",
            )}
          >
            {reason}
          </p>
        )}
        {answerable && item && !open && <InboxAnswer item={item} asks={asks} />}
      </div>
      {action && (
        <Button
          asChild
          variant="outline"
          size="sm"
          className="relative max-sm:ml-11"
        >
          <Link
            href={inSession && session ? pathOfThread(session) : href}
            scroll={false}
          >
            {inSession && session ? inbox.openSession : action}
          </Link>
        </Button>
      )}
      {hasMenu && (
        // Not modal: see the card menu of the board.
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label={card.menu(entry.key ?? entry.title)}
              className="text-muted-foreground absolute top-3 right-3 size-8"
            >
              <EllipsisVerticalIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {entry.source_thread_id && (
              <DropdownMenuItem asChild>
                <Link href={pathOfThread(entry.source_thread_id)}>
                  <MessageSquareIcon />
                  {inbox.openThread}
                </Link>
              </DropdownMenuItem>
            )}
            {/* The agent's own session, where its question or error stands. */}
            {session && !inSession && (
              <DropdownMenuItem asChild>
                <Link href={pathOfThread(session)}>
                  <MessageCircleQuestionIcon />
                  {inbox.openSession}
                </Link>
              </DropdownMenuItem>
            )}
            {hideChat && (
              <DropdownMenuItem onSelect={hideChat}>
                <EyeOffIcon />
                {inbox.hide}
              </DropdownMenuItem>
            )}
            {item && canCancel(item) && (
              <DropdownMenuItem onSelect={() => onCancel(item)}>
                <BanIcon />
                {can?.decline
                  ? t.workBoard.actions.drop
                  : t.workBoard.select.cancel(1)}
              </DropdownMenuItem>
            )}
            {item && !item.parent_id && (
              <DropdownMenuItem
                variant="destructive"
                onSelect={() => onDelete(item)}
              >
                <Trash2Icon />
                {t.workBoard.sheet.delete}
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </li>
  );
}
