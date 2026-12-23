"use client";

import { SquareKanbanIcon } from "lucide-react";
import { createContext, useContext, useMemo, type ReactNode } from "react";

import { useAuth } from "@/core/auth/AuthProvider";
import { hasPermission, PERMISSIONS } from "@/core/auth/permissions";
import { useWorkBoardFeature } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";
import { isStaticWebsiteOnly } from "@/core/static-mode";
import { threadsWithWaitingWork } from "@/core/work-board/board";
import { useWorkInbox } from "@/core/work-board/hooks";

interface WorkInboxStatus {
  /** Entries of the inbox; 0 while the board is off or unreadable. */
  count: number;
  /** The chats whose work waits for the user. */
  waitingThreads: ReadonlySet<string>;
}

const NOTHING: WorkInboxStatus = { count: 0, waitingThreads: new Set() };
const WorkInboxContext = createContext(NOTHING);

/**
 * One poll for the whole sidebar. A query in every chat row would start a
 * timer per row.
 */
export function WorkInboxProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const board = useWorkBoardFeature();
  const enabled =
    board.enabled &&
    !!user &&
    hasPermission(user, PERMISSIONS.RUNS_READ) &&
    !isStaticWebsiteOnly();
  const { data } = useWorkInbox({ enabled, poll: true });
  const status = useMemo(
    () =>
      enabled && data
        ? {
            count: data.entries.length,
            waitingThreads: new Set(threadsWithWaitingWork(data.entries)),
          }
        : NOTHING,
    [data, enabled],
  );
  return (
    <WorkInboxContext.Provider value={status}>
      {children}
    </WorkInboxContext.Provider>
  );
}

export function useWorkInboxStatus(): WorkInboxStatus {
  return useContext(WorkInboxContext);
}

/** The count on the Inbox menu entry; a dot where the rail has no room. */
export function WorkInboxCount() {
  const { t } = useI18n();
  const { count } = useWorkInboxStatus();
  if (count === 0) return null;
  return (
    <>
      <span
        aria-hidden
        className="bg-run-attention absolute top-1 right-1 hidden size-2 rounded-full group-data-[collapsible=icon]:block"
      />
      <span
        data-testid="work-inbox-count"
        className="bg-secondary text-foreground ml-auto inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full px-1.5 text-xs font-medium tabular-nums group-data-[collapsible=icon]:hidden"
      >
        <span aria-hidden>{count > 99 ? "99+" : count}</span>
        <span className="sr-only">{t.workBoard.inbox.count(count)}</span>
      </span>
    </>
  );
}

/** On a sidebar chat whose work waits for the user. */
export function WorkWaitingMarker() {
  const { t } = useI18n();
  const label = t.workBoard.inbox.chatWaits;
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      data-testid="work-waiting-marker"
      className="inline-grid size-4 shrink-0 place-items-center"
    >
      <SquareKanbanIcon aria-hidden className="text-run-attention size-3.5" />
    </span>
  );
}
