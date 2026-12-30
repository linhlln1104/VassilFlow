"use client";

import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import {
  continuedPart,
  excerpt,
  openAttempt,
  rarePoints,
  readChecks,
  readStop,
  sentBack,
  workAttempts,
  workPoints,
  type WorkAttempt,
  type WorkAttemptCause,
} from "@/core/work-board/board";
import type { WorkHistoryEntry, WorkItem } from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { WorkPointList, WorkStopText } from "./work-item-reason";
import { SessionLink, testsText, verdictLabel } from "./work-item-state";

type AgentNames = WorkLookups["agentNames"];

/** Whose words led to an attempt. */
function notesLabel(cause: WorkAttemptCause, t: Translations) {
  return cause === "plan"
    ? t.workBoard.history.addedByLead
    : t.workBoard.attempts.yourNotes;
}

/** Why the attempt was made, unless the attempt before already says it. */
function causePhrases(cause: WorkAttemptCause | null, t: Translations) {
  const a = t.workBoard.attempts;
  if (cause === "feedback") return [a.redo];
  if (cause === "conflict") return [a.conflict];
  if (cause === "plan") return [a.plan];
  if (cause === "tidy") return [a.tidy];
  if (cause === "restart") return [a.restarted];
  return [];
}

function reviewPhrase(
  review: WorkHistoryEntry,
  tidied: boolean,
  names: AgentNames,
  t: Translations,
) {
  const a = t.workBoard.attempts;
  const agent = review.agent
    ? (names.get(review.agent) ?? review.agent)
    : t.workBoard.sheet.reviewer;
  if (review.decision === "APPROVE") {
    const rare = rarePoints(workPoints(review.points)).length;
    if (rare === 0) return a.approved(agent);
    return tidied ? a.approvedLeft(agent, rare) : a.approvedLater(agent, rare);
  }
  if (review.decision === "CHANGES") return a.changes(agent);
  return a.noDecision(agent);
}

/** "Attempt 1: finished, Reviewer asked for changes". */
export function attemptSummary(
  attempt: WorkAttempt,
  names: AgentNames,
  t: Translations,
): string {
  const a = t.workBoard.attempts;
  const { review, work, ended } = attempt;
  const returned = sentBack(attempt);
  // A run that asks the user something ends as a success with the work undone.
  const finished =
    work.status === "success" && (review !== null || returned || !ended);
  const phrases = causePhrases(attempt.cause, t);
  if (review?.decision !== "APPROVE") {
    phrases.push(finished ? a.finished : a.failed);
  }
  if (returned) phrases.push(a.returned);
  if (review) phrases.push(reviewPhrase(review, attempt.tidied, names, t));
  return a.summary(attempt.number, phrases.join(a.separator));
}

/** The line for the attempt that runs now, or null. */
export function openAttemptSummary(
  item: WorkItem,
  t: Translations,
): string | null {
  const open = openAttempt(item);
  if (!open) return null;
  const a = t.workBoard.attempts;
  const phrases = [...causePhrases(open.cause, t), a[open.state]];
  return a.summary(open.number, phrases.join(a.separator));
}

/** The newest attempt in one line: the running one, else the last one. */
export function latestAttemptSummary(
  item: WorkItem,
  names: AgentNames,
  t: Translations,
): string | null {
  const last = workAttempts(item.history).at(-1);
  return (
    openAttemptSummary(item, t) ??
    (last ? attemptSummary(last, names, t) : null)
  );
}

/** What the lead or the user decided about a part; null for other entries. */
export function decisionTitle(
  entry: WorkHistoryEntry,
  names: AgentNames,
  t: Translations,
): string | null {
  const h = t.workBoard.history;
  if (entry.kind === "taken") return h.taken;
  if (entry.kind === "replaced") return h.replaced;
  if (entry.kind !== "continued") return null;
  const { before, files, from } = continuedPart(entry);
  return h.continued(before.join(", "), files, names.get(from) ?? from);
}

function Notes({ label, text }: { label?: string; text: string }) {
  return (
    <p className="text-muted-foreground text-xs break-words whitespace-pre-wrap">
      {label && <span className="text-foreground font-medium">{label}: </span>}
      {excerpt(text, 600)}
    </p>
  );
}

function AttemptView({
  attempt,
  lookups,
}: {
  attempt: WorkAttempt;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const a = t.workBoard.attempts;
  const { work, review, checks, ended, causeNotes, cause } = attempt;
  // The server sends work back without a review.
  const judged = review ?? (sentBack(attempt) ? checks : null);
  const tests = readChecks(checks?.checks)?.tests;
  const points = workPoints(judged?.points);
  const stop = readStop(ended?.stop);
  return (
    <li className="flex flex-col gap-1">
      <p className="text-sm break-words">
        {attemptSummary(attempt, lookups.agentNames, t)}
      </p>
      {(cause === "feedback" || cause === "plan") && causeNotes && (
        <Notes label={notesLabel(cause, t)} text={causeNotes} />
      )}
      {points.length > 0 ? (
        <WorkPointList points={points} className="text-xs" />
      ) : judged?.notes ? (
        <Notes label={t.workBoard.history.notes} text={judged.notes} />
      ) : stop ? (
        <div className="text-muted-foreground text-xs">
          <WorkStopText stop={stop} lookups={lookups} />
        </div>
      ) : (
        ended?.reason && <Notes text={ended.reason} />
      )}
      {tests && tests.state !== "not_run" ? (
        <p className="text-muted-foreground text-xs">
          {t.workBoard.checks.tests}: {testsText(tests, t)}
        </p>
      ) : (
        work.verdict && (
          <p className="text-muted-foreground text-xs">
            {t.workBoard.history.verdict(verdictLabel(work.verdict, t))}
          </p>
        )
      )}
      <div className="flex flex-wrap gap-x-3 gap-y-1">
        {work.thread_id && (
          <SessionLink threadId={work.thread_id} label={a.openSession} />
        )}
        {review?.thread_id && (
          <SessionLink threadId={review.thread_id} label={a.openReview} />
        )}
      </div>
    </li>
  );
}

/** The numbered attempts of one item, oldest first, with their reviews. */
export function WorkAttemptList({
  item,
  lookups,
}: {
  item: WorkItem;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const a = t.workBoard.attempts;
  const attempts = workAttempts(item.history);
  const open = openAttempt(item);
  const running = openAttemptSummary(item, t);
  if (attempts.length === 0 && !running) {
    return <p className="text-muted-foreground text-xs">{a.none}</p>;
  }
  return (
    <ol className="flex flex-col gap-3 border-l pl-3">
      {attempts.map((attempt) => (
        <AttemptView key={attempt.number} attempt={attempt} lookups={lookups} />
      ))}
      {running && open && (
        <li className="flex flex-col gap-1">
          <p className="text-sm break-words">{running}</p>
          {(open.cause === "feedback" || open.cause === "plan") &&
            open.causeNotes && (
              <Notes label={notesLabel(open.cause, t)} text={open.causeNotes} />
            )}
          {open.state === "working" && item.home_thread_id && (
            <SessionLink threadId={item.home_thread_id} label={a.openSession} />
          )}
        </li>
      )}
    </ol>
  );
}
