"use client";

import { ExternalLinkIcon, Loader2Icon } from "lucide-react";
import Link from "next/link";

import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { pathOfThread } from "@/core/threads/utils";
import {
  baseKeys,
  isItemActive,
  openBases,
  waitOf,
} from "@/core/work-board/board";
import type {
  WorkItem,
  WorkPageRun,
  WorkTestRun,
} from "@/core/work-board/types";
import { cn } from "@/lib/utils";

export function SessionLink({
  threadId,
  label,
}: {
  threadId: string;
  label: string;
}) {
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

/** The server's own words for a failed request. */
export function errorDescription(error: unknown): string | undefined {
  return error instanceof Error ? error.message : undefined;
}

/** A phase code in words; an unknown one is shown as it is. */
export function phaseLabel(phase: string, t: Translations): string {
  const phases = t.workBoard.phases;
  if (Object.hasOwn(phases, phase)) {
    return phases[phase as keyof typeof phases];
  }
  const tidy = /^tidy (.+)$/.exec(phase);
  if (tidy) return t.workBoard.phaseTidy(tidy[1]!);
  const subtasks = /^subtasks? (.+)$/.exec(phase);
  return subtasks ? t.workBoard.phaseSubtasks(subtasks[1]!) : phase;
}

/** The host's verdict on a run in words; an unknown one is shown as it is. */
export function verdictLabel(verdict: string, t: Translations): string {
  const verdicts = t.workBoard.verdicts;
  return Object.hasOwn(verdicts, verdict)
    ? verdicts[verdict as keyof typeof verdicts]
    : verdict;
}

/** "22 passed", "2 failed, 20 passed", or why no tests ran. */
export function testsText(tests: WorkTestRun, t: Translations): string {
  const c = t.workBoard.checks;
  if (tests.state === "passed") return c.testsPassed(tests.passed);
  if (tests.state === "failed")
    return c.testsFailed(tests.failed, tests.passed);
  return Object.hasOwn(c.notRun, tests.why)
    ? c.notRun[tests.why as keyof typeof c.notRun](tests.detail)
    : t.workBoard.result.notRun;
}

/** "2 pages, no errors", or why none was opened. */
export function pagesText(pages: WorkPageRun, t: Translations): string {
  const c = t.workBoard.checks;
  if (pages.state === "passed") return c.pagesPassed(pages.opened.length);
  if (pages.state === "failed") return c.pagesFailed;
  return Object.hasOwn(c.pagesNotRun, pages.why)
    ? c.pagesNotRun[pages.why as keyof typeof c.pagesNotRun](pages.detail)
    : c.pagesNotRun.other();
}

/** What happens to the item now, or whom it waits for. */
export function stateLabel(item: WorkItem, t: Translations): string {
  if (item.phase) return phaseLabel(item.phase, t);
  if (isItemActive(item)) return t.workBoard.phases.starting;
  const wait = waitOf(item);
  if (wait === "items") {
    return t.workBoard.card.waitsFor(baseKeys(openBases(item)));
  }
  return wait ? t.workBoard.waits[wait] : t.workBoard.columns[item.status];
}

export function WorkStateBadge({
  item,
  className,
}: {
  item: WorkItem;
  className?: string;
}) {
  const { t } = useI18n();
  return (
    <span
      data-testid="work-state"
      className={cn(
        "inline-flex w-fit max-w-full shrink-0 items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium",
        className,
      )}
    >
      {isItemActive(item) ? (
        <Loader2Icon
          aria-hidden
          className="text-muted-foreground size-3 shrink-0 motion-safe:animate-spin"
        />
      ) : (
        <span
          aria-hidden
          className={cn(
            "size-2 shrink-0 rounded-full",
            item.status === "blocked" && waitOf(item) !== "items"
              ? "bg-run-attention"
              : item.status === "done"
                ? "bg-run-completed"
                : "bg-muted-foreground/40",
          )}
        />
      )}
      <span className="truncate">{stateLabel(item, t)}</span>
    </span>
  );
}
