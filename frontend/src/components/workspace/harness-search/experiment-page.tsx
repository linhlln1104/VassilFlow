"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Field } from "@/components/workspace/work-board/work-pickers";
import { GatewayApiError } from "@/core/api/errors";
import {
  experimentFailure,
  experimentStatus,
  isExperimentActive,
  leftResult,
  pathOfExperiment,
  resultLabels,
  summaryOf,
} from "@/core/harness-search/experiment";
import {
  useAcceptResult,
  useDeclineResult,
  useExperiment,
} from "@/core/harness-search/hooks";
import type {
  ExperimentDecision,
  ExperimentRecord,
} from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";

import { ConfirmDialog } from "./confirm-dialog";
import {
  errorDescription,
  ImprovePageFrame,
  StatusBadge,
} from "./improve-page-frame";
import { ProgressCard } from "./progress-card";
import { ResultCard, runName, type ResultAction } from "./result-card";
import { StartDialog } from "./start-dialog";
import { TechnicalRecord } from "./technical-record";

function DecisionNotice({
  decision,
  record,
}: {
  decision: ExperimentDecision;
  record: ExperimentRecord;
}) {
  const { t } = useI18n();
  const copy = t.improve.decision;
  const accepted = decision.action === "accepted";
  return (
    <div
      role="status"
      data-testid="improve-decision"
      className="bg-card flex flex-col items-start gap-2 rounded-lg border p-4 text-sm"
    >
      <p className="font-medium">
        {accepted ? copy.acceptedTitle : copy.declinedTitle}
      </p>
      <p className="text-muted-foreground">
        {accepted
          ? copy.acceptedBody(
              runName(decision.label, record.k, t),
              decision.files.length,
            )
          : copy.declinedBody}
      </p>
      {accepted && (
        <Button asChild size="sm">
          <Link href={pathOfThread(record.source_thread_id)}>
            {t.improve.openChat}
          </Link>
        </Button>
      )}
    </div>
  );
}

function FailureNotice({
  record,
  plainUsable,
  onStartAgain,
}: {
  record: ExperimentRecord;
  plainUsable: boolean;
  onStartAgain: () => void;
}) {
  const { t } = useI18n();
  const failure = experimentFailure(summaryOf(record));
  if (!failure) return null;
  const copy = t.improve.failures[failure];
  const message = record.result?.error ?? record.error;
  return (
    <Alert data-testid={`improve-failure-${failure}`}>
      <AlertTitle className="line-clamp-none">{copy.title}</AlertTitle>
      <AlertDescription className="gap-2">
        <p>{copy.body}</p>
        {!record.decision && <p>{t.improve.chatUnchanged}</p>}
        {plainUsable && !record.decision && <p>{t.improve.plainUsable}</p>}
        {message && (
          <p className="max-w-full break-words">
            {t.improve.serverMessage}: {message}
          </p>
        )}
        <Button variant="outline" size="sm" onClick={onStartAgain}>
          {t.improve.startAgain}
        </Button>
      </AlertDescription>
    </Alert>
  );
}

function Results({ record }: { record: ExperimentRecord }) {
  const { t } = useI18n();
  const copy = t.improve.results;
  const accept = useAcceptResult();
  const decline = useDeclineResult();
  const [picked, setPicked] = useState("");
  const [declining, setDeclining] = useState(false);
  const { experiment_id: experimentId, k } = record;
  const rollouts = record.result?.rollouts ?? {};
  const { offered, plain, others } = resultLabels(record);
  const labels = [offered, plain, ...others].filter(
    (label): label is string => label !== null,
  );
  if (labels.length === 0) return null;
  const anyUsable = labels.some((label) => leftResult(rollouts[label]));

  const actionOf = (label: string): ResultAction | undefined => {
    if (record.decision) return undefined;
    const attempted = accept.variables?.label === label;
    return {
      label: label === offered || !offered ? copy.accept : copy.acceptOther,
      primary: label === offered,
      pending: accept.isPending && attempted,
      disabled: accept.isPending || decline.isPending,
      error: attempted ? accept.error : null,
      onAccept: () =>
        accept.mutate(
          { experimentId, label },
          { onSuccess: () => toast.success(copy.acceptedToast) },
        ),
    };
  };

  const confirmDecline = () =>
    decline.mutate(experimentId, {
      onSuccess: () => setDeclining(false),
      onError: (error) =>
        toast.error(copy.declineFailed, {
          description: errorDescription(error),
        }),
    });

  const other = others.includes(picked) ? rollouts[picked] : undefined;

  return (
    <section aria-label={copy.title} className="flex min-w-0 flex-col gap-4">
      {!record.decision && anyUsable && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-muted-foreground min-w-0 flex-1 basis-64 text-sm">
            {copy.acceptHint}
          </p>
          <Button
            variant="outline"
            size="sm"
            disabled={accept.isPending || decline.isPending}
            onClick={() => setDeclining(true)}
          >
            {copy.decline}
          </Button>
        </div>
      )}
      <div className="grid min-w-0 items-start gap-4 xl:grid-cols-2">
        {offered && (
          <ResultCard
            experimentId={experimentId}
            rollout={rollouts[offered]!}
            k={k}
            title={copy.offered}
            hint={
              record.result?.harness_changed === false
                ? copy.offeredUnchangedHint
                : copy.offeredHint
            }
            action={actionOf(offered)}
          />
        )}
        {plain && (
          <ResultCard
            experimentId={experimentId}
            rollout={rollouts[plain]!}
            k={k}
            title={copy.plain}
            hint={copy.plainHint}
            action={actionOf(plain)}
          />
        )}
      </div>
      {others.length > 0 && (
        <div className="max-w-md">
          <Field id="improve-other-run" label={copy.pickOther}>
            <Select value={picked} onValueChange={setPicked}>
              <SelectTrigger id="improve-other-run" className="w-full">
                <SelectValue placeholder={copy.pickOtherPlaceholder} />
              </SelectTrigger>
              <SelectContent>
                {others.map((label) => (
                  <SelectItem key={label} value={label}>
                    {runName(label, k, t)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        </div>
      )}
      {other && (
        <ResultCard
          key={other.label}
          experimentId={experimentId}
          rollout={other}
          k={k}
          title={copy.other}
          action={actionOf(other.label)}
        />
      )}
      <ConfirmDialog
        open={declining}
        onOpenChange={setDeclining}
        title={copy.declineTitle}
        body={copy.declineBody}
        action={copy.decline}
        pendingAction={copy.declining}
        pending={decline.isPending}
        onConfirm={confirmDecline}
      />
    </section>
  );
}

function ExperimentView({ record }: { record: ExperimentRecord }) {
  const { t, locale } = useI18n();
  const router = useRouter();
  const [startOpen, setStartOpen] = useState(false);
  const active = isExperimentActive(record);
  const { plain } = resultLabels(record);
  const plainUsable = Boolean(
    plain && leftResult(record.result?.rollouts?.[plain]),
  );
  const startAgain = () => setStartOpen(true);

  return (
    <>
      <header className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/workspace/improve"
            className="text-muted-foreground hover:text-foreground text-sm underline-offset-4 hover:underline"
          >
            {t.improve.name}
          </Link>
          <StatusBadge status={experimentStatus(summaryOf(record))} />
          {record.created_at && (
            <span className="text-muted-foreground text-xs">
              {t.improve.started(formatTimeAgo(record.created_at, locale))}
            </span>
          )}
        </div>
        <h1 className="sr-only">{t.improve.request}</h1>
        <p
          data-testid="improve-task"
          className="max-h-60 overflow-y-auto text-lg font-medium break-words whitespace-pre-wrap"
        >
          {record.task}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href={pathOfThread(record.source_thread_id)}>
              {t.improve.openChat}
            </Link>
          </Button>
          {!active && !experimentFailure(summaryOf(record)) && (
            <Button variant="outline" size="sm" onClick={startAgain}>
              {t.improve.startAgain}
            </Button>
          )}
        </div>
      </header>
      {record.decision && (
        <DecisionNotice decision={record.decision} record={record} />
      )}
      {active && <ProgressCard record={record} />}
      <FailureNotice
        record={record}
        plainUsable={plainUsable}
        onStartAgain={startAgain}
      />
      {/* Before the offer there is nothing to decide between. */}
      {(!active || record.result?.chosen) && <Results record={record} />}
      <TechnicalRecord record={record} />
      <StartDialog
        open={startOpen}
        onOpenChange={setStartOpen}
        source={{
          threadId: record.source_thread_id,
          projectId: record.project_id,
          task: record.task,
          k: record.k,
          mode: record.mode,
          editorModel: record.editor_model,
        }}
        onStarted={(id) => router.push(pathOfExperiment(id))}
      />
    </>
  );
}

function ExperimentContent({ experimentId }: { experimentId: string }) {
  const { t } = useI18n();
  const query = useExperiment(experimentId);
  // A failed refresh keeps the record that is already on screen.
  if (query.data) {
    return <ExperimentView key={experimentId} record={query.data} />;
  }
  if (query.isError) {
    const missing =
      query.error instanceof GatewayApiError && query.error.status === 404;
    return (
      <div role="alert" className="flex flex-col items-start gap-3 text-sm">
        <p className={missing ? undefined : "text-destructive"}>
          {missing
            ? t.improve.notFound
            : `${t.improve.loadFailed} ${errorDescription(query.error) ?? ""}`}
        </p>
        <div className="flex gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href="/workspace/improve">{t.improve.name}</Link>
          </Button>
          {!missing && (
            <Button variant="outline" size="sm" onClick={() => query.refetch()}>
              {t.improve.retry}
            </Button>
          )}
        </div>
      </div>
    );
  }
  return (
    <>
      <Skeleton className="h-8 w-64 max-w-full" />
      <Skeleton className="h-48 w-full" />
    </>
  );
}

/** `/workspace/improve/<id>`: progress, the results and the decision. */
export function ExperimentPage({ experimentId }: { experimentId: string }) {
  return (
    <ImprovePageFrame>
      <ExperimentContent experimentId={experimentId} />
    </ImprovePageFrame>
  );
}
