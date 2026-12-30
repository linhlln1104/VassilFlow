"use client";

import { useEffect, useId, useState } from "react";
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
import { Switch } from "@/components/ui/switch";
import { GatewayApiError } from "@/core/api/errors";
import { useI18n } from "@/core/i18n/hooks";
import {
  usePatchProject,
  useProjectsConfig,
  type CheckEnvironment,
  type Project,
  type ProjectChecks,
} from "@/core/projects";
import { isIMEComposing } from "@/lib/ime";

/** The server's own words; a validation error has them in `rawMessage` only. */
function serverWords(error: unknown): string {
  if (error instanceof GatewayApiError && error.rawMessage) {
    return error.rawMessage.replace(/^Value error, /, "");
  }
  return error instanceof Error ? error.message : "";
}

/**
 * Whether the server runs the project's code, and in which of the operator's
 * environments. Nothing to show while the operator offers none.
 */
export function ProjectChecksSetting({ project }: { project: Project }) {
  const { data: config } = useProjectsConfig();
  // An older Gateway sends neither, and would ignore the change.
  if (!project.checks || !config) return null;
  const environments = config.check_environments ?? [];
  if (environments.length === 0 && !project.checks.environment) return null;
  return (
    <ChecksSwitch
      projectId={project.id}
      checks={project.checks}
      environments={environments}
    />
  );
}

function ChecksSwitch({
  projectId,
  checks,
  environments,
}: {
  projectId: string;
  checks: ProjectChecks;
  environments: readonly CheckEnvironment[];
}) {
  const { t } = useI18n();
  const c = t.projects.checks;
  const id = useId();
  const patchProject = usePatchProject();
  const current = environments.find(({ name }) => name === checks.environment);
  // The operator removed it, and the server then runs nothing.
  const gone = !current && checks.environment;
  const [first] = environments;

  const setEnvironment = (environment: string | null) =>
    patchProject.mutate(
      {
        projectId,
        input: {
          // The entry is stored with the environment, so it goes along.
          checks: environment
            ? { environment, entry: checks.entry }
            : { environment },
        },
      },
      {
        onError: (error) =>
          toast.error(c.saveFailed, { description: serverWords(error) }),
      },
    );

  return (
    <div className="flex flex-col gap-3" data-testid="project-checks">
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={id} className="text-sm">
            {c.label}
          </label>
          <p id={`${id}-hint`} className="text-muted-foreground text-xs">
            {c.hint}
          </p>
          {gone && (
            <p role="alert" className="text-xs">
              {first ? c.gone(gone) : c.goneNoOther(gone)}
            </p>
          )}
        </div>
        <Switch
          id={id}
          aria-describedby={`${id}-hint`}
          checked={Boolean(current)}
          disabled={patchProject.isPending || (!current && !first)}
          onCheckedChange={(on) => setEnvironment(on ? first!.name : null)}
        />
      </div>
      {current && (
        <div className="flex flex-col gap-3 border-l pl-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor={`${id}-environment`} className="text-sm">
              {c.environment}
            </label>
            <Select
              value={current.name}
              disabled={patchProject.isPending}
              onValueChange={setEnvironment}
            >
              <SelectTrigger
                id={`${id}-environment`}
                className="w-full"
                aria-describedby={
                  current.description
                    ? `${id}-environment-description`
                    : undefined
                }
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {environments.map(({ name }) => (
                  <SelectItem key={name} value={name}>
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {current.description && (
              <p
                id={`${id}-environment-description`}
                className="text-muted-foreground text-xs"
              >
                {current.description}
              </p>
            )}
          </div>
          <EntryField
            id={`${id}-entry`}
            projectId={projectId}
            environment={current.name}
            saved={checks.entry ?? ""}
          />
        </div>
      )}
    </div>
  );
}

/** How the program starts; empty lets the server find it. */
function EntryField({
  id,
  projectId,
  environment,
  saved,
}: {
  id: string;
  projectId: string;
  environment: string;
  saved: string;
}) {
  const { t } = useI18n();
  const c = t.projects.checks;
  const patchProject = usePatchProject();
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // A saved draft becomes the field's plain value; other typing stays.
  useEffect(() => {
    setDraft((text) => (text?.trim() === saved ? null : text));
  }, [saved]);
  const entry = (draft ?? saved).trim();
  const canSave = entry !== saved && !patchProject.isPending;

  const save = () => {
    if (!canSave) return;
    setError(null);
    patchProject.mutate(
      {
        projectId,
        input: { checks: { environment, entry: entry || null } },
      },
      { onError: (failure) => setError(serverWords(failure)) },
    );
  };

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm">
        {c.entry}
      </label>
      <div className="flex items-center gap-2">
        <Input
          id={id}
          value={draft ?? saved}
          placeholder={c.entryAutomatic}
          spellCheck={false}
          autoCapitalize="none"
          aria-invalid={error !== null}
          aria-describedby={
            error === null ? `${id}-hint` : `${id}-error ${id}-hint`
          }
          onChange={(event) => {
            setDraft(event.target.value);
            setError(null);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !isIMEComposing(event)) {
              event.preventDefault();
              save();
            }
          }}
        />
        <Button
          variant="outline"
          disabled={!canSave}
          aria-label={`${t.common.save}: ${c.entry}`}
          onClick={save}
        >
          {t.common.save}
        </Button>
      </div>
      {error !== null && (
        <p id={`${id}-error`} role="alert" className="text-destructive text-xs">
          {error ? `${c.saveFailed}: ${error}` : c.saveFailed}
        </p>
      )}
      <p id={`${id}-hint`} className="text-muted-foreground text-xs">
        {c.entryHint}
      </p>
    </div>
  );
}
