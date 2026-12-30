import type { Model } from "./types";

export interface ModelSource {
  local: boolean;
  /** Who serves the model; null for a local one, which needs no name. */
  provider: string | null;
}

type Declared = Pick<Model, "locality" | "provider">;

/** Where a model runs, as the operator declared it; null when nothing is declared. */
export function modelSource(
  model: Declared | null | undefined,
): ModelSource | null {
  if (model?.locality === "local") return { local: true, provider: null };
  const provider = model?.provider?.trim();
  return provider ? { local: false, provider } : null;
}

/**
 * The sources of a group of agents, most used first. An agent without a model
 * of its own runs on the first model of the list.
 */
export function countSources(
  names: readonly (string | null | undefined)[],
  models: readonly (Declared & Pick<Model, "name">)[],
): { source: ModelSource; count: number }[] {
  const counts = new Map<string, { source: ModelSource; count: number }>();
  for (const name of names) {
    const model = name
      ? models.find((candidate) => candidate.name === name)
      : models[0];
    const source = modelSource(model);
    if (!source) continue;
    const key = source.provider ?? "";
    const entry = counts.get(key);
    if (entry) entry.count += 1;
    else counts.set(key, { source, count: 1 });
  }
  return [...counts.values()].sort((a, b) => b.count - a.count);
}
