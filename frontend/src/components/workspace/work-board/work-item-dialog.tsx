"use client";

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
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/core/auth/AuthProvider";
import { useI18n } from "@/core/i18n/hooks";
import {
  decodeAssignee,
  NONE_VALUE,
  PRIORITIES,
} from "@/core/work-board/board";
import { useCreateWorkItem } from "@/core/work-board/hooks";
import type { WorkItem, WorkItemPriority } from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import {
  AcceptanceSwitch,
  AgentSelect,
  AssigneeSelect,
  Field,
  ModelSelect,
} from "./work-pickers";

interface FormState {
  title: string;
  description: string;
  projectId: string;
  priority: WorkItemPriority;
  status: "backlog" | "todo";
  assignee: string;
  reviewer: string;
  model: string | null;
  acceptance: boolean;
  sourceThreadId: string;
}

function initialState(projectId: string | null): FormState {
  return {
    title: "",
    description: "",
    projectId: projectId ?? NONE_VALUE,
    priority: "medium",
    status: "todo",
    assignee: NONE_VALUE,
    reviewer: NONE_VALUE,
    model: null,
    acceptance: true,
    sourceThreadId: "",
  };
}

function WorkItemForm({
  defaultProjectId,
  lookups,
  onCancel,
  onCreated,
}: {
  defaultProjectId: string | null;
  lookups: WorkLookups;
  onCancel: () => void;
  onCreated: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  const { user } = useAuth();
  const create = useCreateWorkItem();
  const [state, setState] = useState(() => initialState(defaultProjectId));
  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setState((current) => ({ ...current, [key]: value }));

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const title = state.title.trim();
    if (!title || create.isPending) return;
    const choice = decodeAssignee(state.assignee, user?.id ?? "");
    create.mutate(
      {
        title,
        description: state.description.trim(),
        project_id: state.projectId === NONE_VALUE ? null : state.projectId,
        status: state.status,
        priority: state.priority,
        assignee_kind: choice.kind,
        assignee: choice.assignee,
        reviewer_agent: state.reviewer === NONE_VALUE ? null : state.reviewer,
        model_name: state.model,
        acceptance: state.acceptance,
        source_thread_id: state.sourceThreadId.trim() || null,
      },
      {
        onSuccess: (item) => {
          toast.success(d.created);
          onCreated(item);
        },
        onError: (error) =>
          toast.error(d.createFailed, {
            description: error instanceof Error ? error.message : undefined,
          }),
      },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field id={id("title")} label={d.titleLabel}>
        <Input
          id={id("title")}
          value={state.title}
          maxLength={300}
          required
          autoFocus
          placeholder={d.titlePlaceholder}
          onChange={(event) => set("title", event.target.value)}
        />
      </Field>
      <Field id={id("description")} label={d.descriptionLabel}>
        <Textarea
          id={id("description")}
          value={state.description}
          maxLength={20000}
          rows={4}
          placeholder={d.descriptionPlaceholder}
          onChange={(event) => set("description", event.target.value)}
        />
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id={id("project")} label={d.project}>
          <Select
            value={state.projectId}
            onValueChange={(value) => set("projectId", value)}
          >
            <SelectTrigger id={id("project")} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE_VALUE}>
                {t.workBoard.noProject}
              </SelectItem>
              {lookups.projects.map((project) => (
                <SelectItem key={project.id} value={project.id}>
                  {project.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field id={id("priority")} label={d.priority}>
          <Select
            value={state.priority}
            onValueChange={(value) =>
              set("priority", value as WorkItemPriority)
            }
          >
            <SelectTrigger id={id("priority")} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PRIORITIES.map((priority) => (
                <SelectItem key={priority} value={priority}>
                  {t.workBoard.priorities[priority]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field id={id("status")} label={d.status}>
          <Select
            value={state.status}
            onValueChange={(value) =>
              set("status", value as FormState["status"])
            }
          >
            <SelectTrigger id={id("status")} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="backlog">
                {t.workBoard.columns.backlog}
              </SelectItem>
              <SelectItem value="todo">{t.workBoard.columns.todo}</SelectItem>
            </SelectContent>
          </Select>
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id={id("assignee")} label={d.assignee}>
          <AssigneeSelect
            id={id("assignee")}
            value={state.assignee}
            onChange={(value) => set("assignee", value)}
            agents={lookups.agents}
            teams={lookups.teams}
          />
        </Field>
        <Field id={id("reviewer")} label={d.reviewer} hint={d.reviewerHint}>
          <AgentSelect
            id={id("reviewer")}
            value={state.reviewer}
            onChange={(value) => set("reviewer", value)}
            agents={lookups.agents}
            noneLabel={d.reviewerNone}
          />
        </Field>
      </div>
      {!lookups.hasCustomAgents && (
        <p className="text-muted-foreground text-xs">{d.noAgents}</p>
      )}
      <Field id={id("model")} label={d.model} hint={d.modelHint}>
        <ModelSelect
          id={id("model")}
          value={state.model}
          onChange={(value) => set("model", value)}
          models={lookups.models}
          defaultLabel={d.modelDefault}
          describedBy={`${id("model")}-hint`}
        />
      </Field>
      <AcceptanceSwitch
        id={id("acceptance")}
        checked={state.acceptance}
        onChange={(checked) => set("acceptance", checked)}
      />
      <Field id={id("source")} label={d.sourceThread} hint={d.sourceThreadHint}>
        <Input
          id={id("source")}
          value={state.sourceThreadId}
          maxLength={128}
          placeholder={d.sourceThreadPlaceholder}
          aria-describedby={`${id("source")}-hint`}
          onChange={(event) => set("sourceThreadId", event.target.value)}
        />
      </Field>
      <DialogFooter>
        <Button
          type="button"
          variant="outline"
          onClick={onCancel}
          disabled={create.isPending}
        >
          {t.common.cancel}
        </Button>
        <Button
          type="submit"
          disabled={!state.title.trim() || create.isPending}
        >
          {create.isPending ? d.creating : d.create}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function WorkItemDialog({
  open,
  onOpenChange,
  defaultProjectId,
  lookups,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultProjectId: string | null;
  lookups: WorkLookups;
  onCreated: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{d.title}</DialogTitle>
          <DialogDescription>{d.description}</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so every opening starts from a clean form. */}
        {open && (
          <WorkItemForm
            defaultProjectId={defaultProjectId}
            lookups={lookups}
            onCancel={() => onOpenChange(false)}
            onCreated={(item) => {
              onOpenChange(false);
              onCreated(item);
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
