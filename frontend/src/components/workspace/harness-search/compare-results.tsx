"use client";

import { ExternalLinkIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { resolveArtifactOpenURL } from "@/core/artifacts/viewer";
import {
  leftResult,
  previewableFirst,
  productOf,
  resultLabels,
  sandboxPath,
} from "@/core/harness-search/experiment";
import { useAcceptResult, useDeclineResult } from "@/core/harness-search/hooks";
import type { ExperimentRecord, Rollout } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { formatRunDuration } from "@/core/messages/run-duration";
import { getFileName } from "@/core/utils/files";
import { formatTokens } from "@/core/work-board/board";

import { AcceptError } from "./accept-error";
import { ConfirmDialog } from "./confirm-dialog";
import { errorDescription } from "./improve-page-frame";
import { RunFileChanges, RunFilePreview } from "./run-file";
import { RunAnswer, RunChecks, runName, RunProblems } from "./run-parts";

/** Stands for the answer among the files; no path is empty. */
const ANSWER = "";
/** More files than this are offered in a list instead of in a row. */
const MAX_FILE_BUTTONS = 6;

type View = "preview" | "changes";

function Why({
  record,
  nameOf,
}: {
  record: ExperimentRecord;
  nameOf: (label: string) => string;
}) {
  const { t } = useI18n();
  const copy = t.improve;
  const { selection, harness_changed: changed } = record.result ?? {};
  if (!selection) return null;
  const compared = selection.method === "selector" && selection.why;
  return (
    <section
      aria-label={copy.results.why}
      data-testid="improve-why"
      className="bg-muted/50 flex min-w-0 flex-col gap-1.5 rounded-lg p-4 text-sm"
    >
      <h2 className="font-medium">{copy.results.why}</h2>
      {compared ? (
        <p className="break-words whitespace-pre-wrap">{selection.why}</p>
      ) : (
        <p>{copy.technical.selectionMethods[selection.method]}</p>
      )}
      {compared && selection.id_map && (
        <p className="text-muted-foreground text-xs">
          {Object.entries(selection.id_map)
            .map(([letter, label]) =>
              copy.results.letter(letter, nameOf(label)),
            )
            .join(" · ")}
        </p>
      )}
      {changed === false && (
        <p className="text-muted-foreground">
          {copy.results.offeredUnchangedHint}
        </p>
      )}
    </section>
  );
}

function RunPicker({
  id,
  label,
  value,
  labels,
  nameOf,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  labels: string[];
  nameOf: (label: string) => string;
  onChange: (label: string) => void;
}) {
  return (
    <div className="flex min-w-0 items-center gap-2">
      <label htmlFor={id} className="text-muted-foreground shrink-0 text-sm">
        {label}
      </label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger
          id={id}
          size="sm"
          className="min-w-0 *:data-[slot=select-value]:truncate"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {labels.map((name) => (
            <SelectItem key={name} value={name}>
              {nameOf(name)}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

/** One result: the file or answer that both sides show now, and what the server found. */
function Side({
  experimentId,
  rollout,
  title,
  path,
  view,
}: {
  experimentId: string;
  rollout: Rollout;
  title: string;
  path: string;
  view: View;
}) {
  const { t, locale } = useI18n();
  const copy = t.improve.run;
  const product = productOf(rollout);
  const whole = product === "valid";
  const has = rollout.changed.includes(path);
  const deleted = rollout.deleted?.includes(path) === true;
  const facts = [
    copy.fileCount(rollout.changed.length),
    formatRunDuration(rollout.seconds, t.runDuration),
    rollout.tokens > 0 &&
      t.improve.tokensUsed(formatTokens(rollout.tokens, locale)),
  ].filter(Boolean);
  return (
    <article
      aria-label={title}
      data-testid={`improve-result-${rollout.label}`}
      className="flex min-w-0 flex-col gap-3"
    >
      <header className="flex min-w-0 items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-medium">{title}</h3>
            <Badge
              variant={whole ? "secondary" : "outline"}
              data-testid={`improve-product-${rollout.label}`}
            >
              {whole && rollout.verified
                ? copy.verified
                : copy.products[product]}
            </Badge>
          </div>
          <p className="text-muted-foreground text-xs">{facts.join(" · ")}</p>
        </div>
        {has && !deleted && (
          <Button asChild variant="ghost" size="icon-sm" className="shrink-0">
            <a
              href={resolveArtifactOpenURL({
                filepath: sandboxPath(path),
                threadId: rollout.thread_id,
              })}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={copy.openFile(path)}
            >
              <ExternalLinkIcon />
            </a>
          </Button>
        )}
      </header>
      <div className="bg-card h-[min(32rem,70vh)] min-w-0 overflow-hidden rounded-lg border">
        {path === ANSWER ? (
          <RunAnswer rollout={rollout} />
        ) : !has ? (
          <p className="text-muted-foreground p-4 text-sm">
            {t.improve.results.missingFile}
          </p>
        ) : deleted ? (
          <p className="text-muted-foreground p-4 text-sm">
            {t.improve.results.deletedFile}
          </p>
        ) : view === "changes" ? (
          <RunFileChanges
            experimentId={experimentId}
            path={path}
            rollout={rollout}
          />
        ) : (
          <RunFilePreview
            key={`${rollout.thread_id}:${path}`}
            path={path}
            rollout={rollout}
          />
        )}
      </div>
      <RunProblems rollout={rollout} />
      <RunChecks rollout={rollout} />
    </article>
  );
}

/** The one decision of an experiment. It stays in view while the results scroll. */
function DecisionBar({
  record,
  offered,
  options,
}: {
  record: ExperimentRecord;
  offered: string | null;
  options: { label: string; text: string; rollout: Rollout }[];
}) {
  const { t } = useI18n();
  const copy = t.improve.results;
  const accept = useAcceptResult();
  const decline = useDeclineResult();
  const [incomplete, setIncomplete] = useState<string | null>(null);
  const [declining, setDeclining] = useState(false);
  const experimentId = record.experiment_id;
  const busy = accept.isPending || decline.isPending;

  const take = (label: string, allowIncomplete: boolean) =>
    accept.mutate(
      { experimentId, label, allowIncomplete },
      { onSuccess: () => toast.success(copy.acceptedToast) },
    );
  const confirmDecline = () =>
    decline.mutate(experimentId, {
      onSuccess: () => setDeclining(false),
      onError: (error) =>
        toast.error(copy.declineFailed, {
          description: errorDescription(error),
        }),
    });

  return (
    <div
      data-testid="improve-decide"
      className="bg-background sticky bottom-0 z-10 flex min-w-0 flex-col gap-2 border-t py-3"
    >
      {accept.error != null && <AcceptError error={accept.error} />}
      <div className="flex flex-wrap items-center gap-2">
        {options.map(({ label, text, rollout }) => {
          const whole = productOf(rollout) === "valid";
          return (
            <Button
              key={label}
              size="sm"
              variant={label === offered && whole ? "default" : "outline"}
              className="h-auto min-h-8 max-w-full whitespace-normal"
              disabled={busy}
              onClick={() =>
                whole ? take(label, false) : setIncomplete(label)
              }
            >
              {accept.isPending && accept.variables.label === label
                ? copy.accepting
                : text}
            </Button>
          );
        })}
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          onClick={() => setDeclining(true)}
        >
          {copy.decline}
        </Button>
      </div>
      <p className="text-muted-foreground text-xs max-sm:hidden">
        {copy.acceptHint}
      </p>
      <ConfirmDialog
        open={incomplete !== null}
        onOpenChange={(open) => !open && setIncomplete(null)}
        title={copy.acceptAnywayTitle}
        body={copy.acceptAnywayBody}
        action={copy.acceptAnyway}
        pendingAction={copy.accepting}
        pending={accept.isPending}
        onConfirm={() => {
          if (incomplete) take(incomplete, true);
          setIncomplete(null);
        }}
      />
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
    </div>
  );
}

/** Two results side by side, on the same file, and the choice between them. */
export function CompareResults({ record }: { record: ExperimentRecord }) {
  const { t } = useI18n();
  const copy = t.improve.results;
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  const [file, setFile] = useState<string | null>(null);
  const [view, setView] = useState<View>("preview");
  const rollouts = record.result?.rollouts ?? {};
  const { offered, plain, others } = resultLabels(record);
  const labels = [offered, plain, ...others].filter(
    (label): label is string => label !== null,
  );
  const candidate = record.result?.candidates?.find((label) =>
    labels.includes(label),
  );
  const left = labels.includes(first)
    ? first
    : (offered ?? candidate ?? labels[0]);
  if (!left) return null;
  const right =
    labels.includes(second) && second !== left
      ? second
      : labels.find((label) => label !== left);

  const nameOf = (label: string) =>
    label === offered
      ? copy.offered
      : label === plain
        ? copy.plain
        : runName(label, record.k, t);
  const buttonOf = (label: string) =>
    label === offered
      ? copy.accept
      : label === plain
        ? copy.acceptPlain
        : copy.acceptRun(runName(label, record.k, t));

  const sides = [left, right].filter((label) => label !== undefined);
  const files = previewableFirst([
    ...new Set(sides.flatMap((label) => rollouts[label]!.changed)),
  ]);
  const path =
    file !== null && [...files, ANSWER].includes(file)
      ? file
      : (files[0] ?? ANSWER);
  // Two files of one name are told apart by their folder.
  const names = files.map(getFileName);
  const fileName = (name: string) =>
    name === ANSWER
      ? t.improve.run.answer
      : names.filter((other) => other === getFileName(name)).length > 1
        ? name
        : getFileName(name);
  const options = sides
    .filter((label) => leftResult(rollouts[label]))
    .map((label) => ({
      label,
      text: buttonOf(label),
      rollout: rollouts[label]!,
    }));

  return (
    <section aria-label={copy.title} className="flex min-w-0 flex-col gap-4">
      {offered && <Why record={record} nameOf={nameOf} />}
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-3">
        {files.length > MAX_FILE_BUTTONS ? (
          <Select
            value={path || "."}
            onValueChange={(value) => setFile(value === "." ? ANSWER : value)}
          >
            <SelectTrigger
              size="sm"
              aria-label={t.improve.run.file}
              className="max-w-full min-w-0 *:data-[slot=select-value]:truncate"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {files.map((name) => (
                <SelectItem key={name} value={name}>
                  {name}
                </SelectItem>
              ))}
              <SelectItem value=".">{t.improve.run.answer}</SelectItem>
            </SelectContent>
          </Select>
        ) : (
          <div
            role="group"
            aria-label={t.improve.run.file}
            className="flex min-w-0 flex-wrap gap-1"
          >
            {[...files, ANSWER].map((name) => (
              <Button
                key={name}
                size="sm"
                variant={name === path ? "secondary" : "ghost"}
                aria-pressed={name === path}
                title={name || undefined}
                className="max-w-full"
                onClick={() => setFile(name)}
              >
                <span className="truncate">{fileName(name)}</span>
              </Button>
            ))}
          </div>
        )}
        {path !== ANSWER && (
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            value={view}
            aria-label={copy.view}
            // An empty value is a click on the pressed one.
            onValueChange={(value) => value && setView(value as View)}
          >
            <ToggleGroupItem value="preview" className="px-3">
              {copy.preview}
            </ToggleGroupItem>
            <ToggleGroupItem value="changes" className="px-3">
              {copy.changes}
            </ToggleGroupItem>
          </ToggleGroup>
        )}
      </div>
      {labels.length > 2 && (
        <div className="flex min-w-0 flex-wrap gap-x-6 gap-y-2">
          {!offered && (
            <RunPicker
              id="improve-first-run"
              label={copy.pickFirst}
              value={left}
              labels={labels.filter((label) => label !== right)}
              nameOf={nameOf}
              onChange={setFirst}
            />
          )}
          {right && (
            <RunPicker
              id="improve-second-run"
              label={copy.compareWith}
              value={right}
              labels={labels.filter((label) => label !== left)}
              nameOf={nameOf}
              onChange={setSecond}
            />
          )}
        </div>
      )}
      <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2">
        {sides.map((label) => (
          <Side
            key={label}
            experimentId={record.experiment_id}
            rollout={rollouts[label]!}
            title={nameOf(label)}
            path={path}
            view={view}
          />
        ))}
      </div>
      {!record.decision &&
        options.length > 0 &&
        (record.source_title === null ? (
          <p role="status" className="rounded-lg border p-4 text-sm">
            {copy.sourceDeleted}
          </p>
        ) : (
          <DecisionBar record={record} offered={offered} options={options} />
        ))}
    </section>
  );
}
