"use client";

import {
  CopyIcon,
  DownloadIcon,
  InfoIcon,
  MessageSquareIcon,
  MoreHorizontalIcon,
  PencilIcon,
  PinIcon,
  PinOffIcon,
  PlusIcon,
  Trash2Icon,
  TriangleAlertIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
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
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import {
  WorkspacePage,
  WorkspacePageHeading,
} from "@/components/workspace/workspace-page";
import {
  type AgentRow,
  type AgentSort,
  type AgentStateFilter,
  buildAgentRows,
  type CatalogAgent,
  changeEach,
  exportAgentPackage,
  FILTER_ANY,
  FILTER_NONE,
  filterAgentRows,
  isSafeAgentLaunchPath,
  retainAvailablePinnedAgentIds,
  sortAgentRows,
  toggleAgentPin,
  useAgentPins,
  useAgents,
} from "@/core/agents";
import { useAuth } from "@/core/auth/AuthProvider";
import { useWorkBoardFeature } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";
import { useModels } from "@/core/models/hooks";
import {
  modelSource as sourceOf,
  type ModelSource,
} from "@/core/models/source";
import { formatTimeAgo } from "@/core/utils/datetime";
import { formatTokens, pathOfWorkItem } from "@/core/work-board/board";
import { useAgentRoster, useAgentTeams } from "@/core/work-board/hooks";
import type { RosterAgent } from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { ModelSourceBadge } from "../model-source";
import { phaseLabel } from "../work-board/work-item-state";
import { WorkPageFrame } from "../work-board/work-page-frame";

import {
  AddToTeamDialog,
  ChangeModelDialog,
  DeleteAgentsDialog,
} from "./agent-bulk-dialogs";
import { agentErrorText } from "./agent-error";
import { AGENTS_PATH } from "./agent-form";
import { AgentImportButton } from "./agent-import";
import { AgentProfileSheet } from "./agent-profile-sheet";

type BulkAction = "model" | "team" | "delete";

async function downloadPackage(name: string) {
  const agentPackage = await exportAgentPackage(name);
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(agentPackage, null, 2)], {
      type: "application/json",
    }),
  );
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${name}.vassilflow-agent.json`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

function CurrentWork({ roster }: { roster: RosterAgent | null }) {
  const { t } = useI18n();
  const r = t.workBoard.roster;
  const working = roster?.state === "working";
  return (
    <div className="flex flex-col gap-0.5 text-xs">
      <span className="inline-flex items-center gap-2">
        <span
          aria-hidden
          className={cn(
            "size-2 shrink-0 rounded-full",
            working ? "bg-run-completed" : "bg-muted-foreground/40",
          )}
        />
        {working ? r.working : r.idle}
      </span>
      {(roster?.current_items ?? []).map((item) => (
        <span key={item.id} className="max-w-56 truncate">
          <Link
            href={pathOfWorkItem(item.id)}
            className="underline-offset-2 hover:underline"
            title={item.title}
          >
            <span className="text-muted-foreground font-mono">{item.key}</span>{" "}
            {item.title}
          </Link>
          <span className="text-muted-foreground">
            {" · "}
            {item.phase
              ? phaseLabel(item.phase, t)
              : t.workBoard.columns[item.status]}
          </span>
        </span>
      ))}
    </div>
  );
}

function ManagedRow({
  row,
  board,
  selectable,
  selected,
  modelName,
  modelSource,
  onSelect,
  onPin,
  onDetails,
  onExport,
  onDelete,
}: {
  row: AgentRow;
  board: boolean;
  selectable: boolean;
  selected: boolean;
  modelName: string;
  modelSource: ModelSource | null;
  onSelect: (selected: boolean) => void;
  onPin: () => void;
  onDetails: () => void;
  onExport: () => void;
  onDelete: () => void;
}) {
  const { t, locale } = useI18n();
  const m = t.agents.manage;
  const router = useRouter();
  const { agent, roster } = row;
  const { product } = agent;
  const editable = product.management.can_edit;
  const name = product.display_name;
  const path = isSafeAgentLaunchPath(product.launch.path)
    ? product.launch.path
    : null;
  const launchable = path !== null && product.status !== "unavailable";
  return (
    <tr
      className={cn(
        "border-b align-top last:border-b-0",
        selected && "bg-muted/50",
      )}
    >
      {selectable && (
        <td className="w-8 py-3 pl-4">
          {editable && (
            <input
              type="checkbox"
              className="mt-0.5 size-4"
              aria-label={m.select(name)}
              checked={selected}
              onChange={(event) => onSelect(event.target.checked)}
            />
          )}
        </td>
      )}
      <td className="max-w-80 min-w-56 py-3 pr-4 pl-4">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          {row.pinned && (
            <PinIcon
              role="img"
              aria-label={t.agents.pinned}
              className="text-muted-foreground size-3.5 shrink-0 fill-current"
            />
          )}
          {launchable ? (
            <Link
              href={path}
              className="font-medium underline-offset-2 hover:underline"
              title={t.workBoard.roster.openAgent(name)}
            >
              {name}
            </Link>
          ) : (
            <span className="font-medium">{name}</span>
          )}
          {product.origin !== "personal" && (
            <Badge variant="outline">
              {product.origin === "builtin"
                ? t.agents.originBuiltin
                : t.agents.originTeam}
            </Badge>
          )}
          {product.status === "degraded" && (
            <Badge variant="outline">
              <TriangleAlertIcon />
              {t.agents.statusDegraded}
            </Badge>
          )}
        </div>
        <p
          className="text-muted-foreground line-clamp-2 text-xs"
          title={agent.description || undefined}
        >
          {agent.description || m.noDescription}
        </p>
        {row.attention.length > 0 && (
          <ul className="mt-1 flex flex-col gap-0.5 text-xs">
            {row.attention.map((reason) => (
              <li key={reason} className="flex items-start gap-1">
                <TriangleAlertIcon
                  role="img"
                  aria-label={m.attention}
                  className="mt-0.5 size-3 shrink-0"
                />
                {m.attentionReasons[reason]}
              </li>
            ))}
          </ul>
        )}
      </td>
      {board && (
        <td className="py-3 pr-4 text-xs">
          {roster && roster.teams.length > 0 ? (
            <ul className="flex flex-col gap-0.5">
              {roster.teams.map((team) => (
                <li key={team.team_id}>
                  {/* The server says "member" when the team gives no role. */}
                  {team.role === "member"
                    ? team.team
                    : t.workBoard.roster.teamRole(
                        team.team,
                        team.role === "lead"
                          ? t.workBoard.teams.lead
                          : team.role === "reviewer"
                            ? t.workBoard.teams.reviewer
                            : team.role,
                      )}
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-muted-foreground">
              {t.workBoard.roster.none}
            </span>
          )}
        </td>
      )}
      <td className="text-muted-foreground py-3 pr-4 text-xs whitespace-nowrap">
        <span className="inline-flex items-center gap-2">
          {modelName}
          <ModelSourceBadge source={modelSource} />
        </span>
      </td>
      {board && (
        <>
          <td className="py-3 pr-4">
            {roster ? (
              <CurrentWork roster={roster} />
            ) : (
              <span className="text-muted-foreground text-xs">
                {t.workBoard.roster.none}
              </span>
            )}
          </td>
          <td className="py-3 pr-4 text-xs whitespace-nowrap">
            {roster ? (
              <>
                <p className="text-sm tabular-nums">
                  {roster.runs}
                  {roster.failed > 0 && (
                    <span className="text-destructive">
                      {" "}
                      ({m.failedRuns(roster.failed)})
                    </span>
                  )}
                </p>
                <p className="text-muted-foreground">
                  {roster.last_run_at
                    ? `${formatTimeAgo(roster.last_run_at, locale)} · ${m.tokens(formatTokens(roster.total_tokens, locale))}`
                    : t.workBoard.roster.never}
                </p>
              </>
            ) : (
              <span className="text-muted-foreground">
                {t.workBoard.roster.none}
              </span>
            )}
          </td>
        </>
      )}
      <td className="w-20 py-2 pr-4">
        <div className="flex justify-end gap-1">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={t.workBoard.roster.openAgent(name)}
            disabled={!launchable}
            onClick={() => path && router.push(path)}
          >
            <MessageSquareIcon />
          </Button>
          <DropdownMenu modal={false}>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label={m.menu(name)}>
                <MoreHorizontalIcon />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {editable ? (
                <>
                  <DropdownMenuItem asChild>
                    <Link
                      href={`${AGENTS_PATH}/${encodeURIComponent(agent.name)}/edit`}
                    >
                      <PencilIcon />
                      {m.edit}
                    </Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link
                      href={`${AGENTS_PATH}/new?copy=${encodeURIComponent(agent.name)}`}
                    >
                      <CopyIcon />
                      {m.copy}
                    </Link>
                  </DropdownMenuItem>
                </>
              ) : (
                <DropdownMenuItem onSelect={onDetails}>
                  <InfoIcon />
                  {m.details}
                </DropdownMenuItem>
              )}
              <DropdownMenuItem onSelect={onPin}>
                {row.pinned ? <PinOffIcon /> : <PinIcon />}
                {row.pinned ? m.unpin : m.pin}
              </DropdownMenuItem>
              {editable && (
                <DropdownMenuItem onSelect={onExport}>
                  <DownloadIcon />
                  {m.export}
                </DropdownMenuItem>
              )}
              {product.management.can_delete && (
                <>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem variant="destructive" onSelect={onDelete}>
                    <Trash2Icon />
                    {t.agents.delete}
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </td>
    </tr>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger
        className="max-w-52 *:data-[slot=select-value]:truncate"
        aria-label={label}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/**
 * Every agent of the user in one table, at both addresses. What comes from the
 * work board (teams, current work, runs) shows only while the board is on.
 */
export function AgentManager({ inWork = false }: { inWork?: boolean }) {
  const { t } = useI18n();
  const m = t.agents.manage;
  const r = t.workBoard.roster;
  const { user } = useAuth();
  const {
    agents,
    customAgentManagementEnabled: manage,
    isLoading,
    error,
  } = useAgents();
  const { enabled: board, isLoading: featureLoading } = useWorkBoardFeature();
  const roster = useAgentRoster({ enabled: board });
  const teams = useAgentTeams({ enabled: board }).data ?? [];
  const { models } = useModels();
  const { pinnedIds, updatePinnedIds } = useAgentPins(user?.id ?? "anonymous");

  const [query, setQuery] = useState("");
  const [pickedTeam, setTeam] = useState<string>(FILTER_ANY);
  const [pickedModel, setModel] = useState<string>(FILTER_ANY);
  const [state, setState] = useState<AgentStateFilter>(FILTER_ANY);
  const [pickedSort, setSort] = useState<AgentSort>("last_activity");
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [details, setDetails] = useState<CatalogAgent | null>(null);
  const [action, setAction] = useState<{
    kind: BulkAction;
    rows: AgentRow[];
  } | null>(null);

  const title = inWork ? t.workBoard.sections.agents : t.agents.title;
  useEffect(() => {
    if (!inWork) document.title = `${title} - ${t.pages.appName}`;
  }, [inWork, t.pages.appName, title]);

  const activePins = useMemo(
    () => retainAvailablePinnedAgentIds(pinnedIds, agents),
    [agents, pinnedIds],
  );
  const rows = useMemo(
    () =>
      buildAgentRows(agents, {
        roster: roster.data?.agents ?? [],
        models:
          models.length > 0 ? new Set(models.map((one) => one.name)) : null,
        pinnedIds: activePins,
      }),
    [activePins, agents, models, roster.data],
  );
  const modelNames = useMemo(
    () =>
      new Map(models.map((one) => [one.name, one.display_name || one.name])),
    [models],
  );
  const usedModels = useMemo(
    () =>
      [...new Set(agents.map((agent) => agent.model))]
        .filter((name): name is string => !!name)
        .sort(),
    [agents],
  );
  // A choice whose team or model is gone would hide every agent for no visible reason.
  const team =
    board &&
    (pickedTeam === FILTER_NONE || teams.some((one) => one.id === pickedTeam))
      ? pickedTeam
      : FILTER_ANY;
  const model =
    pickedModel === FILTER_NONE || usedModels.includes(pickedModel)
      ? pickedModel
      : FILTER_ANY;
  const sort = board ? pickedSort : "name";
  const shown = useMemo(
    () =>
      sortAgentRows(filterAgentRows(rows, { query, team, model, state }), sort),
    [model, query, rows, sort, state, team],
  );
  const selectable = shown.filter(
    (row) => row.agent.product.management.can_edit,
  );
  // Only what the list shows is changed, so a filter never leaves a hidden agent chosen.
  const chosen = selectable.filter((row) => picked.has(row.agent.name));
  const attention = rows.filter((row) => row.attention.length > 0).length;

  function togglePin(agent: CatalogAgent) {
    const result = toggleAgentPin(activePins, agent.product.id);
    if (!result.changed && result.reason === "limit") {
      toast.error(t.agents.pinLimitReached);
      return;
    }
    updatePinnedIds(result.ids);
  }

  async function exportRows(targets: AgentRow[]) {
    const result = await changeEach(targets, (row) =>
      downloadPackage(row.agent.name),
    );
    if (result.done.length > 0) toast.success(t.agents.exportSuccess);
    for (const { item, error: reason } of result.failed)
      toast.error(
        `${item.agent.product.display_name}: ${agentErrorText(reason, t)}`,
      );
  }

  function clearFilters() {
    setQuery("");
    setTeam(FILTER_ANY);
    setModel(FILTER_ANY);
    setState(FILTER_ANY);
  }

  const createButton = (
    <Button asChild>
      <Link href={`${AGENTS_PATH}/new`}>
        <PlusIcon />
        {t.agents.form.createTitle}
      </Link>
    </Button>
  );
  const actions = manage && (
    <div className="flex max-w-full flex-wrap items-center gap-2">
      <AgentImportButton />
      {createButton}
    </div>
  );

  const body =
    isLoading || featureLoading ? (
      <Skeleton className="h-64 w-full" />
    ) : error ? (
      <p role="alert" className="text-destructive text-sm">
        {t.agents.form.loadFailed} {error.message}
      </p>
    ) : agents.length === 0 ? (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{t.agents.emptyTitle}</EmptyTitle>
          <EmptyDescription>
            {manage
              ? t.agents.emptyDescription
              : t.agents.nameStepApiDisabledError}
          </EmptyDescription>
        </EmptyHeader>
        {manage && (
          <EmptyContent>
            <Button asChild variant="outline">
              <Link href={`${AGENTS_PATH}/new`}>
                {t.agents.form.createTitle}
              </Link>
            </Button>
          </EmptyContent>
        )}
      </Empty>
    ) : (
      <div className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Input
            type="search"
            className="w-full sm:max-w-xs"
            aria-label={t.agents.searchPlaceholder}
            placeholder={t.agents.searchPlaceholder}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          {board && (
            <FilterSelect
              label={m.teamFilter}
              value={team}
              onChange={setTeam}
              options={[
                { value: FILTER_ANY, label: m.teamAll },
                { value: FILTER_NONE, label: m.teamNone },
                ...teams.map((one) => ({ value: one.id, label: one.name })),
              ]}
            />
          )}
          <FilterSelect
            label={m.modelFilter}
            value={model}
            onChange={setModel}
            options={[
              { value: FILTER_ANY, label: m.modelAll },
              { value: FILTER_NONE, label: r.defaultModel },
              ...usedModels.map((name) => ({
                value: name,
                label: modelNames.get(name) ?? name,
              })),
            ]}
          />
          <FilterSelect
            label={m.stateFilter}
            value={state}
            onChange={(value) => setState(value as AgentStateFilter)}
            options={[
              { value: FILTER_ANY, label: m.stateAll },
              ...(board ? [{ value: "working", label: m.stateWorking }] : []),
              { value: "attention", label: m.stateAttention },
            ]}
          />
          {board && (
            <FilterSelect
              label={r.sortLabel}
              value={sort}
              onChange={(value) => setSort(value as AgentSort)}
              options={[
                { value: "last_activity", label: r.sortLastActivity },
                { value: "runs", label: r.sortRuns },
                { value: "name", label: m.sortName },
              ]}
            />
          )}
        </div>

        <p role="status" className="text-muted-foreground text-sm">
          {shown.length === rows.length
            ? m.count(rows.length, attention)
            : t.agents.resultCount(shown.length)}
        </p>
        {board && roster.isError && (
          <div role="alert" className="flex items-center gap-2 text-sm">
            <span className="text-destructive">{m.rosterFailed}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void roster.refetch()}
            >
              {t.workBoard.retry}
            </Button>
          </div>
        )}
        {chosen.length > 0 && (
          <div
            role="toolbar"
            aria-label={m.selected(chosen.length)}
            className="bg-muted/50 flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2"
          >
            <span className="mr-2 text-sm font-medium">
              {m.selected(chosen.length)}
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setAction({ kind: "model", rows: chosen })}
            >
              {m.changeModel}
            </Button>
            {board && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setAction({ kind: "team", rows: chosen })}
              >
                {m.addToTeam}
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => void exportRows(chosen)}
            >
              {m.export}
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="text-destructive"
              onClick={() => setAction({ kind: "delete", rows: chosen })}
            >
              {t.agents.delete}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setPicked(new Set())}
            >
              {m.clearSelection}
            </Button>
          </div>
        )}

        {shown.length === 0 ? (
          <Empty className="border border-dashed">
            <EmptyHeader>
              <EmptyTitle>{t.agents.noMatchesTitle}</EmptyTitle>
              <EmptyDescription>
                {t.agents.noMatchesDescription}
              </EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button variant="outline" onClick={clearFilters}>
                {t.agents.clearSearch}
              </Button>
            </EmptyContent>
          </Empty>
        ) : (
          <div className="overflow-x-auto rounded-lg border">
            <table
              className={cn("w-full text-sm", board && "min-w-[56rem]")}
              aria-label={m.tableLabel}
            >
              <thead>
                <tr className="text-muted-foreground border-b text-left text-xs">
                  {manage && (
                    <th scope="col" className="w-8 py-2 pl-4">
                      <input
                        type="checkbox"
                        className="size-4 align-middle"
                        aria-label={m.selectAll}
                        disabled={selectable.length === 0}
                        checked={
                          chosen.length > 0 &&
                          chosen.length === selectable.length
                        }
                        ref={(input) => {
                          if (input)
                            input.indeterminate =
                              chosen.length > 0 &&
                              chosen.length < selectable.length;
                        }}
                        onChange={(event) =>
                          setPicked(
                            new Set(
                              event.target.checked
                                ? selectable.map((row) => row.agent.name)
                                : [],
                            ),
                          )
                        }
                      />
                    </th>
                  )}
                  <th scope="col" className="py-2 pr-4 pl-4 font-medium">
                    {m.columns.agent}
                  </th>
                  {board && (
                    <th scope="col" className="py-2 pr-4 font-medium">
                      {m.columns.teams}
                    </th>
                  )}
                  <th scope="col" className="py-2 pr-4 font-medium">
                    {m.columns.model}
                  </th>
                  {board && (
                    <>
                      <th scope="col" className="py-2 pr-4 font-medium">
                        {m.columns.current}
                      </th>
                      <th scope="col" className="py-2 pr-4 font-medium">
                        {m.columns.runs}
                      </th>
                    </>
                  )}
                  <th scope="col" className="py-2 pr-4">
                    <span className="sr-only">{m.columns.actions}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((row) => (
                  <ManagedRow
                    key={row.agent.product.id}
                    row={row}
                    board={board}
                    selectable={manage}
                    selected={chosen.includes(row)}
                    modelName={
                      row.agent.model
                        ? (modelNames.get(row.agent.model) ?? row.agent.model)
                        : r.defaultModel
                    }
                    modelSource={sourceOf(
                      row.agent.model
                        ? models.find((one) => one.name === row.agent.model)
                        : models[0],
                    )}
                    onSelect={(on) =>
                      setPicked((current) => {
                        const next = new Set(current);
                        if (on) next.add(row.agent.name);
                        else next.delete(row.agent.name);
                        return next;
                      })
                    }
                    onPin={() => togglePin(row.agent)}
                    onDetails={() => setDetails(row.agent)}
                    onExport={() => void exportRows([row])}
                    onDelete={() => setAction({ kind: "delete", rows: [row] })}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    );

  const close = () => setAction(null);
  const dialogs = (
    <>
      <AgentProfileSheet
        agent={details}
        open={details !== null}
        pinned={details !== null && activePins.includes(details.product.id)}
        onOpenChange={(open) => !open && setDetails(null)}
        onTogglePin={togglePin}
      />
      {action?.kind === "model" && (
        <ChangeModelDialog rows={action.rows} models={models} onClose={close} />
      )}
      {action?.kind === "team" && (
        <AddToTeamDialog rows={action.rows} teams={teams} onClose={close} />
      )}
      {action?.kind === "delete" && (
        <DeleteAgentsDialog rows={action.rows} teams={teams} onClose={close} />
      )}
    </>
  );
  const description = manage
    ? t.agents.description
    : t.agents.catalogDescription;

  if (inWork)
    return (
      <WorkPageFrame title={title} description={description} actions={actions}>
        {body}
        {dialogs}
      </WorkPageFrame>
    );
  return (
    <WorkspaceContainer>
      <WorkspaceHeader />
      <WorkspaceBody>
        <WorkspacePage className="min-h-0 flex-1">
          <WorkspacePageHeading
            title={title}
            description={description}
            actions={actions}
          />
          {body}
          {dialogs}
        </WorkspacePage>
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}
