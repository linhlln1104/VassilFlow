"use client";

import {
  BotIcon,
  FolderIcon,
  Loader2Icon,
  SignalHighIcon,
  SignalLowIcon,
  SignalMediumIcon,
  TriangleAlertIcon,
  UserIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react";

import { useI18n } from "@/core/i18n/hooks";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  formatTokens,
  isWaitingForUser,
  usageModels,
} from "@/core/work-board/board";
import type {
  WorkItem,
  WorkItemPriority,
  WorkUsage,
} from "@/core/work-board/types";
import { cn } from "@/lib/utils";

const PRIORITY_ICONS: Record<WorkItemPriority, LucideIcon> = {
  urgent: TriangleAlertIcon,
  high: SignalHighIcon,
  medium: SignalMediumIcon,
  low: SignalLowIcon,
};

export function PriorityIcon({
  priority,
  className,
}: {
  priority: WorkItemPriority;
  className?: string;
}) {
  const { t } = useI18n();
  const Icon = PRIORITY_ICONS[priority] ?? SignalMediumIcon;
  const label = t.workBoard.card.priority(
    t.workBoard.priorities[priority] ?? priority,
  );
  return (
    <span title={label} className={cn("inline-flex shrink-0", className)}>
      <Icon
        aria-hidden
        className={cn(
          "size-4",
          priority === "urgent" && "text-destructive",
          priority === "high" && "text-foreground",
          (priority === "medium" || priority === "low") &&
            "text-muted-foreground",
        )}
      />
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function AssigneeLabel({
  item,
  name,
}: {
  item: Pick<WorkItem, "assignee_kind">;
  name: string | null;
}) {
  const { t } = useI18n();
  const card = t.workBoard.card;
  if (item.assignee_kind === "user") {
    return (
      <span className="inline-flex min-w-0 items-center gap-1">
        <UserIcon aria-hidden className="size-3.5 shrink-0" />
        <span className="truncate">{card.assignedToYou}</span>
      </span>
    );
  }
  if (!item.assignee_kind || !name) {
    return <span className="truncate">{card.unassigned}</span>;
  }
  const team = item.assignee_kind === "team";
  const Icon = team ? UsersIcon : BotIcon;
  return (
    <span
      className="inline-flex min-w-0 items-center gap-1"
      title={team ? card.assignedToTeam(name) : card.assignedToAgent(name)}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" />
      <span className="sr-only">
        {team ? card.assignedToTeam(name) : card.assignedToAgent(name)}
      </span>
      <span aria-hidden className="truncate">
        {name}
      </span>
    </span>
  );
}

/** "qwen4-local · 52K tokens"; nothing before the item's first run. */
export function UsageLabel({ usage }: { usage: WorkUsage | undefined }) {
  const { t, locale } = useI18n();
  const card = t.workBoard.card;
  const models = usageModels(usage, card.unknownModel);
  if (!usage || !models) return null;
  const label = `${models} · ${card.tokens(formatTokens(usage.total_tokens, locale))}`;
  return (
    <span
      className="text-muted-foreground min-w-0 truncate font-mono text-xs tabular-nums"
      title={label}
    >
      {label}
    </span>
  );
}

export interface WorkItemCardProps {
  item: WorkItem;
  assigneeName: string | null;
  projectName: string | null;
  progress: { done: number; total: number } | null;
  className?: string;
}

/** The visible body of a card, shared by the board and the drag overlay. */
export function WorkItemCardBody({
  item,
  assigneeName,
  projectName,
  progress,
}: WorkItemCardProps) {
  const { t, locale } = useI18n();
  const card = t.workBoard.card;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground font-mono text-xs">
          {item.key}
        </span>
        <PriorityIcon priority={item.priority} className="ml-auto" />
      </div>
      <p className="line-clamp-3 text-sm font-medium break-words">
        {item.title}
      </p>
      {isWaitingForUser(item) && (
        <span className="border-destructive/40 text-destructive w-fit rounded-full border px-2 py-0.5 text-xs font-medium">
          {card.waitingForYou}
        </span>
      )}
      {item.phase && (
        <span className="text-muted-foreground inline-flex items-center gap-1.5 text-xs">
          <Loader2Icon
            aria-hidden
            className="size-3 shrink-0 motion-safe:animate-spin"
          />
          <span className="truncate">{item.phase}</span>
        </span>
      )}
      <div className="text-muted-foreground flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <AssigneeLabel item={item} name={assigneeName} />
        {progress && (
          <span className="tabular-nums">
            {card.subtasks(progress.done, progress.total)}
          </span>
        )}
        {projectName && (
          <span className="inline-flex min-w-0 items-center gap-1">
            <FolderIcon aria-hidden className="size-3.5 shrink-0" />
            <span className="truncate">{projectName}</span>
          </span>
        )}
      </div>
      <UsageLabel usage={item.usage} />
      <span className="text-muted-foreground text-xs">
        {card.updated(formatTimeAgo(item.updated_at, locale))}
      </span>
    </div>
  );
}
