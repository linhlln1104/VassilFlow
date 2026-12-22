"use client";

import { useI18n } from "@/core/i18n/hooks";
import { useThreadModelChoice } from "@/core/models/hooks";
import { modelChoiceView } from "@/core/models/strategies";
import type { Model } from "@/core/models/types";
import type { useModelChoices } from "@/core/models/use-model-choices";

/** What limits the list, and why the chat's last run used its model. */
export function ModelPickerFooter({
  choices,
  threadId,
}: {
  choices: ReturnType<typeof useModelChoices>;
  /** The chat whose last run is explained; null before its first run. */
  threadId: string | null;
}) {
  const { t } = useI18n();
  const { configuredModels, localModelsOnly, models, strategies } = choices;
  return (
    <>
      {localModelsOnly && (
        <p className="text-muted-foreground shrink-0 border-t px-3 py-2 text-xs">
          {t.modelPicker.localModelsOnly(
            configuredModels.length - models.length,
          )}
        </p>
      )}
      {strategies.length > 0 && threadId && (
        <ModelChoiceNote threadId={threadId} models={configuredModels} />
      )}
    </>
  );
}

function ModelChoiceNote({
  threadId,
  models,
}: {
  threadId: string;
  models: readonly Model[];
}) {
  const { t } = useI18n();
  const { data } = useThreadModelChoice(threadId);
  const view = modelChoiceView(data, models, t);
  if (!view) return null;
  return (
    <details className="text-muted-foreground shrink-0 border-t px-3 py-2 text-xs">
      <summary className="cursor-pointer break-words">
        {t.modelPicker.choice.lastRun(view.model)}
      </summary>
      <div className="mt-1 max-h-40 space-y-1 overflow-y-auto">
        <p>{view.reason}</p>
        {view.notes.map((note) => (
          <p key={note}>{note}</p>
        ))}
        <ul className="space-y-0.5">
          {view.considered.map((row) => (
            <li key={row.model} className="break-words">
              <span className="text-foreground">{row.model}</span>
              {[...row.facts, ...(row.excluded ? [row.excluded] : [])].map(
                (fact) => ` · ${fact}`,
              )}
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
