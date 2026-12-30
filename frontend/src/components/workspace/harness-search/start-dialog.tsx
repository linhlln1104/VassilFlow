"use client";

import Link from "next/link";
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
import { Input } from "@/components/ui/input";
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
  isExperimentActive,
  levelOf,
  LEVELS,
  pathList,
  pathOfExperiment,
  type Level,
  type StartSource,
} from "@/core/harness-search/experiment";
import {
  useExperiments,
  useLastUserRequest,
  useStartExperiment,
} from "@/core/harness-search/hooks";
import type {
  ExperimentMode,
  ExperimentProfile,
} from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { useModelChoices } from "@/core/models/use-model-choices";
import { useThreadSettings } from "@/core/settings";
import {
  buildComposerDraftKey,
  getSessionComposerDraftStorage,
  readComposerDraft,
} from "@/core/threads/composer-draft";
import { buildRunContext } from "@/core/threads/hooks";
import type { AgentThread } from "@/core/threads/types";
import { projectIdOfThread } from "@/core/threads/utils";

import { ChatPicker } from "./chat-picker";
import { Fold } from "./fold";
import { errorDescription } from "./improve-page-frame";

const MAX_TASK_LENGTH = 20_000;
/** Radix Select rejects an empty value. */
const DEFAULT_MODEL = "__default__";
const LEVEL_NAMES = Object.keys(LEVELS) as Level[];

function LevelCard({
  level,
  name,
  checked,
  onChoose,
}: {
  level: Level;
  name: string;
  checked: boolean;
  onChoose: () => void;
}) {
  const { t } = useI18n();
  const copy = t.improve.start.levels[level];
  const { k, mode, profile } = LEVELS[level];
  return (
    <label className="has-checked:border-foreground has-checked:bg-accent/50 has-focus-visible:ring-ring/50 flex min-w-0 cursor-pointer gap-2 rounded-lg border p-3 has-focus-visible:ring-[3px]">
      <input
        type="radio"
        name={name}
        checked={checked}
        onChange={onChoose}
        className="accent-foreground mt-0.5 size-4 shrink-0 outline-none"
      />
      <span className="flex min-w-0 flex-col gap-0.5">
        <span className="text-sm font-medium">{copy.name}</span>
        <span className="text-muted-foreground text-xs">
          {copy.hint(experimentCost(k, mode, profile).runs)}
        </span>
      </span>
    </label>
  );
}

/** The server takes one experiment at a time, so this is said before the start. */
function BusyNotice({ running }: { running: string | null }) {
  const { t } = useI18n();
  const s = t.improve.start;
  return (
    <p
      role="status"
      data-testid="improve-busy"
      className="rounded-lg border p-3 text-sm"
    >
      {running ? s.busyOwn : s.busyOther}{" "}
      {running && (
        <Link
          href={pathOfExperiment(running)}
          className="underline underline-offset-4"
        >
          {s.openRunning}
        </Link>
      )}
    </p>
  );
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
  const experiments = useExperiments().data;
  const running =
    experiments?.experiments.find(isExperimentActive)?.experiment_id ?? null;
  const busy = experiments?.busy === true;
  const [picked, setPicked] = useState<AgentThread | null>(null);
  const threadId = source?.threadId ?? picked?.thread_id ?? "";
  const [settings] = useThreadSettings(threadId);
  const projectId = source
    ? source.projectId
    : picked && projectIdOfThread(picked);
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

  const [chosenK, setChosenK] = useState(source?.k ?? LEVELS.quick.k);
  const k = Math.min(chosenK, maxK);
  const [chosenMode, setMode] = useState<ExperimentMode>(
    source?.mode ?? LEVELS.quick.mode,
  );
  const [profile, setProfile] = useState<ExperimentProfile>(
    // A record from before the two methods followed the published one.
    source?.profile ?? (source?.mode ? "reference" : LEVELS.quick.profile),
  );
  const [required, setRequired] = useState("");
  const [tokenCap, setTokenCap] = useState("");
  const modes: ExperimentMode[] =
    profile === "optimized"
      ? ["parallel", "sequential", "focused"]
      : ["parallel", "sequential"];
  // One round is the same side by side or one after another.
  const offered = k > 1 ? modes : modes.filter((name) => name !== "sequential");
  const mode = offered.includes(chosenMode) ? chosenMode : "parallel";
  const [chosenEditor, setChosenEditor] = useState(
    source?.editorModel ?? DEFAULT_MODEL,
  );
  const editorModel = models.some((model) => model.name === chosenEditor)
    ? chosenEditor
    : DEFAULT_MODEL;
  const cost = experimentCost(k, mode, profile);
  const level = levelOf({ k, mode, profile });
  const chooseLevel = (name: Level) => {
    setChosenK(LEVELS[name].k);
    setMode(LEVELS[name].mode);
    setProfile(LEVELS[name].profile);
  };
  const context = experimentRunContext(
    buildRunContext({ settings: settings.context, threadId }),
  );
  const runModel = context.model_name
    ? (models.find((model) => model.name === context.model_name)
        ?.display_name ?? context.model_name)
    : s.runModelAutomatic;

  const baseId = useId();
  const id = (name: string) => `${baseId}-${name}`;
  const ready = Boolean(threadId && task.trim()) && !busy;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!ready || start.isPending) return;
    start.mutate(
      {
        source_thread_id: threadId,
        task: task.trim(),
        k,
        mode,
        profile,
        editor_model: editorModel === DEFAULT_MODEL ? null : editorModel,
        ...(pathList(required).length > 0 && {
          required_files: pathList(required),
        }),
        ...(Number(tokenCap) > 0 && {
          limits: { experiment_tokens: Number(tokenCap) },
        }),
        context,
      },
      { onSuccess: (experiment) => onStarted(experiment.experiment_id) },
    );
  };

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      {busy && <BusyNotice running={running} />}
      {source === null && (
        <div className="flex min-w-0 flex-col gap-1.5">
          <p id={id("chat")} className="text-sm font-medium">
            {s.chat}
          </p>
          <ChatPicker
            labelId={id("chat")}
            value={picked}
            onChange={setPicked}
          />
        </div>
      )}
      <Field id={id("task")} label={s.task} hint={s.taskHint}>
        <Textarea
          id={id("task")}
          value={task}
          maxLength={MAX_TASK_LENGTH}
          rows={5}
          required
          aria-describedby={`${id("task")}-hint`}
          className="max-h-64"
          placeholder={s.taskPlaceholder}
          onChange={(event) => setTyped(event.target.value)}
        />
      </Field>
      <fieldset className="flex min-w-0 flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">{s.level}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {LEVEL_NAMES.filter((name) => LEVELS[name].k <= maxK).map((name) => (
            <LevelCard
              key={name}
              level={name}
              name={id("level")}
              checked={level === name}
              onChoose={() => chooseLevel(name)}
            />
          ))}
        </div>
        {level === null && (
          <p className="text-muted-foreground text-xs">{s.customLevel}</p>
        )}
      </fieldset>
      <Fold
        title={s.advanced}
        bordered={false}
        // An experiment that is run again may have been set up here.
        defaultOpen={level === null}
      >
        <div className="flex min-w-0 flex-col gap-4 pt-2">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id={id("profile")}
              label={s.profile}
              hint={s.profileHints[profile]}
            >
              <Select
                value={profile}
                onValueChange={(value) =>
                  setProfile(value as ExperimentProfile)
                }
              >
                <SelectTrigger
                  id={id("profile")}
                  className="w-full"
                  aria-describedby={`${id("profile")}-hint`}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="reference">
                    {s.profiles.reference}
                  </SelectItem>
                  <SelectItem value="optimized">
                    {s.profiles.optimized}
                  </SelectItem>
                </SelectContent>
              </Select>
            </Field>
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
                          {s.sizeOption(
                            size,
                            experimentCost(size, mode, profile).runs,
                          )}
                        </SelectItem>
                      ),
                    )}
                  </SelectContent>
                </Select>
              </Field>
            )}
            {offered.length > 1 && (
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
                    {offered.map((name) => (
                      <SelectItem key={name} value={name}>
                        {s.modes[name]}
                      </SelectItem>
                    ))}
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
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id={id("files")} label={s.files} hint={s.filesHint}>
              <Input
                id={id("files")}
                value={required}
                placeholder="outputs/report.csv"
                aria-describedby={`${id("files")}-hint`}
                onChange={(event) => setRequired(event.target.value)}
              />
            </Field>
            <Field id={id("cap")} label={s.tokenCap} hint={s.tokenCapHint}>
              <Input
                id={id("cap")}
                type="number"
                inputMode="numeric"
                min={1000}
                step={1000}
                value={tokenCap}
                placeholder={s.tokenCapNone}
                aria-describedby={`${id("cap")}-hint`}
                onChange={(event) => setTokenCap(event.target.value)}
              />
            </Field>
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
          </div>
        </div>
      </Fold>
      {threadId && (
        <p className="text-muted-foreground text-xs">{s.runModel(runModel)}</p>
      )}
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
