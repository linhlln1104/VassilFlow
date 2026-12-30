"use client";

import { CheckIcon, CircleIcon, Loader2Icon } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import {
  experimentProgress,
  type PhaseProgress,
} from "@/core/harness-search/experiment";
import { useCancelExperiment } from "@/core/harness-search/hooks";
import type { ExperimentRecord } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { formatTokens } from "@/core/work-board/board";
import { cn } from "@/lib/utils";

import { Elapsed } from "./elapsed";
import { errorDescription } from "./improve-page-frame";

function PhaseRow({ phase }: { phase: PhaseProgress }) {
  const { t } = useI18n();
  const copy = t.improve.progress;
  const finished = phase.done >= phase.total;
  const Icon = finished ? CheckIcon : phase.current ? Loader2Icon : CircleIcon;
  return (
    <li
      aria-current={phase.current ? "step" : undefined}
      className={cn(
        "flex min-w-0 items-start gap-2 text-sm",
        phase.current
          ? "font-medium"
          : finished
            ? undefined
            : "text-muted-foreground",
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          "mt-0.5 size-4 shrink-0",
          phase.current && "motion-safe:animate-spin",
        )}
      />
      <span className="min-w-0 flex-1">{copy.phases[phase.phase]}</span>
      <span className="sr-only">
        {finished ? copy.finished : phase.current ? copy.current : copy.waiting}
      </span>
      {phase.total > 1 && (
        <span className="text-muted-foreground shrink-0 tabular-nums">
          {phase.done}/{phase.total}
        </span>
      )}
    </li>
  );
}

export function ProgressCard({ record }: { record: ExperimentRecord }) {
  const { t, locale } = useI18n();
  const tokens = record.result?.cost?.total.total_tokens;
  const copy = t.improve.progress;
  const cancel = useCancelExperiment();
  const progress = experimentProgress(record);
  const ready = Boolean(record.result?.chosen);

  const stop = () =>
    cancel.mutate(record.experiment_id, {
      onSuccess: () => toast.success(copy.stopped),
      onError: (error) =>
        toast.error(copy.stopFailed, { description: errorDescription(error) }),
    });

  return (
    <section
      aria-label={copy.title}
      data-testid="improve-progress"
      className="bg-card flex flex-col gap-3 rounded-lg border p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 basis-60 flex-col gap-1">
          <h2 className="text-base font-semibold">{copy.title}</h2>
          <p className="text-muted-foreground text-sm">
            {ready && !record.decision ? copy.readyEarly : copy.note}
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          disabled={cancel.isPending}
          onClick={stop}
        >
          {cancel.isPending ? copy.stopping : copy.stop}
        </Button>
      </div>
      <Progress
        value={(progress.done / progress.total) * 100}
        aria-label={copy.title}
        aria-valuetext={copy.count(progress.done, progress.total)}
      />
      <p className="text-muted-foreground flex flex-wrap gap-x-1.5 text-xs">
        <span aria-live="polite">
          {copy.count(progress.done, progress.total)}
        </span>
        {record.started_at && (
          <span>
            <span aria-hidden>· </span>
            <Elapsed since={record.started_at} />
          </span>
        )}
        {Boolean(tokens) && (
          <span>
            <span aria-hidden>· </span>
            {t.improve.tokensUsed(formatTokens(tokens ?? 0, locale))}
          </span>
        )}
      </p>
      <ol className="flex flex-col gap-2">
        {progress.phases.map((phase) => (
          <PhaseRow key={phase.phase} phase={phase} />
        ))}
      </ol>
    </section>
  );
}
