"use client";

import {
  ArrowUpRightIcon,
  CheckIcon,
  ClockIcon,
  SquareKanbanIcon,
} from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useWorkLookups,
  type WorkLookups,
} from "@/components/workspace/work-board/use-work-lookups";
import { WorkItemActions } from "@/components/workspace/work-board/work-item-actions";
import { WorkItemEditDialog } from "@/components/workspace/work-board/work-item-edit-dialog";
import { WorkItemLeft } from "@/components/workspace/work-board/work-item-left";
import { WorkPartList } from "@/components/workspace/work-board/work-item-parts";
import {
  WorkBlockedReason,
  WorkWaitNote,
} from "@/components/workspace/work-board/work-item-reason";
import {
  WorkItemDelivery,
  WorkItemResult,
} from "@/components/workspace/work-board/work-item-result";
import { WorkStateBadge } from "@/components/workspace/work-board/work-item-state";
import { GatewayApiError } from "@/core/api/errors";
import { useWorkBoardFeature } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";
import {
  excerpt,
  pathOfWorkItem,
  waitOf,
  ownerAdditions,
  workParts,
  workStop,
} from "@/core/work-board/board";
import { useWorkItem } from "@/core/work-board/hooks";
import type { ProposedWork } from "@/core/work-board/tool-result";
import type { WorkItemDetail } from "@/core/work-board/types";

/** One line for a proposal whose live state is elsewhere, gone or unreadable. */
function QuietLine({
  proposal,
  state,
  note,
}: {
  proposal: ProposedWork;
  state: string;
  note?: string;
}) {
  return (
    <section
      data-testid="work-proposal-card"
      data-state={state}
      className="text-muted-foreground flex w-full min-w-0 flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border px-4 py-3 text-sm"
    >
      <SquareKanbanIcon aria-hidden className="size-4 shrink-0" />
      {proposal.key && (
        <span className="font-mono text-xs">{proposal.key}</span>
      )}
      <span className="text-foreground min-w-0 break-words">
        {proposal.title}
      </span>
      {note && <span>{note}</span>}
    </section>
  );
}

function CardSection({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-2 border-t px-4 py-3 text-sm">
      {children}
    </div>
  );
}

/** The user's words from the chat that reached the running work. */
function Additions({ item }: { item: WorkItemDetail }) {
  const { t } = useI18n();
  const p = t.workBoard.proposal;
  const additions = ownerAdditions(item);
  if (additions.length === 0) return null;
  // A closed item takes nothing in any more.
  const closed = item.status === "done" || item.status === "cancelled";
  return (
    <CardSection>
      <p className="font-medium">{p.youAdded}</p>
      <ul className="flex flex-col gap-2">
        {additions.map(({ text, takenIn }, index) => (
          <li key={index} className="flex min-w-0 flex-col gap-0.5">
            <span className="break-words whitespace-pre-wrap">
              {excerpt(text, 300)}
            </span>
            {(takenIn || !closed) && (
              <span className="text-muted-foreground flex items-center gap-1.5 text-xs">
                {takenIn ? (
                  <CheckIcon className="size-3.5 shrink-0" aria-hidden />
                ) : (
                  <ClockIcon className="size-3.5 shrink-0" aria-hidden />
                )}
                {takenIn ? p.takenIn : p.waitsForStep}
              </span>
            )}
          </li>
        ))}
      </ul>
    </CardSection>
  );
}

/** What the user has to know in the present state, above the buttons. */
function StateNote({
  item,
  lookups,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const p = t.workBoard.proposal;
  const wait = waitOf(item);
  if (wait === "approval") {
    const team =
      item.assignee_kind === "team"
        ? lookups.teams.find(({ id }) => id === item.assignee)
        : undefined;
    const nameOf = (agent: string) => lookups.agentNames.get(agent) ?? agent;
    return (
      <CardSection>
        {team && (
          <p>
            {p.teamPlans(
              nameOf(team.lead_agent),
              team.members.map(({ agent }) => nameOf(agent)).join(", "),
              team.reviewer_agent ? nameOf(team.reviewer_agent) : null,
            )}
          </p>
        )}
        <p className="text-muted-foreground">
          {p.approvalNote} {item.acceptance ? p.acceptanceOn : p.acceptanceOff}
        </p>
        <WorkWaitNote item={item} approved={false} />
      </CardSection>
    );
  }
  if (wait === "items") {
    return (
      <CardSection>
        <WorkWaitNote item={item} />
      </CardSection>
    );
  }
  if (wait === "acceptance") {
    return (
      <CardSection>
        <WorkItemResult item={item} lookups={lookups} />
      </CardSection>
    );
  }
  if (wait && (item.blocked_reason || workStop(item))) {
    return (
      <CardSection>
        <WorkBlockedReason item={item} lookups={lookups} />
      </CardSection>
    );
  }
  if (item.status === "done") {
    return (
      <CardSection>
        <WorkItemDelivery item={item} />
        <WorkItemLeft item={item} />
      </CardSection>
    );
  }
  return null;
}

/**
 * The live card of a `propose_work` result. The tool's own answer paints
 * first; the item is then read from the board and polled while it runs, so
 * the card follows what happens on the board too. Buttons call the board
 * directly: a click is consent, and no model is asked.
 */
function LiveCard({
  proposal,
  onDoHere,
}: {
  proposal: ProposedWork;
  onDoHere?: (title: string) => void;
}) {
  const { t } = useI18n();
  const p = t.workBoard.proposal;
  const board = useWorkBoardFeature();
  const available = board.enabled;
  const query = useWorkItem(proposal.id, { enabled: available });
  const lookups = useWorkLookups({ enabled: available, namesOnly: true });
  const [editOpen, setEditOpen] = useState(false);
  const item = query.data;

  if (!available && !board.isLoading) {
    return <QuietLine proposal={proposal} state="off" note={p.boardOff} />;
  }
  if (query.error instanceof GatewayApiError && query.error.status === 404) {
    return <QuietLine proposal={proposal} state="deleted" note={p.deleted} />;
  }

  const key = item?.key ?? proposal.key;
  const title = item?.title ?? proposal.title;
  const parts = item ? workParts(item) : [];
  return (
    <section
      aria-label={p.label(key, title)}
      data-testid="work-proposal-card"
      data-item-id={proposal.id}
      data-state={item ? (waitOf(item) ?? item.status) : "loading"}
      className="bg-card w-full min-w-0 overflow-hidden rounded-lg border"
    >
      <header className="flex min-w-0 flex-wrap items-start gap-x-3 gap-y-2 px-4 py-3">
        <span
          className="bg-muted grid size-9 shrink-0 place-items-center rounded-md"
          aria-hidden
        >
          <SquareKanbanIcon className="size-4" />
        </span>
        <div className="flex min-w-0 flex-1 basis-48 flex-col">
          <span className="text-muted-foreground font-mono text-xs">{key}</span>
          <p className="font-medium break-words">{title}</p>
          {item?.description.trim() && (
            <p className="text-muted-foreground line-clamp-3 text-sm break-words whitespace-pre-wrap">
              {excerpt(item.description, 400)}
            </p>
          )}
        </div>
        {item && (
          <div role="status" aria-live="polite" className="max-w-full">
            <WorkStateBadge item={item} />
          </div>
        )}
      </header>

      {!item && query.isPending && (
        <CardSection>
          <span className="sr-only">{t.workBoard.sheet.loading}</span>
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-4 w-1/2" />
        </CardSection>
      )}
      {query.isError && (
        <CardSection>
          <p className="text-muted-foreground">{p.refreshFailed}</p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="w-fit"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            {t.workBoard.retry}
          </Button>
        </CardSection>
      )}

      {item && (
        <>
          <div className="border-t">
            <WorkPartList
              item={item}
              parts={parts}
              lookups={lookups}
              defaultOpen={parts.length === 1}
            />
          </div>
          <Additions item={item} />
          <StateNote item={item} lookups={lookups} />
          <div className="border-t px-4 py-3">
            <WorkItemActions
              key={item.id}
              item={item}
              lookups={lookups}
              onEdit={() => setEditOpen(true)}
              onDoHere={onDoHere && (() => onDoHere(item.title))}
              trailing={
                <Button asChild variant="ghost" size="sm" className="ml-auto">
                  <Link href={pathOfWorkItem(item.id)}>
                    {p.openOnBoard}
                    <ArrowUpRightIcon aria-hidden />
                  </Link>
                </Button>
              }
            />
          </div>
          <WorkItemEditDialog
            item={item}
            lookups={lookups}
            open={editOpen}
            onOpenChange={setEditOpen}
          />
        </>
      )}
    </section>
  );
}

export function WorkProposalCard({
  proposal,
  superseded = false,
  onDoHere,
}: {
  proposal: ProposedWork;
  /** A newer card further down shows the same item. */
  superseded?: boolean;
  /** Asks the chat's agent to do the dropped proposal itself. */
  onDoHere?: (title: string) => void;
}) {
  const { t } = useI18n();
  return superseded ? (
    <QuietLine
      proposal={proposal}
      state="superseded"
      note={t.workBoard.proposal.newerBelow}
    />
  ) : (
    <LiveCard proposal={proposal} onDoHere={onDoHere} />
  );
}
