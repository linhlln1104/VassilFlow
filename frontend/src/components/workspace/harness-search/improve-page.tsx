"use client";

import { ChevronRightIcon, PlusIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import {
  experimentStatus,
  pathOfExperiment,
} from "@/core/harness-search/experiment";
import { useExperiments } from "@/core/harness-search/hooks";
import type { ExperimentSummary } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { formatTimeAgo } from "@/core/utils/datetime";

import {
  errorDescription,
  ImprovePageFrame,
  StatusBadge,
} from "./improve-page-frame";
import { StartDialog } from "./start-dialog";

function ExperimentRow({ item }: { item: ExperimentSummary }) {
  const { t, locale } = useI18n();
  return (
    <li>
      <Link
        href={pathOfExperiment(item.experiment_id)}
        className="hover:bg-accent focus-visible:ring-ring/50 flex min-h-14 min-w-0 items-center gap-3 px-4 py-3 transition-colors focus-visible:ring-[3px] focus-visible:outline-none focus-visible:ring-inset"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="line-clamp-2 text-sm font-medium break-words">
            {item.task}
          </span>
          {item.created_at && (
            <span className="text-muted-foreground text-xs">
              {t.improve.started(formatTimeAgo(item.created_at, locale))}
            </span>
          )}
        </span>
        <StatusBadge status={experimentStatus(item)} />
        <ChevronRightIcon
          aria-hidden
          className="text-muted-foreground size-4 shrink-0"
        />
      </Link>
    </li>
  );
}

function ExperimentList({ onStart }: { onStart: () => void }) {
  const { t } = useI18n();
  const query = useExperiments();
  // A failed refresh keeps the list that is already on screen.
  if (query.isError && !query.data) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2 text-sm">
        <p className="text-destructive">
          {t.improve.loadFailed} {errorDescription(query.error)}
        </p>
        <Button variant="outline" size="sm" onClick={() => query.refetch()}>
          {t.improve.retry}
        </Button>
      </div>
    );
  }
  if (!query.data) return <Skeleton className="h-48 w-full" />;
  if (query.data.length === 0) {
    return (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{t.improve.emptyTitle}</EmptyTitle>
          <EmptyDescription>{t.improve.emptyDescription}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button variant="outline" size="sm" onClick={onStart}>
            {t.improve.newRequest}
          </Button>
        </EmptyContent>
      </Empty>
    );
  }
  return (
    <ul
      className="divide-y rounded-lg border"
      aria-label={t.improve.listLabel}
      data-testid="improve-list"
    >
      {query.data.map((item) => (
        <ExperimentRow key={item.experiment_id} item={item} />
      ))}
    </ul>
  );
}

function ImproveContent() {
  const { t } = useI18n();
  const router = useRouter();
  const [startOpen, setStartOpen] = useState(false);
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
          <h1 className="text-2xl font-semibold">{t.improve.name}</h1>
          <p className="text-muted-foreground max-w-3xl text-sm">
            {t.improve.description}
          </p>
        </div>
        <Button size="sm" onClick={() => setStartOpen(true)}>
          <PlusIcon />
          {t.improve.newRequest}
        </Button>
      </div>
      <ExperimentList onStart={() => setStartOpen(true)} />
      <StartDialog
        open={startOpen}
        onOpenChange={setStartOpen}
        onStarted={(id) => router.push(pathOfExperiment(id))}
      />
    </>
  );
}

/** `/workspace/improve`: every experiment of the user, newest first. */
export function ImprovePage() {
  return (
    <ImprovePageFrame>
      <ImproveContent />
    </ImprovePageFrame>
  );
}
