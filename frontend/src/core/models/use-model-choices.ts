import { useMemo } from "react";

import { useI18n } from "../i18n/hooks";
import { useProject } from "../projects/hooks";

import { useModels } from "./hooks";
import { strategyEntryName, strategyModels } from "./strategies";

const NO_STRATEGIES: string[] = [];

/** The models and strategies a composer offers for a chat in `projectId`. */
export function useModelChoices(projectId: string | null | undefined) {
  const { t } = useI18n();
  const {
    models: configuredModels,
    strategies: available = NO_STRATEGIES,
    defaultStrategy = "manual",
    tokenUsageEnabled,
  } = useModels();
  const { data: project } = useProject(projectId ?? "");
  // The Gateway refuses other models for a local-only project.
  const localModelsOnly = project?.data_policy === "local_only";
  return useMemo(() => {
    const models = localModelsOnly
      ? configuredModels.filter((model) => model.locality === "local")
      : configuredModels;
    const strategies = strategyModels(available, models, t);
    return {
      configuredModels,
      models,
      strategies,
      /** Everything a saved choice may name. */
      choices: [...strategies, ...models],
      /** What a chat without a saved choice starts with. */
      defaultChoice:
        strategies.find(
          (entry) => entry.name === strategyEntryName(defaultStrategy),
        ) ?? models[0],
      localModelsOnly,
      tokenUsageEnabled,
    };
  }, [
    available,
    configuredModels,
    defaultStrategy,
    localModelsOnly,
    t,
    tokenUsageEnabled,
  ]);
}
