"use client";

import { useMemo } from "react";

import { MarkdownContent } from "@/components/workspace/messages/markdown-content";
import {
  createMarkdownLinkComponent,
  MessageArtifactPathsContext,
} from "@/components/workspace/messages/markdown-link";
import { resolveMessageImageURL } from "@/core/artifacts/utils";
import { runOfLabel, sandboxPath } from "@/core/harness-search/experiment";
import type { Rollout } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales";
import { runVerificationNotice } from "@/core/threads/run-verification";
import { cn } from "@/lib/utils";

export function runName(label: string, k: number, t: Translations): string {
  const run = runOfLabel(label);
  // The focused mode has two plain runs even at size one.
  return run
    ? t.improve.run.names[run.kind](run.index, Math.max(k, run.index))
    : label;
}

const NOTICE_CLASS = {
  success: "text-emerald-700 dark:text-emerald-400",
  info: "text-foreground",
  warning: "text-amber-700 dark:text-amber-400",
  error: "text-destructive",
} as const;

function numberOf(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

/**
 * The host's own checks, when they say more than that the run left files. The
 * payload is server data, so it is narrowed.
 */
export function RunChecks({ rollout }: { rollout: Rollout }) {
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
  const broken = numberOf(payload.files_failing_count);
  const lines = [
    broken > 0 &&
      copy.checkedFiles(written, numberOf(payload.files_checked), broken),
    passed + failed > 0 && copy.tests(passed, failed),
  ].filter((line): line is string => Boolean(line));
  const wanting =
    notice?.severity === "warning" || notice?.severity === "error";
  if (
    rollout.status === "success" &&
    !rollout.stop_reason &&
    !wanting &&
    lines.length === 0
  ) {
    return null;
  }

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
      {notice && wanting && (
        <p className={cn("break-words", NOTICE_CLASS[notice.severity])}>
          {notice.message}
        </p>
      )}
      {lines.map((line) => (
        <p key={line} className="text-muted-foreground">
          {line}
        </p>
      ))}
    </section>
  );
}

/** What a run said, with links to the files in its own thread. */
export function RunAnswer({ rollout }: { rollout: Rollout }) {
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
    <div className="size-full min-w-0 overflow-auto p-4 text-sm break-words">
      {rollout.final_text.trim() ? (
        <MessageArtifactPathsContext.Provider value={paths}>
          <MarkdownContent
            content={rollout.final_text}
            isLoading={false}
            components={components}
          />
        </MessageArtifactPathsContext.Provider>
      ) : (
        <p className="text-muted-foreground">{t.improve.run.noAnswer}</p>
      )}
    </div>
  );
}

/** What is missing or broken in the result, as the host found it. */
export function RunProblems({ rollout }: { rollout: Rollout }) {
  const { t } = useI18n();
  const copy = t.improve.run;
  const problems = rollout.problems ?? [];
  if (problems.length === 0) return null;
  return (
    <ul
      className="list-disc space-y-1 pl-5 text-sm break-words text-amber-700 dark:text-amber-400"
      data-testid={`improve-problems-${rollout.label}`}
    >
      {problems.map((problem) => (
        <li key={`${problem.code}-${problem.path ?? ""}`}>
          {copy.problems[problem.code as keyof typeof copy.problems] ??
            (problem.code.startsWith("run_")
              ? copy.problems.run_ended
              : problem.code)}
          {problem.path && (
            <span className="font-mono text-xs break-all"> {problem.path}</span>
          )}
        </li>
      ))}
    </ul>
  );
}
