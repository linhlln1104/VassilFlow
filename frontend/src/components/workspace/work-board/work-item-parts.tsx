"use client";

import { ChevronDownIcon } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { countSources } from "@/core/models/source";
import {
  assigneeName,
  excerpt,
  partDecisions,
  partOrder,
  waitOf,
  workAttempts,
} from "@/core/work-board/board";
import type { WorkItem } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { ModelSourceBadge } from "../model-source";

import type { WorkLookups } from "./use-work-lookups";
import { WorkPartTake } from "./work-item-actions";
import {
  decisionTitle,
  latestAttemptSummary,
  openAttemptSummary,
  WorkAttemptList,
} from "./work-item-attempts";
import { AssigneeLabel, UsageLabel } from "./work-item-card";
import { WorkBlockedReason } from "./work-item-reason";
import { SessionLink, WorkStateBadge } from "./work-item-state";

/** "Model: …" for work an agent does; null when no agent is assigned. */
function modelText(
  part: WorkItem,
  item: WorkItem,
  lookups: WorkLookups,
  t: Translations,
): string | null {
  if (part.assignee_kind !== "agent") return null;
  const p = t.workBoard.parts;
  const name = part.assignee_model ?? part.model_name ?? item.model_name;
  return p.model(
    name ? (lookups.modelNames.get(name) ?? name) : p.defaultModel,
  );
}

/** Where that model runs; the first model of the list is the default. */
function plannedSource(part: WorkItem, item: WorkItem, lookups: WorkLookups) {
  const name = part.assignee_model ?? part.model_name ?? item.model_name;
  return countSources([name], lookups.models)[0]?.source ?? null;
}

/** Who checks the part, so that the user knows it before approving. */
function reviewerText(
  part: WorkItem,
  lookups: WorkLookups,
  t: Translations,
): string | null {
  if (part.assignee_kind !== "agent") return null;
  const name = part.reviewer_agent;
  return name
    ? t.workBoard.parts.reviewer(lookups.agentNames.get(name) ?? name)
    : t.workBoard.dialog.reviewerNone;
}

const keysOf = (items: readonly WorkItem[]) =>
  items.map((item) => item.key).join(", ");

function WorkPartRow({
  part,
  item,
  siblings,
  lookups,
  defaultOpen,
}: {
  part: WorkItem;
  item: WorkItem;
  siblings: readonly WorkItem[];
  lookups: WorkLookups;
  defaultOpen: boolean;
}) {
  const { t } = useI18n();
  const w = t.workBoard;
  const [open, setOpen] = useState(defaultOpen);
  const listId = useId();
  const attempts = workAttempts(part.history).length;
  const hasAttempts = attempts > 0 || openAttemptSummary(part, t) !== null;
  const latest = latestAttemptSummary(part, lookups.agentNames, t);
  const model = modelText(part, item, lookups, t);
  const reviewer = reviewerText(part, lookups, t);
  const { after, together } = partOrder(part, siblings);
  const own = part.id === item.id;
  const decisions = partDecisions(part);
  return (
    <li className="flex min-w-0 flex-col gap-1.5 px-4 py-2.5">
      {!own && (
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <span className="text-muted-foreground font-mono text-xs">
            {part.key}
          </span>
          <span className="min-w-0 flex-1 basis-40 break-words">
            {part.title}
          </span>
          {/* Under a dropped item an open part would read as still to come. */}
          {(item.status !== "cancelled" || part.status === "done") && (
            <WorkStateBadge item={part} />
          )}
        </div>
      )}
      <div className="text-muted-foreground flex min-w-0 flex-wrap gap-x-3 gap-y-0.5 text-xs">
        <AssigneeLabel
          item={part}
          name={assigneeName(part, lookups.agentNames, lookups.teamNames)}
        />
        {model && (
          <span className="inline-flex flex-wrap items-center gap-1.5 break-all">
            {model}
            {!part.usage?.models.length && (
              <ModelSourceBadge source={plannedSource(part, item, lookups)} />
            )}
          </span>
        )}
        {reviewer && <span className="break-all">{reviewer}</span>}
        {after.length > 0 && <span>{w.history.after(keysOf(after))}</span>}
        {together.length > 0 && (
          <span>{w.parts.together(keysOf(together))}</span>
        )}
        <UsageLabel usage={part.usage} />
      </div>
      {!own && waitOf(part) === "user" && (
        <div className="text-xs">
          <WorkBlockedReason
            item={part}
            lookups={lookups}
            // Without attempts the row ends with the same link.
            threadId={hasAttempts ? part.home_thread_id : null}
          />
        </div>
      )}
      {decisions.length > 0 && (
        <ul className="text-muted-foreground flex flex-col gap-1 text-xs">
          {decisions.map((entry, index) => (
            <li key={index} className="break-words">
              {decisionTitle(entry, lookups.agentNames, t)}
              {entry.reason && (
                <span className="block whitespace-pre-wrap">
                  {excerpt(entry.reason, 400)}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      <WorkPartTake part={part} />
      {hasAttempts ? (
        <>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            aria-expanded={open}
            aria-controls={listId}
            aria-label={
              open
                ? w.attempts.hide(part.key)
                : `${latest}. ${w.attempts.show(Math.max(attempts, 1), part.key)}`
            }
            onClick={() => setOpen((value) => !value)}
            className="text-foreground -ml-2 h-auto min-h-8 w-fit max-w-full justify-start gap-1.5 px-2 py-1 text-left text-xs font-normal whitespace-normal"
          >
            <ChevronDownIcon
              aria-hidden
              className={cn(
                "size-3.5 shrink-0 transition-transform",
                !open && "-rotate-90",
              )}
            />
            {open ? w.attempts.title : latest}
          </Button>
          <div id={listId} hidden={!open}>
            {open && <WorkAttemptList item={part} lookups={lookups} />}
          </div>
        </>
      ) : (
        part.home_thread_id && (
          <SessionLink
            threadId={part.home_thread_id}
            label={w.attempts.openSession}
          />
        )
      )}
    </li>
  );
}

/**
 * One row per part: who does it on which model, in which order, how far it is
 * and, when opened, its numbered attempts. `parts` may be the item itself,
 * whose key, title and state are then left to the caller.
 */
export function WorkPartList({
  item,
  parts,
  lookups,
  defaultOpen = false,
}: {
  item: WorkItem;
  parts: readonly WorkItem[];
  lookups: WorkLookups;
  defaultOpen?: boolean;
}) {
  const { t } = useI18n();
  return (
    <ul
      aria-label={t.workBoard.parts.title}
      className="flex flex-col divide-y"
      data-testid="work-parts"
    >
      {parts.map((part) => (
        <WorkPartRow
          key={part.id}
          part={part}
          item={item}
          siblings={parts}
          lookups={lookups}
          defaultOpen={defaultOpen}
        />
      ))}
    </ul>
  );
}
