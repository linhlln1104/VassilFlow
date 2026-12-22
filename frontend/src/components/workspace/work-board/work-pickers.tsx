"use client";

import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useI18n } from "@/core/i18n/hooks";
import { NONE_VALUE } from "@/core/work-board/board";
import type { AgentTeam, RosterAgent } from "@/core/work-board/types";

export function Field({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && (
        <p id={`${id}-hint`} className="text-muted-foreground text-xs">
          {hint}
        </p>
      )}
    </div>
  );
}

/**
 * One picker for "me", an agent or a team. Values come from
 * `encodeAssignee`; `NONE_VALUE` means nobody.
 */
export function AssigneeSelect({
  id,
  value,
  onChange,
  agents,
  teams,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  agents: readonly RosterAgent[];
  teams: readonly AgentTeam[];
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NONE_VALUE}>{d.assigneeNone}</SelectItem>
        <SelectItem value="user">{d.assigneeMe}</SelectItem>
        {agents.length > 0 && (
          <>
            <SelectSeparator />
            <SelectGroup>
              <SelectLabel>{d.agentsGroup}</SelectLabel>
              {agents.map((agent) => (
                <SelectItem key={agent.name} value={`agent:${agent.name}`}>
                  {agent.display_name || agent.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </>
        )}
        {teams.length > 0 && (
          <>
            <SelectSeparator />
            <SelectGroup>
              <SelectLabel>{d.teamsGroup}</SelectLabel>
              {teams.map((team) => (
                <SelectItem key={team.id} value={`team:${team.id}`}>
                  {team.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </>
        )}
      </SelectContent>
    </Select>
  );
}

/** An agent picker; with `noneLabel` it offers "nobody" as `NONE_VALUE`. */
export function AgentSelect({
  id,
  value,
  onChange,
  agents,
  noneLabel,
  placeholder,
  ariaLabel,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  agents: readonly RosterAgent[];
  noneLabel?: string;
  placeholder?: string;
  ariaLabel?: string;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full" aria-label={ariaLabel}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {noneLabel && <SelectItem value={NONE_VALUE}>{noneLabel}</SelectItem>}
        {agents.map((agent) => (
          <SelectItem key={agent.name} value={agent.name}>
            {agent.display_name || agent.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
