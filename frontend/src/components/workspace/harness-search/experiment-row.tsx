"use client";

import {
  EllipsisVerticalIcon,
  MessageSquareIcon,
  RotateCcwIcon,
  Trash2Icon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  experimentStatus,
  isExperimentActive,
  pathOfExperiment,
  shortTask,
  sourceName,
  stepCount,
  type ExperimentGroup,
} from "@/core/harness-search/experiment";
import { useCancelExperiment } from "@/core/harness-search/hooks";
import type { ExperimentSummary } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";
import { formatTokens } from "@/core/work-board/board";

import { Elapsed } from "./elapsed";
import { errorDescription, StatusBadge } from "./improve-page-frame";

/**
 * One experiment. The title is a link that covers the row; everything else to
 * click lies above it.
 */
export function ExperimentRow({
  item,
  group,
  onStartAgain,
  onDelete,
}: {
  item: ExperimentSummary;
  group: ExperimentGroup;
  onStartAgain: (item: ExperimentSummary) => void;
  onDelete: (item: ExperimentSummary) => void;
}) {
  const { t, locale } = useI18n();
  const copy = t.improve;
  const cancel = useCancelExperiment();
  const title = shortTask(item.task);
  const href = pathOfExperiment(item.experiment_id);
  const active = isExperimentActive(item);
  const sourceGone = item.source_title === null;
  const total = stepCount(item);
  const meta: ReactNode[] = [
    sourceGone
      ? copy.sourceDeleted
      : item.source_title !== undefined &&
        copy.from(sourceName(item, t.pages.untitled)),
    group === "active" &&
      copy.progress.count(Math.min(item.steps_done ?? 0, total), total),
    group === "active" && item.started_at && (
      <Elapsed key="elapsed" since={item.started_at} />
    ),
    item.total_tokens
      ? copy.tokensUsed(formatTokens(item.total_tokens, locale))
      : null,
    group !== "active" &&
      item.created_at &&
      formatTimeAgo(item.created_at, locale),
  ].filter(Boolean);

  // The row moves to another group with the answer, so the result is awaited here.
  async function stop() {
    try {
      await cancel.mutateAsync(item.experiment_id);
      toast.success(copy.progress.stopped);
    } catch (error) {
      toast.error(copy.progress.stopFailed, {
        description: errorDescription(error),
      });
    }
  }

  return (
    <li className="hover:bg-muted/40 relative flex min-w-0 flex-wrap items-center gap-3 py-3 pr-12 pl-4 transition-colors sm:flex-nowrap">
      <div className="flex min-w-0 flex-1 flex-col gap-1 max-sm:basis-full">
        <Link
          href={href}
          className="focus-visible:after:ring-ring/50 text-sm font-medium break-words outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:ring-[3px]"
        >
          {title}
        </Link>
        <p className="text-muted-foreground flex min-w-0 flex-wrap gap-x-1.5 text-xs">
          {meta.map((part, index) => (
            <span key={index} className="min-w-0 break-words">
              {index > 0 && <span aria-hidden>· </span>}
              {part}
            </span>
          ))}
        </p>
      </div>
      {group === "waiting" ? (
        <Button asChild variant="outline" size="sm" className="relative">
          <Link href={href}>{copy.compare}</Link>
        </Button>
      ) : group === "active" ? (
        <Button
          variant="outline"
          size="sm"
          className="relative"
          disabled={cancel.isPending}
          onClick={() => void stop()}
        >
          {cancel.isPending ? copy.progress.stopping : copy.progress.stop}
        </Button>
      ) : (
        <StatusBadge status={experimentStatus(item)} />
      )}
      {!(sourceGone && active) && (
        // Not modal: see the card menu of the board.
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label={copy.menu(title)}
              className="text-muted-foreground absolute top-3 right-3 size-8 sm:top-1/2 sm:-translate-y-1/2"
            >
              <EllipsisVerticalIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {!sourceGone && (
              <DropdownMenuItem asChild>
                <Link href={pathOfThread(item.source_thread_id)}>
                  <MessageSquareIcon />
                  {copy.openChat}
                </Link>
              </DropdownMenuItem>
            )}
            {!sourceGone && !active && (
              <DropdownMenuItem onSelect={() => onStartAgain(item)}>
                <RotateCcwIcon />
                {copy.startAgain}
              </DropdownMenuItem>
            )}
            {!active && (
              <DropdownMenuItem
                variant="destructive"
                onSelect={() => onDelete(item)}
              >
                <Trash2Icon />
                {copy.remove.action}
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </li>
  );
}
