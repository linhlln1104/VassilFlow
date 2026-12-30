"use client";

import { Undo2Icon, XIcon } from "lucide-react";
import { useId, useRef, useState } from "react";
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
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import {
  decodeAssignee,
  encodeAssignee,
  NONE_VALUE,
  proposalDraft,
  proposalPatches,
  withReviewer,
  type ProposalDraft,
  type ProposalPartDraft,
} from "@/core/work-board/board";
import { useUpdateWorkItem } from "@/core/work-board/hooks";
import type { WorkItemDetail } from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { errorDescription } from "./work-item-state";
import {
  AcceptanceSwitch,
  AgentSelect,
  AssigneeSelect,
  Field,
  ModelSelect,
} from "./work-pickers";

function PartFields({
  part,
  lookups,
  canRemove,
  onChange,
}: {
  part: ProposalPartDraft;
  lookups: WorkLookups;
  canRemove: boolean;
  onChange: (patch: Partial<ProposalPartDraft>) => void;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  const p = t.workBoard.proposal;
  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const ownModel = lookups.agents.find(
    (agent) => agent.name === part.agent,
  )?.model;
  // The same button removes and restores, so the focus stays where it is.
  const toggle = (part.removed || canRemove) && (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      aria-label={part.removed ? undefined : p.remove(part.key)}
      onClick={() => onChange({ removed: !part.removed })}
    >
      {part.removed ? <Undo2Icon aria-hidden /> : <XIcon aria-hidden />}
      {part.removed ? p.undoRemove : t.workBoard.actions.drop}
    </Button>
  );
  return (
    <fieldset className="flex min-w-0 flex-col gap-3 rounded-lg border p-3">
      <legend className="sr-only">{p.part(part.key)}</legend>
      <div className="flex items-center justify-between gap-2">
        <span
          className={
            part.removed
              ? "text-muted-foreground text-sm"
              : "text-muted-foreground font-mono text-xs"
          }
          role={part.removed ? "status" : undefined}
        >
          {part.removed ? p.removed(part.key) : part.key}
        </span>
        {toggle}
      </div>
      {!part.removed && (
        <>
          <Field id={id("title")} label={d.titleLabel}>
            <Input
              id={id("title")}
              value={part.title}
              required
              maxLength={300}
              onChange={(event) => onChange({ title: event.target.value })}
            />
          </Field>
          <Field id={id("description")} label={d.descriptionLabel}>
            <Textarea
              id={id("description")}
              value={part.description}
              rows={3}
              maxLength={20000}
              onChange={(event) =>
                onChange({ description: event.target.value })
              }
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id={id("agent")} label={d.assignee}>
              <AgentSelect
                id={id("agent")}
                value={part.agent ?? ""}
                onChange={(agent) => onChange({ agent })}
                agents={lookups.agents}
                placeholder={d.assigneeNone}
              />
            </Field>
            <Field
              id={id("model")}
              label={d.model}
              hint={ownModel ? d.modelOwn : undefined}
            >
              <ModelSelect
                id={id("model")}
                value={ownModel ?? part.model}
                disabled={Boolean(ownModel)}
                describedBy={ownModel ? `${id("model")}-hint` : undefined}
                onChange={(model) => onChange({ model })}
                models={lookups.models}
                defaultLabel={d.modelInherit}
              />
            </Field>
          </div>
        </>
      )}
    </fieldset>
  );
}

function EditForm({
  item,
  lookups,
  onClose,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const d = t.workBoard.dialog;
  const p = t.workBoard.proposal;
  const update = useUpdateWorkItem();
  const [draft, setDraft] = useState(() => proposalDraft(item));
  // What the server has. It moves on with every change that was saved, so a
  // second try after a failure sends only the rest.
  const saved = useRef<ProposalDraft>(draft);
  const [saving, setSaving] = useState(false);
  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const set = (patch: Partial<ProposalDraft>) =>
    setDraft((current) => ({ ...current, ...patch }));
  const setPart = (partId: string, patch: Partial<ProposalPartDraft>) =>
    setDraft((current) => ({
      ...current,
      parts: current.parts.map((part) =>
        part.id === partId ? { ...part, ...patch } : part,
      ),
    }));
  const kept = draft.parts.filter((part) => !part.removed);
  const hasParts = draft.parts.length > 0;
  const chooseAssignee = (value: string) => {
    const { kind, assignee } = decodeAssignee(value, "");
    set({
      team: kind === "team" ? assignee : null,
      agent: kind === "agent" ? assignee : null,
    });
  };
  const valid =
    draft.title.trim() !== "" &&
    (draft.team !== null || kept.every((part) => part.title.trim() !== ""));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!valid || saving) return;
    setSaving(true);
    try {
      for (const patch of proposalPatches(item.id, saved.current, draft)) {
        await update.mutateAsync(patch);
        const sent = draft.parts.find((part) => part.id === patch.itemId);
        const { parts } = saved.current;
        saved.current = sent
          ? {
              ...saved.current,
              parts: parts.map((part) => (part.id === sent.id ? sent : part)),
            }
          : { ...draft, parts };
      }
      toast.success(p.saved);
      onClose();
    } catch (error) {
      toast.error(p.saveFailed, { description: errorDescription(error) });
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <Field id={id("title")} label={d.titleLabel}>
        <Input
          id={id("title")}
          value={draft.title}
          required
          autoFocus
          maxLength={300}
          onChange={(event) => set({ title: event.target.value })}
        />
      </Field>
      <Field id={id("goal")} label={p.goal}>
        <Textarea
          id={id("goal")}
          value={draft.description}
          rows={4}
          maxLength={20000}
          onChange={(event) => set({ description: event.target.value })}
        />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        {(!hasParts || draft.team !== null || lookups.teams.length > 0) && (
          <Field
            id={id("agent")}
            label={d.assignee}
            hint={
              draft.team !== null
                ? hasParts
                  ? p.teamReplacesParts
                  : p.teamHint
                : undefined
            }
          >
            <AssigneeSelect
              id={id("agent")}
              value={
                draft.team
                  ? encodeAssignee("team", draft.team)
                  : encodeAssignee("agent", draft.agent)
              }
              onChange={chooseAssignee}
              agents={hasParts ? [] : lookups.agents}
              teams={lookups.teams}
              runnableOnly
              noneLabel={hasParts ? p.assigneePerPart : undefined}
              describedBy={
                draft.team !== null ? `${id("agent")}-hint` : undefined
              }
            />
          </Field>
        )}
        {/* A team brings its own reviewer. */}
        {draft.team === null && (
          <Field
            id={id("reviewer")}
            label={d.reviewer}
            hint={hasParts ? p.reviewerHint : undefined}
          >
            <AgentSelect
              id={id("reviewer")}
              value={draft.reviewer ?? NONE_VALUE}
              onChange={(value) =>
                setDraft((current) =>
                  withReviewer(current, value === NONE_VALUE ? null : value),
                )
              }
              agents={lookups.agents}
              noneLabel={d.reviewerNone}
            />
          </Field>
        )}
        <Field id={id("model")} label={d.model} hint={d.modelHint}>
          <ModelSelect
            id={id("model")}
            value={draft.model}
            onChange={(model) => set({ model })}
            models={lookups.models}
            defaultLabel={d.modelDefault}
            describedBy={`${id("model")}-hint`}
          />
        </Field>
      </div>
      <AcceptanceSwitch
        id={id("acceptance")}
        checked={draft.acceptance}
        onChange={(acceptance) => set({ acceptance })}
      />
      {hasParts && draft.team === null && (
        <section className="flex min-w-0 flex-col gap-3">
          <h3 className="text-sm font-medium">{t.workBoard.parts.title}</h3>
          {draft.parts.map((part) => (
            <PartFields
              key={part.id}
              part={part}
              lookups={lookups}
              canRemove={kept.length > 1}
              onChange={(patch) => setPart(part.id, patch)}
            />
          ))}
        </section>
      )}
      <DialogFooter>
        <Button
          type="button"
          variant="outline"
          disabled={saving}
          onClick={onClose}
        >
          {t.common.cancel}
        </Button>
        <Button type="submit" disabled={!valid || saving}>
          {saving ? p.saving : p.save}
        </Button>
      </DialogFooter>
    </form>
  );
}

/** Changes a proposal before it is approved. */
export function WorkItemEditDialog({
  item,
  lookups,
  open,
  onOpenChange,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useI18n();
  const p = t.workBoard.proposal;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{p.editTitle(item.key)}</DialogTitle>
          <DialogDescription>{p.editDescription}</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so it starts from the current proposal. */}
        {open && (
          <EditForm
            item={item}
            lookups={lookups}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
