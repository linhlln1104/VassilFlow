"use client";

import {
  BotIcon,
  FolderIcon,
  SignalHighIcon,
  SignalLowIcon,
  SignalMediumIcon,
  TriangleAlertIcon,
  UserIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react";

import { Progress } from "@/components/ui/progress";
import { useI18n } from "@/core/i18n/hooks";
import { useModels } from "@/core/models/hooks";
import { countSources } from "@/core/models/source";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  formatTokens,
  isFinished,
  isItemActive,
  openErrors,
  usageModels,
  waitOf,
  workAttempts,
} from "@/core/work-board/board";
import type {
  WorkItem,
  WorkItemPriority,
  WorkUsage,
} from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { ModelSourceBadge } from "../model-source";

import { latestAttemptSummary } from "./work-item-attempts";
import { WorkStateBadge } from "./work-item-state";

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

/** "OpenAI · GPT-6 Luna · 52K tokens"; nothing before the item's first run. */
export function UsageLabel({ usage }: { usage: WorkUsage | undefined }) {
  const { t, locale } = useI18n();
  const card = t.workBoard.card;
  const { models: catalog } = useModels();
  const names = usageModels(usage);
  if (!usage || !names) return null;
  const used = names.map((name) => {
    const model = catalog.find((one) => one.name === name);
    return model?.display_name ?? name ?? card.unknownModel;
  });
  const label = `${used.join(", ")} · ${card.tokens(formatTokens(usage.total_tokens, locale))}`;
  const known = names.filter((name) => name !== null);
  return (
    <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
      {known.length > 0 &&
        countSources(known, catalog).map(({ source }) => (
          <ModelSourceBadge key={source.provider ?? ""} source={source} />
        ))}
      <span
        className="text-muted-foreground min-w-0 truncate text-xs tabular-nums"
        title={label}
      >
        {label}
      </span>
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
  // Small points stay on the opened card, so that they bother nobody here.
  const errors = item.status === "done" ? openErrors(item) : 0;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      {/* The end of this row belongs to the card's menu. */}
      <div className="flex items-center gap-2 pr-7">
        <span className="text-muted-foreground font-mono text-xs">
          {item.key}
        </span>
        <PriorityIcon priority={item.priority} />
      </div>
      <p className="line-clamp-3 text-sm font-medium break-words">
        {item.title}
      </p>
      {progress && !isFinished(item) && (
        <Progress
          aria-hidden
          className="h-1"
          value={(progress.done / progress.total) * 100}
        />
      )}
      {/* The column says the rest. */}
      {(item.status === "blocked" || isItemActive(item)) && (
        <WorkStateBadge item={item} />
      )}
      {errors > 0 && (
        <span className="text-xs font-medium">
          {t.workBoard.follow.openErrors(errors)}
        </span>
      )}
      <div className="text-muted-foreground flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <AssigneeLabel item={item} name={assigneeName} />
        {item.follows && <span>{t.workBoard.follow.of(item.follows.key)}</span>}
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

export interface WorkSubtaskCardProps {
  item: WorkItem;
  parent: Pick<WorkItem, "key" | "status" | "waiting_on">;
  assigneeName: string | null;
  /** The unfinished subtasks this one waits for. */
  after: readonly Pick<WorkItem, "key">[];
  agentNames: ReadonlyMap<string, string>;
}

/** The smaller body of a subtask's card: whose part it is and how far it got. */
export function WorkSubtaskCardBody({
  item,
  parent,
  assigneeName,
  after,
  agentNames,
}: WorkSubtaskCardProps) {
  const { t } = useI18n();
  const w = t.workBoard;
  // The badge already tells of a first attempt that is still running.
  const latest =
    workAttempts(item.history).length > 0
      ? latestAttemptSummary(item, agentNames, t)
      : null;
  const next =
    item.status !== "todo"
      ? null
      : waitOf(parent) === "approval"
        ? w.card.afterApproval(parent.key)
        : after.length > 0
          ? w.card.waitsFor(after.map((other) => other.key).join(", "))
          : null;
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span className="text-muted-foreground text-xs">
        <span className="font-mono">{item.key}</span>
        {" · "}
        {w.card.partOf(parent.key)}
      </span>
      <p className="line-clamp-2 text-sm break-words">{item.title}</p>
      {/* A finished one stands next to its open item, not in its own column. */}
      {(item.status === "blocked" ||
        isItemActive(item) ||
        (item.status === "done" && !isFinished(parent))) && (
        <WorkStateBadge item={item} />
      )}
      <div className="text-muted-foreground flex min-w-0 flex-col gap-1 text-xs">
        <AssigneeLabel item={item} name={assigneeName} />
        {(next ?? latest) && <span>{next ?? latest}</span>}
      </div>
      <UsageLabel usage={item.usage} />
    </div>
  );
}
