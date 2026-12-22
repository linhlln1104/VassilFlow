"use client";

import { ChevronRightIcon, ExternalLinkIcon } from "lucide-react";
import { useMemo } from "react";

import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Skeleton } from "@/components/ui/skeleton";
import {
  StatusIcon,
  WorkspaceDiff,
} from "@/components/workspace/changes/workspace-change-panel";
import { MarkdownContent } from "@/components/workspace/messages/markdown-content";
import {
  createMarkdownLinkComponent,
  MessageArtifactPathsContext,
} from "@/components/workspace/messages/markdown-link";
import { resolveMessageImageURL } from "@/core/artifacts/utils";
import { resolveArtifactOpenURL } from "@/core/artifacts/viewer";
import { FilesChangedError } from "@/core/harness-search/api";
import {
  leftResult,
  runOfLabel,
  sandboxPath,
} from "@/core/harness-search/experiment";
import { useRollout } from "@/core/harness-search/hooks";
import type { Rollout, RolloutFile } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales";
import { formatRunDuration } from "@/core/messages/run-duration";
import { runVerificationNotice } from "@/core/threads/run-verification";
import { formatTokens } from "@/core/work-board/board";
import { cn } from "@/lib/utils";

import { errorDescription } from "./improve-page-frame";

export function runName(label: string, k: number, t: Translations): string {
  const run = runOfLabel(label);
  return run ? t.improve.run.names[run.kind](run.index, k) : label;
}

const FILE_STATUS = {
  added: "created",
  changed: "modified",
  deleted: "deleted",
} as const;

const NOTICE_CLASS = {
  success: "text-emerald-700 dark:text-emerald-400",
  info: "text-foreground",
  warning: "text-amber-700 dark:text-amber-400",
  error: "text-destructive",
} as const;

function numberOf(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

/** The host's own checks. The payload is server data, so it is narrowed. */
function Checks({ rollout }: { rollout: Rollout }) {
  const { t } = useI18n();
  const copy = t.improve.run;
  const payload =
    typeof rollout.verification === "object" && rollout.verification !== null
      ? (rollout.verification as Record<string, unknown>)
      : {};
  const written = numberOf(payload.files_written);
  const tests =
    typeof payload.tests === "object" && payload.tests !== null
      ? (payload.tests as Record<string, unknown>)
      : {};
  const passed = numberOf(tests.passed);
  const failed = numberOf(tests.failed);
  // The shared text for a partial run asks for a message in the chat, which
  // does not fit a run on a copy.
  const notice =
    payload.verdict === "partial"
      ? { severity: "warning" as const, message: copy.partial(written) }
      : runVerificationNotice({ ...payload, recorded: true }, t);
  const ending =
    copy.endings[rollout.status as keyof typeof copy.endings] ??
    copy.endings.error;
  const lines = [
    written > 0 &&
      copy.checkedFiles(
        written,
        numberOf(payload.files_checked),
        numberOf(payload.files_failing_count),
      ),
    passed + failed > 0 && copy.tests(passed, failed),
  ].filter((line): line is string => Boolean(line));

  return (
    <section className="flex flex-col gap-1 text-sm">
      <h3 className="font-medium">{copy.checks}</h3>
      {rollout.status !== "success" && (
        <p className="text-destructive break-words">
          {ending} {rollout.error}
        </p>
      )}
      {rollout.stop_reason && (
        <p className="text-muted-foreground break-words">
          {copy.stopReason(rollout.stop_reason)}
        </p>
      )}
      {notice && (
        <p className={cn("break-words", NOTICE_CLASS[notice.severity])}>
          {notice.message}
        </p>
      )}
      {lines.map((line) => (
        <p key={line} className="text-muted-foreground">
          {line}
        </p>
      ))}
      {!notice && lines.length === 0 && (
        <p className="text-muted-foreground">{copy.noChecks}</p>
      )}
    </section>
  );
}

function Answer({ rollout }: { rollout: Rollout }) {
  const { t } = useI18n();
  const { thread_id: threadId, artifacts, changed } = rollout;
  const paths = useMemo(
    () => [...new Set([...artifacts, ...changed.map(sandboxPath)])],
    [artifacts, changed],
  );
  const components = useMemo(
    () => ({
      a: createMarkdownLinkComponent(threadId),
      img: ({ src, alt }: React.ImgHTMLAttributes<HTMLImageElement>) =>
        typeof src === "string" ? (
          <img
            src={resolveMessageImageURL(src, threadId, paths)}
            alt={alt ?? ""}
            loading="lazy"
            decoding="async"
            className="max-w-full rounded-lg"
          />
        ) : null,
    }),
    [paths, threadId],
  );
  return (
    <section className="flex min-w-0 flex-col gap-1 text-sm">
      <h3 className="font-medium">{t.improve.run.answer}</h3>
      {rollout.final_text.trim() ? (
        <div className="max-h-[32rem] min-w-0 overflow-auto break-words">
          <MessageArtifactPathsContext.Provider value={paths}>
            <MarkdownContent
              content={rollout.final_text}
              isLoading={false}
              components={components}
            />
          </MessageArtifactPathsContext.Provider>
        </div>
      ) : (
        <p className="text-muted-foreground">{t.improve.run.noAnswer}</p>
      )}
    </section>
  );
}

function ChangedFile({
  file,
  threadId,
}: {
  file: RolloutFile;
  threadId: string;
}) {
  const { t } = useI18n();
  const copy = t.improve.run;
  return (
    <li className="min-w-0">
      <Collapsible className="overflow-hidden rounded-lg border">
        <div className="flex min-w-0 items-center">
          <CollapsibleTrigger className="group hover:bg-accent focus-visible:ring-ring/50 flex min-h-11 min-w-0 flex-1 items-center gap-2 px-3 py-2 text-left focus-visible:ring-[3px] focus-visible:outline-none focus-visible:ring-inset">
            <ChevronRightIcon
              aria-hidden
              className="text-muted-foreground size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90"
            />
            <StatusIcon status={FILE_STATUS[file.status]} />
            <span className="min-w-0 flex-1 font-mono text-xs break-all">
              {file.path}
            </span>
            <span className="text-muted-foreground shrink-0 text-xs">
              {copy.fileStatuses[file.status]}
            </span>
          </CollapsibleTrigger>
          {file.status !== "deleted" && (
            <Button asChild variant="ghost" size="icon" className="shrink-0">
              <a
                href={resolveArtifactOpenURL({
                  filepath: sandboxPath(file.path),
                  threadId,
                })}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={copy.openFile(file.path)}
              >
                <ExternalLinkIcon />
              </a>
            </Button>
          )}
        </div>
        <CollapsibleContent>
          {file.diff ? (
            <WorkspaceDiff diff={file.diff} />
          ) : (
            <p className="text-muted-foreground border-t px-3 py-2 text-sm">
              {copy.noDiff}
            </p>
          )}
          {file.diff_cut && (
            <p className="text-muted-foreground border-t px-3 py-2 text-xs">
              {copy.diffCut}
            </p>
          )}
        </CollapsibleContent>
      </Collapsible>
    </li>
  );
}

function ChangedFiles({
  experimentId,
  rollout,
}: {
  experimentId: string;
  rollout: Rollout;
}) {
  const { t } = useI18n();
  const query = useRollout(experimentId, rollout.label);
  return (
    <section className="flex min-w-0 flex-col gap-1.5 text-sm">
      <h3 className="font-medium">
        {t.improve.run.files(rollout.changed.length)}
      </h3>
      {rollout.changed.length === 0 ? (
        <p className="text-muted-foreground">{t.improve.run.noFiles}</p>
      ) : query.data ? (
        <ul className="flex min-w-0 flex-col gap-2">
          {query.data.files.map((file) => (
            <ChangedFile
              key={file.path}
              file={file}
              threadId={rollout.thread_id}
            />
          ))}
        </ul>
      ) : query.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-destructive break-words">
            {t.improve.run.loadFailed} {errorDescription(query.error)}
          </p>
          <Button variant="outline" size="sm" onClick={() => query.refetch()}>
            {t.improve.retry}
          </Button>
        </div>
      ) : (
        <Skeleton className="h-11 w-full" />
      )}
    </section>
  );
}

function AcceptError({ error }: { error: unknown }) {
  const { t } = useI18n();
  if (error instanceof FilesChangedError) {
    const copy = t.improve.conflict;
    return (
      <div
        role="alert"
        className="border-destructive/50 flex min-w-0 flex-col gap-2 rounded-lg border p-3 text-sm"
        data-testid="improve-conflict"
      >
        <p className="text-destructive font-medium">{copy.title}</p>
        <p>{copy.body}</p>
        <ul className="list-disc pl-5 font-mono text-xs break-all">
          {error.files.map((path) => (
            <li key={path}>{path}</li>
          ))}
        </ul>
        <p className="text-muted-foreground">{copy.advice}</p>
      </div>
    );
  }
  return (
    <p role="alert" className="text-destructive text-sm break-words">
      {t.improve.results.acceptFailed} {errorDescription(error)}
    </p>
  );
}

export interface ResultAction {
  label: string;
  primary: boolean;
  pending: boolean;
  disabled: boolean;
  /** The answer to the last attempt with this result. */
  error: unknown;
  onAccept: () => void;
}

/** One run: what it answered, changed, cost, and what the host found. */
export function ResultCard({
  experimentId,
  rollout,
  k,
  title,
  hint,
  action,
}: {
  experimentId: string;
  rollout: Rollout;
  k: number;
  title: string;
  hint?: string;
  /** Absent once a decision is made. */
  action?: ResultAction;
}) {
  const { t, locale } = useI18n();
  const copy = t.improve.run;
  const usable = leftResult(rollout);
  const name = runName(rollout.label, k, t);
  return (
    <article
      aria-label={title}
      data-testid={`improve-result-${rollout.label}`}
      className="bg-card flex min-w-0 flex-col gap-4 rounded-lg border p-4"
    >
      <header className="flex flex-col gap-1">
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="text-muted-foreground text-sm">{hint ?? name}</p>
        <dl className="text-muted-foreground flex flex-wrap gap-x-4 gap-y-1 text-xs">
          <div className="flex gap-1">
            <dt>{copy.time}:</dt>
            <dd>
              {formatRunDuration(rollout.seconds, t.runDuration) ??
                copy.unknown}
            </dd>
          </div>
          <div className="flex gap-1">
            <dt>{copy.tokens}:</dt>
            <dd>
              {rollout.tokens > 0
                ? formatTokens(rollout.tokens, locale)
                : copy.unknown}
            </dd>
          </div>
        </dl>
      </header>
      {action && usable && (
        <div className="flex flex-col items-start gap-2">
          <Button
            variant={action.primary ? "default" : "outline"}
            className="h-auto min-h-9 max-w-full whitespace-normal"
            disabled={action.disabled}
            onClick={action.onAccept}
          >
            {action.pending ? t.improve.results.accepting : action.label}
          </Button>
          {action.error != null && <AcceptError error={action.error} />}
        </div>
      )}
      {!usable && (
        <p className="text-muted-foreground text-sm">{copy.noResult}</p>
      )}
      <Checks rollout={rollout} />
      <Answer rollout={rollout} />
      <ChangedFiles experimentId={experimentId} rollout={rollout} />
    </article>
  );
}
