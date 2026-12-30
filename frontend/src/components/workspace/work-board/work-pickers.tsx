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
import { Switch } from "@/components/ui/switch";
import { useI18n } from "@/core/i18n/hooks";
import { NONE_VALUE } from "@/core/work-board/board";
import type { AgentTeam } from "@/core/work-board/types";

import { ModelWithSource } from "../model-source";

import type { AgentOption, WorkLookups } from "./use-work-lookups";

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
 * `encodeAssignee`; `NONE_VALUE` means nobody. `runnableOnly` leaves out the
 * two choices that cannot run, and `noneLabel` then gives `NONE_VALUE` a
 * meaning of its own.
 */
export function AssigneeSelect({
  id,
  value,
  onChange,
  agents,
  teams,
  runnableOnly = false,
  noneLabel,
  describedBy,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  agents: readonly AgentOption[];
  teams: readonly AgentTeam[];
  runnableOnly?: boolean;
  noneLabel?: string;
  describedBy?: string;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full" aria-describedby={describedBy}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {runnableOnly && noneLabel && (
          <SelectItem value={NONE_VALUE}>{noneLabel}</SelectItem>
        )}
        {!runnableOnly && (
          <>
            <SelectItem value={NONE_VALUE}>{d.assigneeNone}</SelectItem>
            <SelectItem value="user">{d.assigneeMe}</SelectItem>
          </>
        )}
        {agents.length > 0 && (
          <>
            {!runnableOnly && <SelectSeparator />}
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
  agents: readonly AgentOption[];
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
        {/* The chosen agent stays readable while the list loads or if it is gone. */}
        {value &&
          value !== NONE_VALUE &&
          !agents.some((agent) => agent.name === value) && (
            <SelectItem value={value}>{value}</SelectItem>
          )}
        {agents.map((agent) => (
          <SelectItem key={agent.name} value={agent.name}>
            {agent.display_name || agent.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/**
 * The model of an item or a part; null is shown as `defaultLabel`. A chosen
 * model that the server no longer lists stays visible under its raw name.
 */
export function ModelSelect({
  id,
  value,
  onChange,
  models,
  defaultLabel,
  disabled,
  ariaLabel,
  describedBy,
}: {
  id: string;
  value: string | null;
  onChange: (value: string | null) => void;
  models: WorkLookups["models"];
  defaultLabel: string;
  disabled?: boolean;
  ariaLabel?: string;
  describedBy?: string;
}) {
  return (
    <Select
      value={value ?? NONE_VALUE}
      onValueChange={(next) => onChange(next === NONE_VALUE ? null : next)}
      disabled={disabled}
    >
      <SelectTrigger
        id={id}
        className="w-full min-w-0 *:data-[slot=select-value]:truncate"
        aria-label={ariaLabel}
        aria-describedby={describedBy}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NONE_VALUE}>{defaultLabel}</SelectItem>
        {value !== null && !models.some((model) => model.name === value) && (
          <SelectItem value={value}>{value}</SelectItem>
        )}
        {models.map((model) => (
          <SelectItem key={model.name} value={model.name}>
            <ModelWithSource
              name={model.display_name || model.name}
              model={model}
            />
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Whether the result waits for the user before it counts as done. */
export function AcceptanceSwitch({
  id,
  checked,
  onChange,
}: {
  id: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  return (
    <div className="flex items-start gap-3">
      <Switch
        id={id}
        checked={checked}
        onCheckedChange={onChange}
        aria-describedby={`${id}-hint`}
        className="mt-0.5"
      />
      <div className="flex min-w-0 flex-col gap-0.5">
        <label htmlFor={id} className="text-sm font-medium">
          {d.acceptance}
        </label>
        <p id={`${id}-hint`} className="text-muted-foreground text-xs">
          {d.acceptanceHint}
        </p>
      </div>
    </div>
  );
}
