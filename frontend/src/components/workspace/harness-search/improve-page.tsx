"use client";

import { PlusIcon, SearchIcon } from "lucide-react";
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
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspacePageHeading } from "@/components/workspace/workspace-page";
import {
  EXPERIMENT_GROUPS,
  filterExperiments,
  groupOfExperiment,
  pathOfExperiment,
  startSourceOf,
  type StartSource,
} from "@/core/harness-search/experiment";
import { useExperiments } from "@/core/harness-search/hooks";
import type { ExperimentSummary } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";

import { ExperimentRow } from "./experiment-row";
import { ExperimentsDeleteDialog } from "./experiments-delete-dialog";
import { errorDescription, ImprovePageFrame } from "./improve-page-frame";
import { LessonList } from "./lesson-list";
import { StartDialog } from "./start-dialog";

function ExperimentList({
  onStart,
}: {
  onStart: (source: StartSource | null) => void;
}) {
  const { t } = useI18n();
  const copy = t.improve;
  const query = useExperiments();
  const [words, setWords] = useState("");
  const [leaving, setLeaving] = useState<ExperimentSummary[] | null>(null);
  // A failed refresh keeps the list that is already on screen.
  if (query.isError && !query.data) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2 text-sm">
        <p className="text-destructive">
          {copy.loadFailed} {errorDescription(query.error)}
        </p>
        <Button variant="outline" size="sm" onClick={() => query.refetch()}>
          {copy.retry}
        </Button>
      </div>
    );
  }
  if (!query.data) return <Skeleton className="h-48 w-full" />;
  const all = query.data.experiments;
  if (all.length === 0) {
    return (
      <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyTitle>{copy.emptyTitle}</EmptyTitle>
          <EmptyDescription>{copy.emptyDescription}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button variant="outline" size="sm" onClick={() => onStart(null)}>
            {copy.newRequest}
          </Button>
        </EmptyContent>
      </Empty>
    );
  }
  const shown = filterExperiments(all, words);
  return (
    <>
      <InputGroup className="max-w-sm">
        <InputGroupAddon>
          <SearchIcon />
        </InputGroupAddon>
        <InputGroupInput
          type="search"
          value={words}
          placeholder={copy.search}
          aria-label={copy.search}
          onChange={(event) => setWords(event.target.value)}
        />
      </InputGroup>
      {shown.length === 0 && (
        <p className="text-muted-foreground text-sm">{copy.noMatches}</p>
      )}
      {EXPERIMENT_GROUPS.map((group) => {
        const items = shown.filter((item) => groupOfExperiment(item) === group);
        if (items.length === 0) return null;
        const title = copy.groups[group];
        return (
          <section
            key={group}
            aria-label={title}
            data-testid={`improve-group-${group}`}
            className="flex min-w-0 flex-col gap-2"
          >
            <div className="flex min-h-8 items-center justify-between gap-3">
              <h2 className="text-sm font-medium">
                {title}{" "}
                <span className="text-muted-foreground font-normal">
                  {items.length}
                </span>
              </h2>
              {group === "done" && items.length > 1 && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground"
                  onClick={() => setLeaving(items)}
                >
                  {copy.remove.clearDone}
                </Button>
              )}
            </div>
            <ul className="divide-y rounded-lg border">
              {items.map((item) => (
                <ExperimentRow
                  key={item.experiment_id}
                  item={item}
                  group={group}
                  onStartAgain={(again) => onStart(startSourceOf(again))}
                  onDelete={(gone) => setLeaving([gone])}
                />
              ))}
            </ul>
          </section>
        );
      })}
      {leaving && (
        <ExperimentsDeleteDialog
          items={leaving}
          onClose={() => setLeaving(null)}
        />
      )}
    </>
  );
}

function ImproveContent() {
  const { t } = useI18n();
  const router = useRouter();
  const [startOpen, setStartOpen] = useState(false);
  const [source, setSource] = useState<StartSource | null>(null);
  const start = (from: StartSource | null) => {
    setSource(from);
    setStartOpen(true);
  };
  return (
    <>
      <WorkspacePageHeading
        title={t.improve.name}
        description={t.improve.description}
        actions={
          <Button onClick={() => start(null)}>
            <PlusIcon />
            {t.improve.newRequest}
          </Button>
        }
      />
      <ExperimentList onStart={start} />
      <LessonList />
      <StartDialog
        open={startOpen}
        onOpenChange={setStartOpen}
        source={source}
        onStarted={(id) => router.push(pathOfExperiment(id))}
      />
    </>
  );
}

/** `/workspace/improve`: every experiment of the user, those that wait for a choice first. */
export function ImprovePage() {
  return (
    <ImprovePageFrame>
      <ImproveContent />
    </ImprovePageFrame>
  );
}
