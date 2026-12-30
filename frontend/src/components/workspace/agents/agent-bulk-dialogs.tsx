"use client";

import { useState } from "react";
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
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { deleteAgent, updateAgent } from "@/core/agents/api";
import { useRefreshAgents } from "@/core/agents/hooks";
import {
  type AgentRow,
  addAgentsToTeam,
  type BulkResult,
  changeEach,
} from "@/core/agents/manage";
import { useI18n } from "@/core/i18n/hooks";
import type { AgentTeam } from "@/core/work-board/types";

import {
  Field,
  ModelSelect as BoardModelSelect,
} from "../work-board/work-pickers";

import { agentErrorText } from "./agent-error";

const nameOf = (row: AgentRow) => row.agent.product.display_name;

/**
 * Runs one change on several agents. The dialog closes when all went well;
 * otherwise it stays open and names each agent that was refused, with the reason.
 * `rows` are then only those, because the others are done and may be gone.
 */
function useBulkChange(all: AgentRow[], onClose: () => void) {
  const { t } = useI18n();
  const refresh = useRefreshAgents();
  const [rows, setRows] = useState(all);
  const [running, setRunning] = useState(false);
  const [failed, setFailed] = useState<BulkResult<AgentRow>["failed"]>([]);

  async function run(
    change: () => Promise<BulkResult<AgentRow>>,
    success: (count: number) => string,
  ) {
    setRunning(true);
    setFailed([]);
    const result = await change();
    setRunning(false);
    refresh();
    if (result.done.length > 0) toast.success(success(result.done.length));
    if (result.failed.length === 0) onClose();
    else {
      setRows(result.failed.map(({ item }) => item));
      setFailed(result.failed);
    }
  }

  const problems = failed.length > 0 && (
    <div role="alert" className="flex flex-col gap-1 text-sm">
      <p className="text-destructive font-medium">
        {t.agents.manage.failedTitle(failed.length)}
      </p>
      <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto">
        {failed.map(({ item, error }) => (
          <li key={item.agent.name} className="[overflow-wrap:anywhere]">
            <span className="font-medium">{nameOf(item)}</span>
            {": "}
            <span className="text-muted-foreground">
              {agentErrorText(error, t)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
  return { rows, running, run, problems };
}

interface BulkDialogProps {
  rows: AgentRow[];
  onClose: () => void;
}

export function ChangeModelDialog({
  rows: all,
  onClose,
  models,
}: BulkDialogProps & {
  models: React.ComponentProps<typeof BoardModelSelect>["models"];
}) {
  const { t } = useI18n();
  const m = t.agents.manage;
  const [model, setModel] = useState<string | null>(null);
  const { rows, running, run, problems } = useBulkChange(all, onClose);
  return (
    <Dialog open onOpenChange={(open) => !open && !running && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{m.changeModel}</DialogTitle>
          <DialogDescription className="line-clamp-3">
            {rows.map(nameOf).join(", ")}
          </DialogDescription>
        </DialogHeader>
        <Field id="bulk-model" label={t.agents.settingsModel}>
          <BoardModelSelect
            id="bulk-model"
            value={model}
            onChange={setModel}
            models={models}
            defaultLabel={t.agents.settingsModelDefault}
          />
        </Field>
        {problems}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={running}>
            {t.common.cancel}
          </Button>
          <Button
            disabled={running}
            onClick={() =>
              void run(
                () =>
                  changeEach(rows, (row) =>
                    updateAgent(row.agent.name, { model }),
                  ),
                m.changed,
              )
            }
          >
            {running ? t.common.loading : m.apply}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AddToTeamDialog({
  rows: all,
  onClose,
  teams,
}: BulkDialogProps & { teams: readonly AgentTeam[] }) {
  const { t } = useI18n();
  const m = t.agents.manage;
  const [team, setTeam] = useState(teams[0]?.id ?? "");
  const [role, setRole] = useState("");
  const { rows, running, run, problems } = useBulkChange(all, onClose);

  // The team is saved once with all of them, so they join or fail together.
  async function join(): Promise<BulkResult<AgentRow>> {
    try {
      await addAgentsToTeam(
        team,
        rows.map((row) => row.agent.name),
        role,
      );
      return { done: rows, failed: [] };
    } catch (error) {
      return { done: [], failed: rows.map((item) => ({ item, error })) };
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && !running && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{m.addToTeam}</DialogTitle>
          <DialogDescription className="line-clamp-3">
            {teams.length === 0 ? m.noTeams : rows.map(nameOf).join(", ")}
          </DialogDescription>
        </DialogHeader>
        {teams.length > 0 && (
          <div className="flex flex-col gap-4">
            <Field id="bulk-team" label={t.agents.form.team}>
              <Select value={team} onValueChange={setTeam}>
                <SelectTrigger id="bulk-team" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {teams.map((one) => (
                    <SelectItem key={one.id} value={one.id}>
                      {one.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field id="bulk-team-role" label={t.agents.form.teamRole}>
              <Input
                id="bulk-team-role"
                value={role}
                maxLength={300}
                placeholder={t.agents.form.teamRolePlaceholder}
                onChange={(event) => setRole(event.target.value)}
              />
            </Field>
          </div>
        )}
        {problems}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={running}>
            {t.common.cancel}
          </Button>
          {teams.length > 0 && (
            <Button
              disabled={running || !team}
              onClick={() => void run(join, m.changed)}
            >
              {running ? t.common.loading : m.apply}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Teams of `agent`: those that would stop working without it, and the rest. */
function teamsOf(agent: string, teams: readonly AgentTeam[]) {
  const held = teams.filter(
    (team) => team.lead_agent === agent || team.reviewer_agent === agent,
  );
  const left = teams.filter(
    (team) =>
      !held.includes(team) &&
      team.members.some((member) => member.agent === agent),
  );
  const names = (list: AgentTeam[]) => list.map((team) => team.name).join(", ");
  return { held: names(held), left: names(left) };
}

export function DeleteAgentsDialog({
  rows: all,
  onClose,
  teams,
}: BulkDialogProps & { teams: readonly AgentTeam[] }) {
  const { t } = useI18n();
  const m = t.agents.manage;
  const { rows, running, run, problems } = useBulkChange(all, onClose);
  const entries = rows.map((row) => ({
    row,
    ...teamsOf(row.agent.name, teams),
  }));
  const deletable = entries
    .filter((entry) => !entry.held)
    .map((entry) => entry.row);
  const notes = entries.flatMap(({ row, held, left }) =>
    held
      ? [{ row, held: true, text: m.deleteKept(nameOf(row), held) }]
      : left
        ? [{ row, held: false, text: m.deleteLeavesTeams(nameOf(row), left) }]
        : [],
  );
  return (
    <Dialog open onOpenChange={(open) => !open && !running && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {m.deleteTitle(rows.map(nameOf).join(", "), rows.length)}
          </DialogTitle>
          <DialogDescription>{m.deleteBody}</DialogDescription>
        </DialogHeader>
        {rows.length > 1 && (
          <p className="line-clamp-4 text-sm">{rows.map(nameOf).join(", ")}</p>
        )}
        {notes.length > 0 && (
          <ul className="flex max-h-48 flex-col gap-1 overflow-y-auto text-sm">
            {notes.map((note) => (
              <li
                key={note.row.agent.name}
                className={note.held ? "text-destructive" : undefined}
              >
                {note.text}
              </li>
            ))}
          </ul>
        )}
        {problems}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={running}>
            {t.common.cancel}
          </Button>
          <Button
            variant="destructive"
            disabled={running || deletable.length === 0}
            onClick={() =>
              void run(
                () =>
                  changeEach(deletable, (row) => deleteAgent(row.agent.name)),
                (count) =>
                  count === 1 ? t.agents.deleteSuccess : m.deletedMany(count),
              )
            }
          >
            {running
              ? t.common.loading
              : m.deleteAction(Math.max(1, deletable.length))}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
