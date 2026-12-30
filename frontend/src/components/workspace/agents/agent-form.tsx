"use client";

import { ChevronRightIcon, SparklesIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  createAgent,
  draftAgent,
  importAgentPackage,
  updateAgent,
} from "@/core/agents/api";
import { useAgents, useRefreshAgents } from "@/core/agents/hooks";
import { addAgentsToTeam, changeEach } from "@/core/agents/manage";
import {
  type AgentNaming,
  freeIdentifier,
  identifierOf,
  namesOfCopies,
} from "@/core/agents/naming";
import type { Agent } from "@/core/agents/types";
import { useWorkBoardFeature } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";
import { NONE_VALUE } from "@/core/work-board/board";
import { useAgentTeams } from "@/core/work-board/hooks";

import { Field } from "../work-board/work-pickers";

import {
  AgentCapabilityFields,
  AgentModelField,
  AgentOutputFields,
  onChoice,
  useAgentBehaviour,
} from "./agent-behaviour-fields";
import { agentErrorText } from "./agent-error";
import { DEFAULT_MODEL_VALUE } from "./agent-settings-dialog-helpers";

const IDENTIFIER_RE = /^[A-Za-z0-9-]+$/;
const MAX_COPIES = 8;
const TEMPLATES = [
  "developer",
  "tester",
  "reviewer",
  "designer",
  "writer",
  "lead",
] as const;

export const AGENTS_PATH = "/workspace/agents";

export function agentChatPath(name: string): string {
  return `${AGENTS_PATH}/${encodeURIComponent(name)}/chats/new`;
}

interface Words {
  displayName: string;
  description: string;
  soul: string;
}

function Section({
  title,
  hint,
  children,
}: {
  title: string;
  hint: string;
  children: React.ReactNode;
}) {
  return (
    <details className="group/section rounded-lg border">
      <summary className="focus-visible:ring-ring/50 flex cursor-pointer list-none items-center gap-2 rounded-lg px-4 py-3 focus-visible:ring-[3px] focus-visible:outline-none [&::-webkit-details-marker]:hidden">
        <ChevronRightIcon className="text-muted-foreground size-4 shrink-0 transition-transform group-open/section:rotate-90" />
        <span className="flex min-w-0 flex-col">
          <span className="text-sm font-medium">{title}</span>
          <span className="text-muted-foreground text-xs">{hint}</span>
        </span>
      </summary>
      <div className="border-t p-4">{children}</div>
    </details>
  );
}

/**
 * Creates or edits a custom agent. `saved` says that `agent` exists on the
 * server; otherwise it only gives the starting values, and `copyOf` names the
 * agent that they come from.
 */
export function AgentForm({
  agent,
  saved,
  copyOf,
  memoryEnabled = true,
}: {
  agent: Agent;
  saved: boolean;
  copyOf?: string;
  memoryEnabled?: boolean;
}) {
  const { t } = useI18n();
  const f = t.agents.form;
  const router = useRouter();
  const refresh = useRefreshAgents();
  const { agents, isLoading: agentsLoading } = useAgents();
  const { enabled: boardEnabled } = useWorkBoardFeature();
  const teams = useAgentTeams({ enabled: boardEnabled }).data ?? [];
  const behaviour = useAgentBehaviour(agent, { saved });

  // A change that arrives from elsewhere while the form is open must not count
  // as an edit here, so the words are compared with those the form opened with.
  const [opened] = useState(agent);
  const [words, setWords] = useState<Words>({
    displayName: agent.display_name ?? "",
    description: agent.description,
    soul: agent.soul ?? "",
  });
  const [request, setRequest] = useState("");
  const [filling, setFilling] = useState(false);
  const [saving, setSaving] = useState(false);
  // Null follows the name; a text is what the user typed.
  const [ownIdentifier, setOwnIdentifier] = useState<string | null>(null);
  const [copies, setCopies] = useState(1);
  const [pickedTeam, setPickedTeam] = useState<string | null>(null);
  const [pickedRole, setPickedRole] = useState<string | null>(null);

  // An answer that arrives after the page closed, or after a newer request, is dropped.
  const fillAttempt = useRef(0);
  useEffect(
    () => () => {
      fillAttempt.current += 1;
    },
    [],
  );

  const name = agent.name;
  const memberOf = saved
    ? teams.filter(
        (team) =>
          team.lead_agent === name ||
          team.reviewer_agent === name ||
          team.members.some((member) => member.agent === name),
      )
    : [];
  const joinable = teams.filter(
    (team) => !saved || !team.members.some((member) => member.agent === name),
  );
  // A copy works beside its original, so it starts in the same team.
  const original = copyOf
    ? teams.find((team) => team.members.some((m) => m.agent === copyOf))
    : undefined;
  const team = pickedTeam ?? original?.id ?? NONE_VALUE;
  const role =
    pickedRole ??
    (original?.id === team
      ? (original?.members.find((m) => m.agent === copyOf)?.role ?? "")
      : "");

  const displayName = words.displayName.trim();
  const identifier =
    ownIdentifier ?? freeIdentifier(identifierOf(displayName), agents);
  const taken =
    ownIdentifier !== null &&
    agents.some((other) => other.name === ownIdentifier.trim().toLowerCase());
  const invalidIdentifier =
    ownIdentifier !== null && !IDENTIFIER_RE.test(ownIdentifier.trim());
  const newAgents: AgentNaming[] =
    copies > 1
      ? namesOfCopies(displayName, copies, agents)
      : [{ name: identifier.trim().toLowerCase(), displayName }];

  function fill(next: Words) {
    const before = words;
    setWords(next);
    toast.success(f.filled, {
      action: { label: f.fillUndo, onClick: () => setWords(before) },
    });
  }

  async function handleFill() {
    const text = request.trim();
    if (!text || filling) return;
    const attempt = ++fillAttempt.current;
    setFilling(true);
    try {
      const draft = await draftAgent(
        text,
        behaviour.model === DEFAULT_MODEL_VALUE ? null : behaviour.model,
      );
      if (fillAttempt.current !== attempt) return;
      fill({
        displayName: draft.display_name,
        description: draft.description,
        soul: draft.soul,
      });
    } catch (error) {
      if (fillAttempt.current === attempt)
        toast.error(f.fillFailed(agentErrorText(error, t)));
    } finally {
      if (fillAttempt.current === attempt) setFilling(false);
    }
  }

  function check(): string | null {
    if (!saved && !displayName) return f.nameRequired;
    if ([...displayName].length > 100)
      return t.agents.settingsDisplayNameTooLong;
    if (!saved && copies === 1 && invalidIdentifier)
      return t.agents.nameStepInvalidError;
    if (!saved && copies === 1 && taken) return f.identifierTaken;
    return null;
  }

  async function join(names: string[]): Promise<void> {
    if (!boardEnabled || team === NONE_VALUE || names.length === 0) return;
    try {
      await addAgentsToTeam(team, names, role);
    } catch (error) {
      toast.error(f.teamFailed(agentErrorText(error, t)));
    }
  }

  async function handleSave(thenChat: boolean) {
    if (saving || behaviour.modelSwitchUnresolved) return;
    const settings = behaviour.request();
    const problem =
      check() ??
      (settings.ok
        ? null
        : settings.error === "temperature"
          ? t.agents.settingsInvalidTemperature
          : t.agents.settingsInvalidMaxTokens);
    if (problem !== null || !settings.ok) {
      toast.error(problem);
      return;
    }
    setSaving(true);
    try {
      let first = name;
      if (saved) {
        await updateAgent(name, {
          ...settings.changes,
          ...(displayName !== (opened.display_name ?? "") && {
            display_name: displayName || null,
          }),
          ...(words.description !== opened.description && {
            description: words.description.trim(),
          }),
          ...(words.soul !== (opened.soul ?? "") && { soul: words.soul }),
        });
        await join([name]);
        toast.success(t.agents.settingsSaved);
      } else {
        const result = await changeEach(newAgents, (one) => {
          const definition = {
            ...settings.changes,
            name: one.name,
            display_name: one.displayName,
            description: words.description.trim(),
            soul: words.soul,
          };
          // Only a package can say that an agent keeps no memory.
          return memoryEnabled
            ? createAgent(definition)
            : importAgentPackage({
                format: "vassilflow.custom-agent",
                version: 1,
                agent: { ...definition, memory_enabled: false },
              });
        });
        const failures = result.failed
          .map(
            ({ item, error }) =>
              `${item.displayName} (${agentErrorText(error, t)})`,
          )
          .join("; ");
        if (result.done.length === 0) {
          toast.error(failures);
          return;
        }
        first = result.done[0]!.name;
        await join(result.done.map((one) => one.name));
        if (failures)
          toast.error(
            f.createdPartly(result.done.length, newAgents.length, failures),
          );
        else toast.success(f.created(result.done.length));
      }
      refresh();
      router.push(thenChat ? agentChatPath(first) : AGENTS_PATH);
    } catch (error) {
      toast.error(agentErrorText(error, t));
    } finally {
      setSaving(false);
    }
  }

  const blocked =
    saving || behaviour.modelSwitchUnresolved || (!saved && agentsLoading);

  return (
    <form
      aria-label={saved ? f.editTitle : f.createTitle}
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        void handleSave(false);
      }}
    >
      {/* `relative` holds the hidden native selects; without it they stretch the page. */}
      <div className="relative min-h-0 flex-1 overflow-y-auto">
        <div className="grid w-full gap-6 px-4 py-5 sm:px-6 xl:grid-cols-2 xl:items-start xl:gap-x-8">
          {!saved && !copyOf && (
            <section className="bg-muted/40 flex flex-col gap-3 rounded-lg border p-4 xl:col-span-2">
              <Field id="agent-request" label={f.askLabel} hint={f.askHint}>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    id="agent-request"
                    value={request}
                    maxLength={4000}
                    placeholder={f.askPlaceholder}
                    aria-describedby="agent-request-hint"
                    onChange={(event) => setRequest(event.target.value)}
                    onKeyDown={(event) => {
                      // Enter asks for the draft here; it must not save the form.
                      if (event.key !== "Enter") return;
                      event.preventDefault();
                      if (!event.nativeEvent.isComposing) void handleFill();
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    disabled={filling || !request.trim()}
                    onClick={() => void handleFill()}
                  >
                    <SparklesIcon />
                    {filling ? f.filling : f.fill}
                  </Button>
                </div>
              </Field>
              <div
                role="group"
                aria-label={f.templatesLabel}
                className="flex flex-wrap items-center gap-2"
              >
                <span className="text-muted-foreground text-xs">
                  {f.templatesLabel}
                </span>
                {TEMPLATES.map((key) => {
                  const template = t.agents.templates[key];
                  return (
                    <Button
                      key={key}
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={filling}
                      onClick={() =>
                        fill({
                          displayName: template.name,
                          description: template.description,
                          soul: template.instructions,
                        })
                      }
                    >
                      {template.name}
                    </Button>
                  );
                })}
              </div>
            </section>
          )}

          <div className="flex min-w-0 flex-col gap-6">
            <div className="flex flex-col gap-1.5">
              <Field
                id="agent-display-name"
                label={t.agents.settingsDisplayName}
              >
                <Input
                  id="agent-display-name"
                  value={words.displayName}
                  placeholder={saved ? name : undefined}
                  aria-describedby="agent-identifier"
                  onChange={(event) =>
                    setWords({ ...words, displayName: event.target.value })
                  }
                />
              </Field>
              {copies > 1 ? null : ownIdentifier !== null ? (
                <Field
                  id="agent-own-identifier"
                  label={f.identifier}
                  hint={t.agents.nameStepHint}
                >
                  <Input
                    id="agent-own-identifier"
                    autoFocus
                    value={ownIdentifier}
                    aria-invalid={taken || invalidIdentifier}
                    aria-describedby="agent-own-identifier-hint agent-identifier"
                    onChange={(event) => setOwnIdentifier(event.target.value)}
                  />
                  <p
                    id="agent-identifier"
                    role="status"
                    className="text-destructive text-xs empty:hidden"
                  >
                    {taken
                      ? f.identifierTaken
                      : invalidIdentifier && ownIdentifier.trim()
                        ? t.agents.nameStepInvalidError
                        : null}
                  </p>
                </Field>
              ) : (
                <p
                  id="agent-identifier"
                  className="text-muted-foreground flex min-h-6 flex-wrap items-center gap-x-2 text-xs"
                >
                  <span>
                    {f.identifier}:{" "}
                    <span className="font-mono">
                      {saved ? name : displayName ? identifier : "—"}
                    </span>
                  </span>
                  {saved ? (
                    <span>{f.identifierFixed}</span>
                  ) : (
                    <Button
                      type="button"
                      variant="link"
                      size="sm"
                      className="h-6 px-0 text-xs"
                      onClick={() =>
                        setOwnIdentifier(displayName ? identifier : "")
                      }
                    >
                      {f.identifierEdit}
                    </Button>
                  )}
                </p>
              )}
            </div>

            <Field
              id="agent-description"
              label={f.description}
              hint={f.descriptionHint}
            >
              <Textarea
                id="agent-description"
                rows={2}
                value={words.description}
                aria-describedby="agent-description-hint"
                onChange={(event) =>
                  setWords({ ...words, description: event.target.value })
                }
              />
            </Field>

            <Field
              id="agent-instructions"
              label={f.instructions}
              hint={f.instructionsHint}
            >
              <Textarea
                id="agent-instructions"
                rows={12}
                className="max-h-[60vh] min-h-64"
                value={words.soul}
                aria-describedby="agent-instructions-hint"
                onChange={(event) =>
                  setWords({ ...words, soul: event.target.value })
                }
              />
            </Field>
          </div>
          <div className="flex min-w-0 flex-col gap-6">
            <AgentModelField behaviour={behaviour} />

            {boardEnabled && (
              <div className="grid gap-4 sm:grid-cols-2">
                <Field
                  id="agent-team"
                  label={f.team}
                  hint={
                    memberOf.length > 0
                      ? f.teamNow(memberOf.map((one) => one.name).join(", "))
                      : f.teamHint
                  }
                >
                  <Select value={team} onValueChange={onChoice(setPickedTeam)}>
                    <SelectTrigger
                      id="agent-team"
                      className="w-full"
                      aria-describedby="agent-team-hint"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={NONE_VALUE}>{f.teamNone}</SelectItem>
                      {joinable.map((one) => (
                        <SelectItem key={one.id} value={one.id}>
                          {one.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                {team !== NONE_VALUE && (
                  <Field id="agent-team-role" label={f.teamRole}>
                    <Input
                      id="agent-team-role"
                      value={role}
                      maxLength={300}
                      placeholder={f.teamRolePlaceholder}
                      onChange={(event) => setPickedRole(event.target.value)}
                    />
                  </Field>
                )}
              </div>
            )}

            {!saved && (
              <Field
                id="agent-copies"
                label={f.copies}
                hint={
                  copies > 1 && displayName
                    ? f.copiesPreview(
                        newAgents.map((one) => one.displayName).join(", "),
                      )
                    : f.copiesHint
                }
              >
                <Select
                  value={String(copies)}
                  onValueChange={(value) => setCopies(Number(value))}
                >
                  <SelectTrigger
                    id="agent-copies"
                    className="w-24"
                    aria-describedby="agent-copies-hint"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Array.from({ length: MAX_COPIES }, (_, index) => (
                      <SelectItem key={index} value={String(index + 1)}>
                        {index + 1}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            )}

            <Section title={f.capabilities} hint={f.capabilitiesHint}>
              <AgentCapabilityFields behaviour={behaviour} disabled={saving} />
            </Section>
            <Section title={f.behaviour} hint={f.behaviourHint}>
              <AgentOutputFields behaviour={behaviour} />
            </Section>
          </div>
        </div>
      </div>

      <footer className="bg-background border-t">
        <div className="flex w-full flex-wrap justify-end gap-2 px-4 py-3 sm:px-6">
          <Button asChild variant="ghost">
            <Link href={AGENTS_PATH}>{t.common.cancel}</Link>
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={blocked}
            onClick={() => void handleSave(true)}
          >
            {f.saveAndChat}
          </Button>
          <Button type="submit" disabled={blocked}>
            {saving ? t.common.loading : saved ? t.common.save : f.create}
          </Button>
        </div>
      </footer>
    </form>
  );
}
