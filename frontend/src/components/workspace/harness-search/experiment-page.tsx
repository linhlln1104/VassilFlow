"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { GatewayApiError } from "@/core/api/errors";
import {
  experimentFailure,
  experimentStatus,
  isExperimentActive,
  pathOfExperiment,
  productOf,
  resultLabels,
  shortTask,
  sourceName,
  startSourceOf,
  summaryOf,
} from "@/core/harness-search/experiment";
import { useExperiment } from "@/core/harness-search/hooks";
import type {
  ExperimentDecision,
  ExperimentRecord,
} from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { pathOfThread } from "@/core/threads/utils";
import { formatTimeAgo } from "@/core/utils/datetime";

import { CompareResults } from "./compare-results";
import { CostCard } from "./cost-card";
import { Fold } from "./fold";
import {
  errorDescription,
  ImprovePageFrame,
  StatusBadge,
} from "./improve-page-frame";
import { ProgressCard } from "./progress-card";
import { runName } from "./run-parts";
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
        {plainUsable && failure !== "selection_failed" && !record.decision && (
          <p>{t.improve.plainUsable}</p>
        )}
        {message && (
          <p className="max-w-full break-words">
            {t.improve.serverMessage}: {message}
          </p>
        )}
        {record.source_title !== null && (
          <Button variant="outline" size="sm" onClick={onStartAgain}>
            {t.improve.startAgain}
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}

function ExperimentView({ record }: { record: ExperimentRecord }) {
  const { t, locale } = useI18n();
  const router = useRouter();
  const [startOpen, setStartOpen] = useState(false);
  const active = isExperimentActive(record);
  const title = shortTask(record.task);
  const sourceGone = record.source_title === null;
  const { plain } = resultLabels(record);
  const plainRun = plain ? record.result?.rollouts?.[plain] : undefined;
  const plainUsable = Boolean(plainRun && productOf(plainRun) === "valid");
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
          {record.source_title !== undefined && (
            <span className="text-muted-foreground min-w-0 text-xs break-words">
              {sourceGone
                ? t.improve.sourceDeleted
                : t.improve.from(sourceName(record, t.pages.untitled))}
            </span>
          )}
        </div>
        <h1 className="text-xl font-semibold break-words">{title}</h1>
        {title !== record.task.trim() && (
          <Fold title={t.improve.results.fullRequest} bordered={false}>
            <p
              data-testid="improve-task"
              className="text-sm break-words whitespace-pre-wrap"
            >
              {record.task}
            </p>
          </Fold>
        )}
        <div className="flex flex-wrap gap-2">
          {!sourceGone && (
            <Button asChild variant="outline" size="sm">
              <Link href={pathOfThread(record.source_thread_id)}>
                {t.improve.openChat}
              </Link>
            </Button>
          )}
          {!sourceGone && !active && !experimentFailure(summaryOf(record)) && (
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
      {(!active || record.result?.chosen) && <CompareResults record={record} />}
      <CostCard record={record} />
      <TechnicalRecord record={record} />
      <StartDialog
        open={startOpen}
        onOpenChange={setStartOpen}
        source={startSourceOf(record)}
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
