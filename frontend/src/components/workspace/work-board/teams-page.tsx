"use client";

import {
  CrownIcon,
  PencilIcon,
  PlusIcon,
  ShieldCheckIcon,
  Trash2Icon,
  XIcon,
} from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import { useModels } from "@/core/models/hooks";
import { countSources } from "@/core/models/source";
import type { Model } from "@/core/models/types";
import { NONE_VALUE } from "@/core/work-board/board";
import {
  useAgentRoster,
  useAgentTeams,
  useDeleteAgentTeam,
  useSaveAgentTeam,
} from "@/core/work-board/hooks";
import type { AgentTeam } from "@/core/work-board/types";

import { ModelSourceBadge } from "../model-source";

import {
  agentNameMap,
  agentOptions,
  type AgentOption,
} from "./use-work-lookups";
import { WorkPageFrame } from "./work-page-frame";
import { AgentSelect, Field } from "./work-pickers";

type TeamDialogRequest = { mode: "create" } | { mode: "edit"; team: AgentTeam };

interface MemberRow {
  key: number;
  agent: string;
  role: string;
}

function errorDescription(error: unknown): string | undefined {
  return error instanceof Error ? error.message : undefined;
}

function TeamForm({
  team,
  agents,
  onCancel,
  onSaved,
}: {
  team: AgentTeam | null;
  agents: readonly AgentOption[];
  onCancel: () => void;
  onSaved: () => void;
}) {
  const { t } = useI18n();
  const tt = t.workBoard.teams;
  const save = useSaveAgentTeam();
  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const [name, setName] = useState(team?.name ?? "");
  const [description, setDescription] = useState(team?.description ?? "");
  const [lead, setLead] = useState(team?.lead_agent ?? "");
  const [reviewer, setReviewer] = useState(team?.reviewer_agent ?? NONE_VALUE);
  const [nextKey, setNextKey] = useState(team?.members.length ?? 0);
  const [members, setMembers] = useState<MemberRow[]>(
    () =>
      team?.members.map((member, index) => ({
        key: index,
        agent: member.agent,
        role: member.role,
      })) ?? [],
  );

  const updateMember = (key: number, patch: Partial<MemberRow>) =>
    setMembers((rows) =>
      rows.map((row) => (row.key === key ? { ...row, ...patch } : row)),
    );

  const addMember = () => {
    setMembers((rows) => [...rows, { key: nextKey, agent: "", role: "" }]);
    setNextKey((key) => key + 1);
  };

  const filledMembers = members.filter((row) => row.agent);
  const valid = name.trim().length > 0 && lead.length > 0;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!valid || save.isPending) return;
    save.mutate(
      {
        teamId: team?.id ?? null,
        payload: {
          name: name.trim(),
          description: description.trim(),
          lead_agent: lead,
          reviewer_agent: reviewer === NONE_VALUE ? null : reviewer,
          members: filledMembers.map((row) => ({
            agent: row.agent,
            role: row.role.trim(),
          })),
        },
      },
      {
        onSuccess: () => {
          toast.success(tt.saved);
          onSaved();
        },
        onError: (error) =>
          toast.error(tt.saveFailed, { description: errorDescription(error) }),
      },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field id={id("name")} label={tt.name}>
        <Input
          id={id("name")}
          value={name}
          required
          autoFocus
          maxLength={128}
          placeholder={tt.namePlaceholder}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <Field id={id("description")} label={tt.descriptionLabel}>
        <Textarea
          id={id("description")}
          value={description}
          rows={2}
          maxLength={4000}
          placeholder={tt.descriptionPlaceholder}
          onChange={(event) => setDescription(event.target.value)}
        />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id={id("lead")} label={tt.lead}>
          <AgentSelect
            id={id("lead")}
            value={lead}
            onChange={setLead}
            agents={agents}
            placeholder={tt.leadPlaceholder}
          />
        </Field>
        <Field id={id("reviewer")} label={tt.reviewer}>
          <AgentSelect
            id={id("reviewer")}
            value={reviewer}
            onChange={setReviewer}
            agents={agents}
            noneLabel={tt.noReviewer}
          />
        </Field>
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1.5 text-sm font-medium">{tt.members}</legend>
        {members.length === 0 && (
          <p className="text-muted-foreground text-xs">{tt.noMembers}</p>
        )}
        {members.map((row, index) => (
          <div
            key={row.key}
            className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-2"
          >
            <AgentSelect
              id={id(`member-${row.key}`)}
              value={row.agent}
              onChange={(agent) => updateMember(row.key, { agent })}
              agents={agents.filter(
                (agent) =>
                  agent.name === row.agent ||
                  !members.some((other) => other.agent === agent.name),
              )}
              placeholder={tt.memberAgent}
              ariaLabel={`${tt.memberAgent} ${index + 1}`}
            />
            <Input
              value={row.role}
              maxLength={300}
              aria-label={`${tt.memberRole} ${index + 1}`}
              placeholder={tt.rolePlaceholder}
              onChange={(event) =>
                updateMember(row.key, { role: event.target.value })
              }
            />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={tt.removeMember(index + 1)}
              onClick={() =>
                setMembers((rows) =>
                  rows.filter((other) => other.key !== row.key),
                )
              }
            >
              <XIcon />
            </Button>
          </div>
        ))}
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="w-fit"
          disabled={members.length >= 20 || members.length >= agents.length}
          onClick={addMember}
        >
          <PlusIcon />
          {tt.addMember}
        </Button>
      </fieldset>
      <DialogFooter>
        <Button
          type="button"
          variant="outline"
          onClick={onCancel}
          disabled={save.isPending}
        >
          {t.common.cancel}
        </Button>
        <Button type="submit" disabled={!valid || save.isPending}>
          {save.isPending ? tt.saving : tt.save}
        </Button>
      </DialogFooter>
    </form>
  );
}

function DeleteTeamDialog({
  team,
  onOpenChange,
}: {
  team: AgentTeam | null;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useI18n();
  const tt = t.workBoard.teams;
  const remove = useDeleteAgentTeam();
  return (
    <Dialog open={team !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{team ? tt.deleteTitle(team.name) : ""}</DialogTitle>
          <DialogDescription>{tt.deleteBody}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={remove.isPending}
          >
            {t.common.cancel}
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending || !team}
            onClick={() => {
              if (!team) return;
              remove.mutate(team.id, {
                onSuccess: () => {
                  toast.success(tt.deleted);
                  onOpenChange(false);
                },
                onError: (error) =>
                  toast.error(tt.deleteFailed, {
                    description: errorDescription(error),
                  }),
              });
            }}
          >
            {remove.isPending ? tt.deleting : t.common.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TeamCard({
  team,
  agentNames,
  agentModels,
  models,
  onEdit,
  onDelete,
}: {
  team: AgentTeam;
  agentNames: ReadonlyMap<string, string>;
  agentModels: ReadonlyMap<string, string | null | undefined>;
  models: readonly Model[];
  onEdit: () => void;
  onDelete: () => void;
}) {
  const { t } = useI18n();
  const tt = t.workBoard.teams;
  const nameOf = (agent: string) => agentNames.get(agent) ?? agent;
  // The source of the model that the agent itself is set to.
  const sourceOf = (agent: string) => (
    <ModelSourceBadge
      source={countSources([agentModels.get(agent)], models)[0]?.source ?? null}
    />
  );
  const everybody = new Set([
    team.lead_agent,
    ...(team.reviewer_agent ? [team.reviewer_agent] : []),
    ...team.members.map((member) => member.agent),
  ]);
  const sources = countSources(
    [...everybody].map((agent) => agentModels.get(agent)),
    models,
  );
  return (
    <li className="bg-card flex flex-col gap-3 rounded-lg border p-4">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <h2 className="truncate font-medium">{team.name}</h2>
          {team.description && (
            <p className="text-muted-foreground line-clamp-2 text-sm">
              {team.description}
            </p>
          )}
          {sources.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <span className="text-muted-foreground text-xs">
                {tt.sources(everybody.size, sources.length)}
              </span>
              {sources.map(({ source, count }) => (
                <ModelSourceBadge
                  key={source.provider ?? ""}
                  source={source}
                  count={count}
                />
              ))}
            </div>
          )}
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label={tt.edit(team.name)}
          onClick={onEdit}
        >
          <PencilIcon />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label={tt.delete(team.name)}
          onClick={onDelete}
        >
          <Trash2Icon />
        </Button>
      </div>
      <dl className="flex flex-col gap-1.5 text-sm">
        <div className="flex items-center gap-2">
          <CrownIcon aria-hidden className="text-muted-foreground size-4" />
          <dt className="text-muted-foreground">{tt.lead}</dt>
          <dd className="truncate">{nameOf(team.lead_agent)}</dd>
          {sourceOf(team.lead_agent)}
        </div>
        <div className="flex items-center gap-2">
          <ShieldCheckIcon
            aria-hidden
            className="text-muted-foreground size-4"
          />
          <dt className="text-muted-foreground">{tt.reviewer}</dt>
          <dd className="truncate">
            {team.reviewer_agent ? nameOf(team.reviewer_agent) : tt.noReviewer}
          </dd>
          {team.reviewer_agent && sourceOf(team.reviewer_agent)}
        </div>
      </dl>
      <div className="flex flex-col gap-1">
        <p className="text-muted-foreground text-xs">
          {tt.memberCount(team.members.length)}
        </p>
        {team.members.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {team.members.map((member) => (
              <li
                key={member.agent}
                className="bg-secondary inline-flex items-center gap-1.5 rounded-lg px-2 py-0.5 text-xs"
              >
                {nameOf(member.agent)}
                {member.role && (
                  <span className="text-muted-foreground">
                    {" "}
                    · {member.role}
                  </span>
                )}
                {sourceOf(member.agent)}
              </li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

function TeamsContent({
  request,
  setRequest,
}: {
  request: TeamDialogRequest | null;
  setRequest: (request: TeamDialogRequest | null) => void;
}) {
  const { t } = useI18n();
  const tt = t.workBoard.teams;
  const teams = useAgentTeams();
  const roster = useAgentRoster();
  const agents = agentOptions(roster.data?.agents ?? [], t);
  const agentNames = agentNameMap(agents);
  const agentModels = new Map(agents.map((agent) => [agent.name, agent.model]));
  const { models } = useModels();
  const [deleting, setDeleting] = useState<AgentTeam | null>(null);
  const list = teams.data ?? [];

  return (
    <>
      {teams.isError ? (
        <div role="alert" className="flex flex-col items-start gap-2 text-sm">
          <p className="text-destructive">
            {t.workBoard.loadFailed} {errorDescription(teams.error)}
          </p>
          <Button variant="outline" size="sm" onClick={() => teams.refetch()}>
            {t.workBoard.retry}
          </Button>
        </div>
      ) : teams.isPending ? (
        <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      ) : list.length === 0 ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyTitle>{tt.emptyTitle}</EmptyTitle>
            <EmptyDescription>{tt.emptyDescription}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button onClick={() => setRequest({ mode: "create" })}>
              <PlusIcon />
              {tt.newTeam}
            </Button>
          </EmptyContent>
        </Empty>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {list.map((team) => (
            <TeamCard
              key={team.id}
              team={team}
              agentNames={agentNames}
              agentModels={agentModels}
              models={models}
              onEdit={() => setRequest({ mode: "edit", team })}
              onDelete={() => setDeleting(team)}
            />
          ))}
        </ul>
      )}

      <Dialog
        open={request !== null}
        onOpenChange={(open) => {
          if (!open) setRequest(null);
        }}
      >
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>
              {request?.mode === "edit" ? tt.editTitle : tt.createTitle}
            </DialogTitle>
            <DialogDescription>{tt.dialogDescription}</DialogDescription>
          </DialogHeader>
          {request && (
            <TeamForm
              key={request.mode === "edit" ? request.team.id : "new"}
              team={request.mode === "edit" ? request.team : null}
              agents={agents}
              onCancel={() => setRequest(null)}
              onSaved={() => setRequest(null)}
            />
          )}
        </DialogContent>
      </Dialog>
      <DeleteTeamDialog
        team={deleting}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
      />
    </>
  );
}

export function TeamsPage() {
  const { t } = useI18n();
  const [request, setRequest] = useState<TeamDialogRequest | null>(null);
  return (
    <WorkPageFrame
      title={t.workBoard.sections.teams}
      description={t.workBoard.teams.description}
      actions={
        <Button onClick={() => setRequest({ mode: "create" })}>
          <PlusIcon />
          {t.workBoard.teams.newTeam}
        </Button>
      }
    >
      <TeamsContent request={request} setRequest={setRequest} />
    </WorkPageFrame>
  );
}
