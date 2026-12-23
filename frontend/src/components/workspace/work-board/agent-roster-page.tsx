"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import { formatTimeAgo } from "@/core/utils/datetime";
import {
  formatTokens,
  matchesRosterQuery,
  pathOfWorkItem,
  sortRoster,
  type RosterSort,
} from "@/core/work-board/board";
import { useAgentRoster } from "@/core/work-board/hooks";
import type { RosterAgent } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { phaseLabel } from "./work-item-state";
import { WorkPageFrame } from "./work-page-frame";

function agentChatPath(name: string) {
  return `/workspace/agents/${encodeURIComponent(name)}/chats/new`;
}

function RosterRow({ agent }: { agent: RosterAgent }) {
  const { t, locale } = useI18n();
  const r = t.workBoard.roster;
  const working = agent.state === "working";
  return (
    <tr className="border-b align-top last:border-b-0">
      <td className="max-w-72 py-3 pr-4">
        <Link
          href={agentChatPath(agent.name)}
          className="font-medium underline-offset-2 hover:underline"
          title={r.openAgent(agent.display_name || agent.name)}
        >
          {agent.display_name || agent.name}
        </Link>
        {agent.description && (
          <p className="text-muted-foreground line-clamp-2 text-xs">
            {agent.description}
          </p>
        )}
      </td>
      <td className="py-3 pr-4 whitespace-nowrap">
        <span className="inline-flex items-center gap-2">
          <span
            aria-hidden
            className={cn(
              "size-2 rounded-full",
              working ? "bg-run-completed" : "bg-muted-foreground/40",
            )}
          />
          {working ? r.working : r.idle}
        </span>
      </td>
      <td className="text-muted-foreground py-3 pr-4 font-mono text-xs">
        {agent.model ?? r.defaultModel}
      </td>
      <td className="py-3 pr-4 text-xs">
        {agent.teams.length === 0 ? (
          <span className="text-muted-foreground">{r.none}</span>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {agent.teams.map((team) => (
              <li key={team.team_id}>{r.teamRole(team.team, team.role)}</li>
            ))}
          </ul>
        )}
      </td>
      <td className="py-3 pr-4 text-xs">
        {agent.current_items.length === 0 ? (
          <span className="text-muted-foreground">{r.none}</span>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {agent.current_items.map((item) => (
              <li key={item.id} className="max-w-56 truncate">
                <Link
                  href={pathOfWorkItem(item.id)}
                  className="underline-offset-2 hover:underline"
                >
                  <span className="text-muted-foreground font-mono">
                    {item.key}
                  </span>{" "}
                  {item.title}
                </Link>
                <span className="text-muted-foreground">
                  {" · "}
                  {item.phase
                    ? phaseLabel(item.phase, t)
                    : t.workBoard.columns[item.status]}
                </span>
              </li>
            ))}
          </ul>
        )}
      </td>
      <td className="py-3 pr-4 text-right tabular-nums">{agent.runs}</td>
      <td
        className={cn(
          "py-3 pr-4 text-right tabular-nums",
          agent.failed > 0 ? "text-destructive" : "text-muted-foreground",
        )}
      >
        {agent.failed}
      </td>
      <td className="text-muted-foreground py-3 pr-4 text-xs whitespace-nowrap">
        {agent.last_run_at ? formatTimeAgo(agent.last_run_at, locale) : r.never}
      </td>
      <td className="text-muted-foreground py-3 text-right font-mono text-xs tabular-nums">
        {formatTokens(agent.total_tokens, locale)}
      </td>
    </tr>
  );
}

function RosterContent() {
  const { t } = useI18n();
  const r = t.workBoard.roster;
  const roster = useAgentRoster();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<RosterSort>("last_activity");
  const agents = useMemo(
    () =>
      sortRoster(
        (roster.data?.agents ?? []).filter((agent) =>
          matchesRosterQuery(agent, search),
        ),
        sort,
      ),
    [roster.data, search, sort],
  );

  if (roster.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2 text-sm">
        <p className="text-destructive">
          {t.workBoard.loadFailed}{" "}
          {roster.error instanceof Error ? roster.error.message : null}
        </p>
        <Button variant="outline" size="sm" onClick={() => roster.refetch()}>
          {t.workBoard.retry}
        </Button>
      </div>
    );
  }
  if (roster.isPending) {
    return <Skeleton className="h-64 w-full" />;
  }
  if ((roster.data?.agents ?? []).length === 0) {
    return (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{r.emptyTitle}</EmptyTitle>
          <EmptyDescription>{r.emptyDescription}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button asChild variant="outline">
            <Link href="/workspace/agents/new">{r.createAgent}</Link>
          </Button>
        </EmptyContent>
      </Empty>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          type="search"
          className="max-w-xs"
          aria-label={r.search}
          placeholder={r.search}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Select value={sort} onValueChange={(v) => setSort(v as RosterSort)}>
          <SelectTrigger className="w-44" aria-label={r.sortLabel}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="last_activity">{r.sortLastActivity}</SelectItem>
            <SelectItem value="runs">{r.sortRuns}</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {agents.length === 0 ? (
        <p role="status" className="text-muted-foreground text-sm">
          {r.noMatches}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border px-4">
          <table
            className="w-full min-w-[56rem] text-sm"
            aria-label={r.tableLabel}
          >
            <thead>
              <tr className="text-muted-foreground border-b text-left text-xs">
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.agent}
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.state}
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.model}
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.teams}
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.current}
                </th>
                <th scope="col" className="py-2 pr-4 text-right font-medium">
                  {r.columns.runs}
                </th>
                <th scope="col" className="py-2 pr-4 text-right font-medium">
                  {r.columns.failed}
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  {r.columns.lastActivity}
                </th>
                <th scope="col" className="py-2 text-right font-medium">
                  {r.columns.tokens}
                </th>
              </tr>
            </thead>
            <tbody>
              {agents.map((agent) => (
                <RosterRow key={agent.name} agent={agent} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function AgentRosterPage() {
  const { t } = useI18n();
  return (
    <WorkPageFrame
      title={t.workBoard.sections.agents}
      description={t.workBoard.roster.description}
    >
      <RosterContent />
    </WorkPageFrame>
  );
}
