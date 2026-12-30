"use client";

import { FilesChangedError } from "@/core/harness-search/api";
import { useI18n } from "@/core/i18n/hooks";

import { errorDescription } from "./improve-page-frame";

/** Why the conversation did not take a result. */
export function AcceptError({ error }: { error: unknown }) {
  const { t } = useI18n();
  if (error instanceof FilesChangedError) {
    const copy = t.improve.conflict;
    return (
      <div
        role="alert"
        className="border-destructive/50 flex min-w-0 flex-col gap-2 rounded-lg border p-3 text-sm"
        data-testid="improve-conflict"
      >
        <p className="text-destructive font-medium">{copy.title}</p>
        <p>{copy.body}</p>
        <ul className="list-disc pl-5 font-mono text-xs break-all">
          {error.files.map((path) => (
            <li key={path}>{path}</li>
          ))}
        </ul>
        <p className="text-muted-foreground">{copy.advice}</p>
      </div>
    );
  }
  return (
    <p role="alert" className="text-destructive text-sm break-words">
      {t.improve.results.acceptFailed} {errorDescription(error)}
    </p>
  );
}
