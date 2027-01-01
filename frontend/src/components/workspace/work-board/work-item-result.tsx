"use client";

import { FileIcon, InfoIcon } from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { MarkdownContent } from "@/components/workspace/messages/markdown-content";
import { createMarkdownLinkComponent } from "@/components/workspace/messages/markdown-link";
import { urlOfArtifact } from "@/core/artifacts/utils";
import { useI18n } from "@/core/i18n/hooks";
import {
  artifactPathOfWorkFile,
  excerpt,
  openObjection,
  resultRemarks,
  workDelivery,
  workParts,
  workPoints,
  workResult,
  type WorkResult,
} from "@/core/work-board/board";
import { usePickedPoints } from "@/core/work-board/picked-points";
import type { WorkItemDetail } from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { WorkItemChecks } from "./work-item-checks";
import { PickablePoint, WorkPointList } from "./work-item-reason";
import { verdictLabel } from "./work-item-state";

const FILES_SHOWN = 8;

/**
 * The files as links that open them from `threadId`; plain text without one,
 * and for a file that no longer exists.
 */
export function WorkFileList({
  files,
  deleted = [],
  threadId,
}: {
  files: readonly string[];
  deleted?: readonly string[];
  threadId: string | null;
}) {
  const { t } = useI18n();
  const [all, setAll] = useState(false);
  const shown = all ? files : files.slice(0, FILES_SHOWN);
  const hidden = files.length - shown.length;
  return (
    <div className="flex min-w-0 flex-col items-start gap-1">
      <ul className="flex w-full min-w-0 flex-col gap-1">
        {shown.map((file) => (
          <li key={file} className="flex min-w-0 items-start gap-1.5 text-xs">
            <FileIcon
              aria-hidden
              className="text-muted-foreground mt-0.5 size-3.5 shrink-0"
            />
            {deleted.includes(file) ? (
              <span className="text-muted-foreground min-w-0 break-all">
                <span className="font-mono line-through">{file}</span>{" "}
                {t.workBoard.result.deleted}
              </span>
            ) : threadId ? (
              <a
                href={urlOfArtifact({
                  filepath: artifactPathOfWorkFile(file),
                  threadId,
                })}
                target="_blank"
                rel="noopener noreferrer"
                className="min-w-0 font-mono break-all underline-offset-2 hover:underline"
              >
                {file}
              </a>
            ) : (
              <span className="min-w-0 font-mono break-all">{file}</span>
            )}
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto px-0 text-xs"
          onClick={() => setAll(true)}
        >
          {t.workBoard.result.moreFiles(hidden)}
        </Button>
      )}
    </div>
  );
}

/** The result in words, for work that changed no file. */
function WorkReports({
  reports,
  threadId,
}: {
  reports: WorkResult["reports"];
  threadId: string | null;
}) {
  const { t } = useI18n();
  // Files that a report names are in the item's own session.
  const components = useMemo(
    () => (threadId ? { a: createMarkdownLinkComponent(threadId) } : undefined),
    [threadId],
  );
  return (
    <section
      aria-label={t.workBoard.result.report}
      // A scroll box without focusable content is out of reach by keyboard.
      tabIndex={0}
      data-testid="work-reports"
      className="bg-muted/40 flex max-h-80 min-w-0 flex-col gap-3 overflow-auto rounded-md border p-3 break-words"
    >
      {reports.map(({ key, title, text }) => (
        <div key={key} className="flex min-w-0 flex-col gap-1">
          {reports.length > 1 && (
            <h4 className="font-medium">
              {key} {title}
            </h4>
          )}
          <MarkdownContent
            content={text}
            isLoading={false}
            components={components}
          />
        </div>
      ))}
    </section>
  );
}

/** The points that sent nothing back, rare faults first, then those beyond the request; the redo button sends the picked ones back. */
function WorkResultPoints({ item }: { item: WorkItemDetail }) {
  const { t } = useI18n();
  const r = t.workBoard.result;
  const { points, isPicked, toggle } = usePickedPoints(item);
  // A pick is the place of the point in the whole list.
  const placed = points.map((point, index) => ({ point, index }));
  const rare = placed.filter(({ point }) => point.kind === "later");
  const extra = placed.filter(({ point }) => point.kind === "extra");
  const small = placed.filter(
    ({ point }) => point.kind !== "later" && point.kind !== "extra",
  );
  const groups = [
    { id: "rare", title: r.rare(rare.length), hint: r.rareHint, rows: rare },
    {
      id: "extra",
      title: r.extra(extra.length),
      hint: r.extraHint,
      rows: extra,
    },
    {
      id: "points",
      title: r.points(small.length),
      hint: r.pointsHint,
      rows: small,
    },
  ];
  return groups.map(
    ({ id, title, hint, rows }) =>
      rows.length > 0 && (
        <fieldset
          key={id}
          data-testid={`work-result-${id}`}
          className="flex min-w-0 flex-col gap-2"
        >
          <legend className="mb-1 font-medium">{title}</legend>
          <p className="text-muted-foreground text-xs">{hint}</p>
          {rows.map(({ point, index }) => (
            <PickablePoint
              key={index}
              point={point}
              partKey={point.key !== item.key ? point.key : undefined}
              checked={isPicked(index)}
              onToggle={() => toggle(index)}
            />
          ))}
        </fieldset>
      ),
  );
}

/**
 * What a finished item offers: its files or else the agents' report, the last
 * review, the checks, and what speaks against accepting it.
 */
export function WorkItemResult({
  item,
  lookups,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
}) {
  const { t } = useI18n();
  const r = t.workBoard.result;
  const p = t.workBoard.proposal;
  const { files, deleted, reports, review, checks } = workResult(item);
  const remarks = resultRemarks(item);
  const objections = remarks?.objections ?? [];
  const objection = openObjection(item);
  const objected = objections.length > 0 || Boolean(objection);
  const reviewPoints = workPoints(review?.points);
  // What an agent said it ran is no news next to the server's own run.
  const serverRan = remarks?.checks && remarks.checks.tests.state !== "not_run";
  const several = workParts(item).length > 1;
  const reviewer = review?.agent
    ? (lookups.agentNames.get(review.agent) ?? review.agent)
    : t.workBoard.sheet.reviewer;
  // Nothing is ready while the reviewer or the server's run asks for changes.
  const lead = [
    !objected && p.ready,
    item.source_thread_id && files.length > 0 && p.copiesToChat,
  ].filter(Boolean);
  return (
    <div className="flex min-w-0 flex-col gap-2 text-sm">
      {lead.length > 0 && (
        <p className="text-muted-foreground">{lead.join(" ")}</p>
      )}
      <p className="font-medium">
        {files.length > 0 ? r.files(files.length) : r.noFiles}
      </p>
      {files.length > 0 && (
        <WorkFileList
          files={files}
          deleted={deleted}
          threadId={item.home_thread_id}
        />
      )}
      {reports.length > 0 && (
        <WorkReports reports={reports} threadId={item.home_thread_id} />
      )}
      {reviewPoints.length > 0 && !objected && !remarks?.points.length && (
        <div className="flex min-w-0 flex-col gap-1 text-xs">
          <p className="font-medium">{r.review(reviewer)}:</p>
          <WorkPointList points={reviewPoints} />
        </div>
      )}
      {review?.notes && reviewPoints.length === 0 && !objected && (
        <p className="text-muted-foreground text-xs break-words whitespace-pre-wrap">
          <span className="text-foreground font-medium">
            {r.review(reviewer)}:{" "}
          </span>
          {excerpt(review.notes, 600)}
        </p>
      )}
      {checks.length > 0 && !serverRan && (
        <p className="text-muted-foreground text-xs">
          <span className="text-foreground font-medium">{r.checks}: </span>
          {checks
            .map(({ key, verdict }) =>
              several
                ? `${key} ${verdictLabel(verdict, t)}`
                : verdictLabel(verdict, t),
            )
            .join(" · ")}
        </p>
      )}
      {objected && (
        <section
          aria-label={r.objection}
          tabIndex={0}
          data-testid="work-objection"
          className="border-run-attention max-h-60 overflow-auto border-l-2 pl-3"
        >
          <p className="font-medium">{r.objection}</p>
          {objections.length > 0 ? (
            <WorkPointList points={objections} />
          ) : (
            <p className="break-words whitespace-pre-wrap">{objection}</p>
          )}
        </section>
      )}
      <WorkResultPoints item={item} />
      {remarks?.checks && (
        <WorkItemChecks
          item={item}
          checks={remarks.checks}
          broken={remarks.broken}
        />
      )}
      {remarks?.notRun && !remarks.checks && (
        <p className="flex items-start gap-1.5">
          <InfoIcon
            aria-hidden
            className="text-muted-foreground mt-0.5 size-4 shrink-0"
          />
          {r.notRun}
        </p>
      )}
      {/* The objection comes a second time as the reason; any other reason is
          why the result did not go into the chat by itself. */}
      {item.blocked_reason && !objected && (
        <p className="break-words whitespace-pre-wrap">{item.blocked_reason}</p>
      )}
    </div>
  );
}

/** Where the files of an accepted item went. */
export function WorkItemDelivery({ item }: { item: WorkItemDetail }) {
  const { t } = useI18n();
  const r = t.workBoard.result;
  const delivery = workDelivery(item);
  const result = workResult(item);
  const files = delivery?.files ?? result.files;
  const chat = delivery ? item.source_thread_id : null;
  if (files.length === 0 && !delivery?.aside.length) {
    return (
      <div className="flex min-w-0 flex-col gap-2 text-sm">
        <p>{r.noFiles}</p>
        {result.reports.length > 0 && (
          <WorkReports
            reports={result.reports}
            threadId={item.home_thread_id}
          />
        )}
      </div>
    );
  }
  return (
    <div className="flex min-w-0 flex-col gap-2 text-sm">
      {files.length > 0 && (
        <>
          <p>{chat ? r.delivered(files.length) : r.kept}</p>
          <WorkFileList
            files={files}
            deleted={delivery ? delivery.deleted : result.deleted}
            threadId={chat ?? item.home_thread_id}
          />
        </>
      )}
      {delivery && delivery.aside.length > 0 && (
        <>
          <p>{r.aside}</p>
          <WorkFileList files={delivery.aside} threadId={chat} />
        </>
      )}
    </div>
  );
}
