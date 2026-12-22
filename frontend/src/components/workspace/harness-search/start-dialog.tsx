"use client";

import { useId, useState } from "react";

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
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { readableReferences } from "@/components/workspace/mentions/inline-references";
import { Field } from "@/components/workspace/work-board/work-pickers";
import { useAuth } from "@/core/auth/AuthProvider";
import { useHarnessSearchFeature } from "@/core/features/hooks";
import {
  experimentCost,
  experimentRunContext,
} from "@/core/harness-search/experiment";
import {
  useLastUserRequest,
  useStartExperiment,
} from "@/core/harness-search/hooks";
import type { ExperimentMode } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { useModelChoices } from "@/core/models/use-model-choices";
import { useThreadSettings } from "@/core/settings";
import {
  buildComposerDraftKey,
  getSessionComposerDraftStorage,
  readComposerDraft,
} from "@/core/threads/composer-draft";
import { buildRunContext, useInfiniteThreads } from "@/core/threads/hooks";
import type { AgentThread } from "@/core/threads/types";
import {
  agentNameOfThread,
  projectIdOfThread,
  titleOfThread,
} from "@/core/threads/utils";

import { errorDescription } from "./improve-page-frame";

const MAX_TASK_LENGTH = 20_000;
/** Radix Select rejects an empty value. */
const DEFAULT_MODEL = "__default__";

/** What the dialog starts from. Without a conversation it offers a list. */
export interface StartSource {
  threadId: string;
  projectId: string | null;
  task: string;
  k?: number;
  mode?: ExperimentMode;
  editorModel?: string | null;
}

function ChatField({
  id,
  threads,
  value,
  onChange,
  isLoading,
  isError,
}: {
  id: string;
  threads: AgentThread[];
  value: string;
  onChange: (threadId: string) => void;
  isLoading: boolean;
  isError: boolean;
}) {
  const { t } = useI18n();
  const s = t.improve.start;
  return (
    <Field
      id={id}
      label={s.chat}
      hint={
        isError
          ? s.chatsFailed
          : !isLoading && threads.length === 0
            ? s.noChats
            : s.chatHint
      }
    >
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger
          id={id}
          className="w-full min-w-0 *:data-[slot=select-value]:truncate"
          disabled={threads.length === 0}
          aria-describedby={`${id}-hint`}
        >
          <SelectValue
            placeholder={isLoading ? t.common.loading : s.chatPlaceholder}
          />
        </SelectTrigger>
        <SelectContent className="max-w-[calc(100vw-2rem)]">
          {threads.map((thread) => (
            <SelectItem key={thread.thread_id} value={thread.thread_id}>
              <span className="truncate">
                {titleOfThread(thread, t.pages.untitled)}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </Field>
  );
}

function useSavedChats(enabled: boolean) {
  const query = useInfiniteThreads({ archived: false }, { enabled });
  // The copies run with the default agent, so another agent's chat does not fit.
  const threads = (query.data?.pages ?? [])
    .flat()
    .filter((thread) => !agentNameOfThread(thread));
  return { threads, isLoading: query.isPending, isError: query.isError };
}

function StartForm({
  source,
  onCancel,
  onStarted,
}: {
  source: StartSource | null;
  onCancel: () => void;
  onStarted: (experimentId: string) => void;
}) {
  const { t } = useI18n();
  const s = t.improve.start;
  const { user } = useAuth();
  const { maxK } = useHarnessSearchFeature();
  const start = useStartExperiment();
  const chats = useSavedChats(source === null);
  const [pickedThread, setPickedThread] = useState("");
  const threadId = source?.threadId ?? pickedThread;
  const [settings] = useThreadSettings(threadId);
  const projectId = source
    ? source.projectId
    : projectIdOfThread(
        chats.threads.find((thread) => thread.thread_id === threadId) ?? {
          metadata: {},
        },
      );
  const { models } = useModelChoices(projectId);

  // Null until the user types, so a prefill that loads late never replaces text.
  const [typed, setTyped] = useState<string | null>(null);
  const draft =
    source || !threadId
      ? ""
      : readableReferences(
          readComposerDraft(
            getSessionComposerDraftStorage(),
            buildComposerDraftKey({ userId: user?.id ?? "", threadId }),
          )?.text ?? "",
        ).trim();
  const lastRequest = useLastUserRequest(
    source || !threadId || draft ? null : threadId,
  );
  const prefill = source ? source.task : draft || (lastRequest.data ?? "");
  const task = typed ?? prefill;

  const [chosenK, setChosenK] = useState(source?.k ?? 1);
  const k = Math.min(chosenK, maxK);
  const [mode, setMode] = useState<ExperimentMode>(source?.mode ?? "parallel");
  const [chosenEditor, setChosenEditor] = useState(
    source?.editorModel ?? DEFAULT_MODEL,
  );
  const editorModel = models.some((model) => model.name === chosenEditor)
    ? chosenEditor
    : DEFAULT_MODEL;
  const cost = experimentCost(k);
  const context = experimentRunContext(
    buildRunContext({ settings: settings.context, threadId }),
  );
  const runModel = context.model_name
    ? (models.find((model) => model.name === context.model_name)
        ?.display_name ?? context.model_name)
    : s.runModelAutomatic;

  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const ready = Boolean(threadId && task.trim());

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || start.isPending) return;
    start.mutate(
      {
        source_thread_id: threadId,
        task: task.trim(),
        k,
        mode: k > 1 ? mode : "parallel",
        editor_model: editorModel === DEFAULT_MODEL ? null : editorModel,
        context,
      },
      { onSuccess: (experiment) => onStarted(experiment.experiment_id) },
    );
  };

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <ul className="bg-muted/50 list-disc space-y-1.5 rounded-lg border py-3 pr-4 pl-8 text-sm">
        <li>{s.unchanged}</li>
        <li>{s.filesOnly}</li>
        <li>{s.takesLong}</li>
      </ul>
      {source === null && (
        <ChatField
          id={id("chat")}
          threads={chats.threads}
          value={pickedThread}
          onChange={setPickedThread}
          isLoading={chats.isLoading}
          isError={chats.isError}
        />
      )}
      <Field id={id("task")} label={s.task}>
        <Textarea
          id={id("task")}
          value={task}
          maxLength={MAX_TASK_LENGTH}
          rows={5}
          required
          className="max-h-64"
          placeholder={s.taskPlaceholder}
          onChange={(event) => setTyped(event.target.value)}
        />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        {maxK > 1 && (
          <Field id={id("size")} label={s.size} hint={s.sizeHint}>
            <Select
              value={String(k)}
              onValueChange={(value) => setChosenK(Number(value))}
            >
              <SelectTrigger
                id={id("size")}
                className="w-full"
                aria-describedby={`${id("size")}-hint`}
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Array.from({ length: maxK }, (_, index) => index + 1).map(
                  (size) => (
                    <SelectItem key={size} value={String(size)}>
                      {s.sizeOption(size, experimentCost(size).runs)}
                    </SelectItem>
                  ),
                )}
              </SelectContent>
            </Select>
          </Field>
        )}
        {k > 1 && (
          <Field id={id("mode")} label={s.mode} hint={s.modeHints[mode]}>
            <Select
              value={mode}
              onValueChange={(value) => setMode(value as ExperimentMode)}
            >
              <SelectTrigger
                id={id("mode")}
                className="w-full"
                aria-describedby={`${id("mode")}-hint`}
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="parallel">{s.modes.parallel}</SelectItem>
                <SelectItem value="sequential">{s.modes.sequential}</SelectItem>
              </SelectContent>
            </Select>
          </Field>
        )}
        {models.length > 1 && (
          <Field
            id={id("editor")}
            label={s.editorModel}
            hint={s.editorModelHint}
          >
            <Select value={editorModel} onValueChange={setChosenEditor}>
              <SelectTrigger
                id={id("editor")}
                className="w-full min-w-0 *:data-[slot=select-value]:truncate"
                aria-describedby={`${id("editor")}-hint`}
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={DEFAULT_MODEL}>
                  {s.editorModelDefault}
                </SelectItem>
                {models.map((model) => (
                  <SelectItem key={model.name} value={model.name}>
                    {model.display_name || model.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        )}
      </div>
      <div className="flex flex-col gap-1 text-sm" aria-live="polite">
        <p className="font-medium">{s.costTitle}</p>
        <ul
          className="text-muted-foreground list-disc pl-5"
          data-testid="improve-cost"
        >
          <li>{s.costRuns(cost.runs)}</li>
          <li>{s.costEditing(cost.editing)}</li>
          {cost.picking > 0 && <li>{s.costPicking(cost.picking)}</li>}
          <li>{s.costClosing(cost.closing)}</li>
        </ul>
        {threadId && (
          <p className="text-muted-foreground text-xs">
            {s.runModel(runModel)}
          </p>
        )}
      </div>
      {start.isError && (
        <p role="alert" className="text-destructive text-sm break-words">
          {s.failed} {errorDescription(start.error)}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t.common.cancel}
        </Button>
        <Button type="submit" disabled={!ready || start.isPending}>
          {start.isPending ? s.submitting : s.submit}
        </Button>
      </DialogFooter>
    </form>
  );
}

/** Starts an experiment from a chat, from the page or again from an old one. */
export function StartDialog({
  open,
  onOpenChange,
  source = null,
  onStarted,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  source?: StartSource | null;
  onStarted: (experimentId: string) => void;
}) {
  const { t } = useI18n();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t.improve.action}</DialogTitle>
          <DialogDescription>{t.improve.start.description}</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open: a new opening starts clean, and an answer
            that arrives after closing does not navigate. */}
        {open && (
          <StartForm
            source={source}
            onCancel={() => onOpenChange(false)}
            onStarted={(experimentId) => {
              onOpenChange(false);
              onStarted(experimentId);
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
