"use client";

import { ChevronRightIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Skeleton } from "@/components/ui/skeleton";
import { useDeleteLesson, useLessons } from "@/core/harness-search/hooks";
import type {
  ExperimentRecord,
  ExperimentStage,
} from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { formatRunDuration } from "@/core/messages/run-duration";
import { pathOfThread } from "@/core/threads/utils";

import { ConfirmDialog } from "./confirm-dialog";
import { errorDescription } from "./improve-page-frame";
import { runName } from "./result-card";

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex min-w-0 flex-col gap-2">
      <h3 className="text-sm font-medium">{title}</h3>
      {children}
    </section>
  );
}

function Facts({
  items,
}: {
  items: [label: string, value: string | null | undefined][];
}) {
  return (
    <dl className="grid min-w-0 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
      {items.map(
        ([label, value]) =>
          value && (
            <div key={label} className="min-w-0">
              <dt className="text-muted-foreground text-xs">{label}</dt>
              <dd className="break-words whitespace-pre-wrap">{value}</dd>
            </div>
          ),
      )}
    </dl>
  );
}

function PlainText({ children }: { children: string }) {
  return (
    <pre className="bg-muted/30 max-h-80 overflow-auto rounded-md border p-3 font-mono text-xs break-words whitespace-pre-wrap">
      {children}
    </pre>
  );
}

function Instructions({ files }: { files: Record<string, string> }) {
  const { t } = useI18n();
  const entries = Object.entries(files);
  if (entries.length === 0) {
    return (
      <p className="text-muted-foreground text-sm">
        {t.improve.technical.noInstructions}
      </p>
    );
  }
  return entries.map(([path, text]) => (
    <div key={path} className="flex min-w-0 flex-col gap-1">
      <p className="font-mono text-xs break-all">{path}</p>
      <PlainText>{text}</PlainText>
    </div>
  ));
}

function Stage({ stage, k }: { stage: ExperimentStage; k: number }) {
  const { t } = useI18n();
  const copy = t.improve.technical;
  return (
    <li className="flex min-w-0 flex-col gap-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-mono text-xs">{stage.label}</span>
        <span className="font-medium">{runName(stage.label, k, t)}</span>
        {stage.kept_base && <Badge variant="secondary">{copy.keptBase}</Badge>}
        {stage.fell_back && <Badge variant="outline">{copy.fellBack}</Badge>}
        <span className="text-muted-foreground text-xs">
          {copy.attempts(stage.attempts)}
          {" · "}
          {formatRunDuration(stage.seconds, t.runDuration)}
        </span>
      </div>
      {stage.error && (
        <p className="text-destructive text-sm break-words">{stage.error}</p>
      )}
      {stage.notes && (
        <>
          <p className="text-muted-foreground text-xs">{copy.notes}</p>
          <PlainText>{stage.notes}</PlainText>
        </>
      )}
      <p className="text-muted-foreground text-xs">{copy.instructions}</p>
      <Instructions files={stage.harness ?? {}} />
      {stage.thread_id && (
        <Link
          className="self-start text-sm underline underline-offset-4"
          href={pathOfThread(stage.thread_id)}
        >
          {copy.openSession}
        </Link>
      )}
    </li>
  );
}

function LessonSection({ record }: { record: ExperimentRecord }) {
  const { t } = useI18n();
  const copy = t.improve.technical;
  // Without a project the entry has the server's own project id, so all of the
  // user's lessons are read then and matched by id.
  const lessons = useLessons(record.project_id, {
    enabled: Boolean(record.lesson_id),
  });
  const remove = useDeleteLesson();
  const [confirming, setConfirming] = useState(false);
  const lesson = lessons.data?.find(
    (entry) => entry.lesson_id === record.lesson_id,
  );

  const confirm = () => {
    if (!lesson) return;
    remove.mutate(lesson.lesson_id, {
      onSuccess: () => {
        setConfirming(false);
        toast.success(copy.lessonRemoved);
      },
      onError: (error) =>
        toast.error(copy.removeLessonFailed, {
          description: errorDescription(error),
        }),
    });
  };

  return (
    <Section title={copy.lesson}>
      <p className="text-muted-foreground text-sm">{copy.lessonHint}</p>
      {record.lesson_id && lessons.isPending ? (
        <Skeleton className="h-16 w-full" />
      ) : lessons.isError ? (
        <p role="alert" className="text-destructive text-sm break-words">
          {t.improve.loadFailed} {errorDescription(lessons.error)}
        </p>
      ) : lesson ? (
        <>
          <Facts
            items={[
              [copy.lessonCue, lesson.experience.cue],
              [copy.lessonText, lesson.experience.lesson],
              [copy.lessonEvidence, lesson.experience.evidence],
              [copy.lessonConfidence, lesson.experience.confidence],
            ]}
          />
          <Button
            variant="outline"
            size="sm"
            className="self-start"
            onClick={() => setConfirming(true)}
          >
            {copy.removeLesson}
          </Button>
        </>
      ) : (
        <p className="text-sm">{copy.noLesson}</p>
      )}
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={copy.removeLessonTitle}
        body={copy.removeLessonBody}
        action={copy.removeLesson}
        pendingAction={copy.removing}
        pending={remove.isPending}
        destructive
        onConfirm={confirm}
      />
    </Section>
  );
}

function RecordBody({ record }: { record: ExperimentRecord }) {
  const { t, locale } = useI18n();
  const copy = t.improve.technical;
  const result = record.result ?? {};
  const { ledger, selection } = result;
  const stages = Object.values(result.stages ?? {});
  const rollouts = Object.values(result.rollouts ?? {});
  const names = (labels: string[]) =>
    labels
      .map((label) => `${label} (${runName(label, record.k, t)})`)
      .join(", ");
  const size = (bytes: number) =>
    new Intl.NumberFormat(locale, {
      style: "unit",
      unit: "kilobyte",
      maximumFractionDigits: 1,
    }).format(bytes / 1000);

  return (
    <div className="flex min-w-0 flex-col gap-6 border-t p-4">
      <p className="text-muted-foreground text-sm">{copy.hint}</p>
      <Facts
        items={[
          [copy.experiment, record.experiment_id],
          [copy.size, String(record.k)],
          [copy.mode, t.improve.start.modes[record.mode]],
          [
            copy.runModel,
            record.run_context?.model_name ?? t.improve.start.runModelAutomatic,
          ],
          [
            copy.editorModel,
            record.editor_model ?? t.improve.start.editorModelDefault,
          ],
          [
            copy.seed,
            record.seed &&
              copy.seedValue(record.seed.files, size(record.seed.bytes)),
          ],
          [copy.rollouts, ledger && copy.spent(ledger.R, ledger.expected_R)],
          [copy.sessions, ledger && copy.spent(ledger.P, ledger.expected_P)],
          [
            copy.time,
            ledger && formatRunDuration(ledger.seconds, t.runDuration),
          ],
          [copy.lastStep, result.step],
        ]}
      />
      {selection && (
        <Section title={copy.selection}>
          <p className="text-sm">{copy.selectionMethods[selection.method]}</p>
          <Facts
            items={[
              [copy.pool, names(selection.pool)],
              [copy.dropped, names(selection.dropped)],
            ]}
          />
          {selection.why && <PlainText>{selection.why}</PlainText>}
        </Section>
      )}
      {stages.length > 0 && (
        <Section title={copy.stages}>
          <ul className="flex flex-col gap-3">
            {stages.map((stage) => (
              <Stage key={stage.label} stage={stage} k={record.k} />
            ))}
          </ul>
        </Section>
      )}
      {rollouts.length > 0 && (
        <Section title={copy.runs}>
          <ul className="flex flex-col gap-1.5 text-sm">
            {rollouts.map((rollout) => (
              <li
                key={rollout.label}
                className="flex flex-wrap items-center gap-x-3 gap-y-1"
              >
                <span className="font-mono text-xs">{rollout.label}</span>
                <span>{runName(rollout.label, record.k, t)}</span>
                <span className="text-muted-foreground text-xs">
                  {rollout.status}
                </span>
                {rollout.thread_id && (
                  <Link
                    className="underline underline-offset-4"
                    href={pathOfThread(rollout.thread_id)}
                  >
                    {t.improve.run.openRun}
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {result.reflection?.error && (
        <p className="text-destructive text-sm break-words">
          {result.reflection.error}
        </p>
      )}
      {result.reflection?.edits && (
        <Section title={copy.edits}>
          <PlainText>{result.reflection.edits}</PlainText>
        </Section>
      )}
      <LessonSection record={record} />
    </div>
  );
}

/** How the experiment ran, for people who want to check it. Closed at first. */
export function TechnicalRecord({ record }: { record: ExperimentRecord }) {
  const { t } = useI18n();
  return (
    <Collapsible
      className="min-w-0 rounded-lg border"
      data-testid="improve-technical"
    >
      <CollapsibleTrigger className="group hover:bg-accent focus-visible:ring-ring/50 flex min-h-11 w-full items-center gap-2 rounded-lg px-4 py-3 text-left text-sm font-medium focus-visible:ring-[3px] focus-visible:outline-none">
        <ChevronRightIcon
          aria-hidden
          className="size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90"
        />
        {t.improve.technical.title}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <RecordBody record={record} />
      </CollapsibleContent>
    </Collapsible>
  );
}
