"use client";

import Link from "next/link";

import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import {
  baseKeys,
  excerpt,
  openBases,
  pathOfWorkItem,
  pointTitle,
  workStop,
} from "@/core/work-board/board";
import type { WorkItem, WorkPoint, WorkStop } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import type { WorkLookups } from "./use-work-lookups";
import { SessionLink } from "./work-item-state";

type ReasonLookups = Pick<WorkLookups, "agentNames" | "modelNames">;

/** One point: its kind in words, the problem, the file, the proof and the fix. */
export function WorkPointText({
  point,
  withKind = true,
  withFix = true,
  withProof = true,
}: {
  point: WorkPoint;
  withKind?: boolean;
  withFix?: boolean;
  withProof?: boolean;
}) {
  const { t } = useI18n();
  const p = t.workBoard.points;
  const { kind, file, proof, fix, when } = point;
  const title = pointTitle(point);
  const label =
    withKind && Object.hasOwn(p.kinds, kind)
      ? p.kinds[kind as keyof typeof p.kinds]
      : null;
  return (
    <>
      <span className="block break-words whitespace-pre-wrap">
        {label && (
          <>
            <span className="rounded border px-1.5 py-0.5 text-xs font-medium">
              {label}
            </span>{" "}
          </>
        )}
        {title}
      </span>
      {file.trim() && (
        <span className="text-muted-foreground block font-mono text-xs break-all">
          {file}
        </span>
      )}
      {when?.trim() && (
        <span className="text-muted-foreground block text-xs break-words whitespace-pre-wrap">
          {p.when}: {when}
        </span>
      )}
      {withProof && proof.trim() && proof !== title && (
        <span className="text-muted-foreground block text-xs break-words whitespace-pre-wrap">
          {kind === "request"
            ? p.youWrote(excerpt(proof, 600))
            : `${p.proof}: ${excerpt(proof, 600)}`}
        </span>
      )}
      {withFix && fix.trim() && fix !== title && (
        <span className="text-muted-foreground block text-xs break-words whitespace-pre-wrap">
          {p.fix}: {excerpt(fix, 600)}
        </span>
      )}
    </>
  );
}

/** A point to pick. A small one or a suggestion shows its proof and fix only when opened, so a long list stays short. */
export function PickablePoint({
  point,
  partKey,
  checked,
  onToggle,
}: {
  point: WorkPoint;
  partKey?: string;
  checked: boolean;
  onToggle: () => void;
}) {
  const { t } = useI18n();
  const p = t.workBoard.points;
  // The group's title says what these are.
  const small = point.kind === "note" || point.kind === "extra";
  const title = pointTitle(point);
  const more = [
    [p.proof, point.proof],
    [p.fix, point.fix],
  ].filter(([, text]) => text?.trim() && text !== title);
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <label className="flex min-w-0 items-start gap-2">
        <input
          type="checkbox"
          className="mt-1 shrink-0"
          checked={checked}
          onChange={onToggle}
        />
        <span className="min-w-0 flex-1">
          <WorkPointText
            point={point}
            withKind={!small}
            withFix={!small}
            withProof={!small}
          />
          {partKey && (
            <span className="text-muted-foreground block font-mono text-xs">
              {partKey}
            </span>
          )}
        </span>
      </label>
      {small && more.length > 0 && (
        <details className="text-muted-foreground pl-5 text-xs">
          <summary className="cursor-pointer">{p.details}</summary>
          {more.map(([label, text]) => (
            <p key={label} className="break-words whitespace-pre-wrap">
              {label}: {excerpt(text ?? "", 600)}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}

export function WorkPointList({
  points,
  withFix,
  className,
}: {
  points: readonly WorkPoint[];
  withFix?: boolean;
  className?: string;
}) {
  return (
    <ul
      data-testid="work-points"
      className={cn("flex min-w-0 flex-col gap-2", className)}
    >
      {points.map((point, index) => (
        <li key={index} className="min-w-0">
          <WorkPointText point={point} withFix={withFix} />
        </li>
      ))}
    </ul>
  );
}

/** What an item waits for, and that it goes on by itself. */
export function WorkWaitNote({
  item,
  approved = true,
}: {
  item: WorkItem;
  /** Not yet: then it only starts to wait with the user's approval. */
  approved?: boolean;
}) {
  const { t } = useI18n();
  const bases = openBases(item);
  if (bases.length === 0) return null;
  const p = t.workBoard.proposal;
  const keys = baseKeys(bases);
  return (
    <div data-testid="work-wait-note" className="flex min-w-0 flex-col gap-1">
      <p>{approved ? p.startsAfter(keys) : p.approvedThenWaits(keys)}</p>
      <ul className="text-muted-foreground flex min-w-0 flex-col gap-1 text-xs">
        {bases.map((base) => (
          <li key={base.id} className="min-w-0 break-words">
            <Link
              href={pathOfWorkItem(base.id)}
              className="underline-offset-2 hover:underline"
            >
              <span className="font-mono">{base.key}</span> {base.title}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Why the item stopped, in one or two sentences. */
function stopText(
  stop: WorkStop,
  names: WorkLookups["agentNames"],
  t: Translations,
): string {
  const s = t.workBoard.stops;
  const agent = (name: string, fallback: string) =>
    (names.get(name) ?? name) || fallback;
  const open = (text: string, fixed: number) =>
    fixed > 0 ? `${s.fixed(fixed)} ${text}` : text;
  switch (stop.code) {
    case "same_point":
      return open(s.samePoint(stop.points.length), stop.fixed);
    case "rounds":
      return open(s.rounds(stop.points.length), stop.fixed);
    case "elsewhere":
      return open(s.elsewhere(stop.points.length), stop.fixed);
    case "asks":
      return s.asks(agent(stop.agent, s.who.worker));
    case "asks_in_thread":
      return s.asksInThread(agent(stop.agent, s.who.worker));
    case "run_failed":
      return s.runFailed[stop.cause](s.who[stop.who]);
    case "checks":
      return s.checks;
    case "no_verdict":
      return s.noVerdict(agent(stop.agent, s.who.reviewer));
    case "clash":
      return s.clash;
    case "approval_open":
      return s.approvalOpen;
    case "lead_asks":
      return s.leadAsks(stop.key);
    case "plan_rejected":
      return s.planRejected;
    case "base_gone":
      return s.baseGone(stop.keys.join(", "));
    case "subtasks":
      return s.subtasks(stop.keys.join(", "), stop.keys.length);
    case "interrupted":
      return s.interrupted;
  }
}

/** A stop as plain text, with the question, the open points or the error. */
export function stopSummary(
  stop: WorkStop,
  names: WorkLookups["agentNames"],
  t: Translations,
): string {
  const more =
    "question" in stop
      ? [stop.question]
      : "points" in stop
        ? stop.points.map((point) => `- ${pointTitle(point)}`)
        : "error" in stop && stop.error.trim()
          ? [excerpt(stop.error, 400)]
          : [];
  return [stopText(stop, names, t), ...more].join("\n");
}

/**
 * A stop in the user's language. The history leaves the points out, because
 * the review before it lists them.
 */
export function WorkStopText({
  stop,
  lookups,
  withPoints = true,
  threadId = null,
}: {
  stop: WorkStop;
  lookups: ReasonLookups;
  withPoints?: boolean;
  /** The session to link when the user has to act there. */
  threadId?: string | null;
}) {
  const { t } = useI18n();
  const s = t.workBoard.stops;
  const model =
    stop.code === "run_failed" && stop.model
      ? t.workBoard.parts.model(
          lookups.modelNames.get(stop.model) ?? stop.model,
        )
      : "";
  const error =
    stop.code === "run_failed" || stop.code === "plan_rejected"
      ? stop.error.trim()
      : "";
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <p className="break-words">{stopText(stop, lookups.agentNames, t)}</p>
      {(stop.code === "asks" || stop.code === "lead_asks") && (
        <p className="break-words whitespace-pre-wrap">{stop.question}</p>
      )}
      {withPoints && "points" in stop && (
        <WorkPointList points={stop.points} withFix={false} />
      )}
      {(stop.code === "checks" || stop.code === "clash") && (
        <ul className="flex min-w-0 flex-col gap-1 text-xs">
          {stop.files.map((file, index) => {
            const { path, error } =
              typeof file === "string" ? { path: file, error: "" } : file;
            return (
              <li key={index} className="min-w-0">
                <span className="font-mono break-all">{path}</span>
                {error && (
                  <span className="text-muted-foreground block break-words whitespace-pre-wrap">
                    {excerpt(error, 400)}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {model && (
        <p className="text-muted-foreground text-xs break-all">{model}</p>
      )}
      {error && (
        <p className="text-muted-foreground text-xs break-words whitespace-pre-wrap">
          {s.details}: {excerpt(error, 600)}
        </p>
      )}
      {threadId &&
        (stop.code === "asks_in_thread" || stop.code === "approval_open") && (
          <SessionLink
            threadId={threadId}
            label={t.workBoard.attempts.openSession}
          />
        )}
    </div>
  );
}

/**
 * Why a blocked item waits: its structured stop, or else the server's own
 * words, as for items that an earlier version stored.
 */
export function WorkBlockedReason({
  item,
  lookups,
  threadId = item.home_thread_id,
}: {
  item: WorkItem;
  lookups: ReasonLookups;
  threadId?: string | null;
}) {
  const stop = workStop(item);
  if (stop) {
    return <WorkStopText stop={stop} lookups={lookups} threadId={threadId} />;
  }
  return item.blocked_reason ? (
    <p className="break-words whitespace-pre-wrap">{item.blocked_reason}</p>
  ) : null;
}
