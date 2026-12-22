import type { Translations } from "../i18n/locales";

import {
  GENERIC_REASONING_EFFORTS,
  getReasoningEffortOptions,
  supportsThinking,
} from "./reasoning";
import type { Model } from "./types";

/**
 * A strategy is offered beside the models and saved like one, so chats,
 * drafts and account preferences need no second field. The prefix keeps the
 * saved value apart from every configured model until the request is built.
 */
const STRATEGY_PREFIX = "auto:";

export type ModelStrategy = keyof Translations["modelPicker"]["strategies"];

export function strategyEntryName(strategy: string): string {
  return `${STRATEGY_PREFIX}${strategy}`;
}

/** What a saved choice means to the Gateway: a model name or a strategy. */
export function modelChoiceContext(choice: unknown): {
  model_name?: string;
  model_strategy?: string;
} {
  if (typeof choice !== "string" || !choice) return {};
  return choice.startsWith(STRATEGY_PREFIX)
    ? { model_strategy: choice.slice(STRATEGY_PREFIX.length) }
    : { model_name: choice };
}

/**
 * Picker entries for the strategies this client can describe. The server maps
 * the mode and effort onto the model it picks, so an entry offers whatever any
 * of the models supports.
 */
export function strategyModels(
  strategies: readonly string[],
  models: readonly Model[],
  t: Translations,
): Model[] {
  // With one model every strategy gives the same answer.
  if (models.length < 2) return [];
  const text = t.modelPicker.strategies;
  const effort = models.some((m) => getReasoningEffortOptions(m).length > 0)
    ? { values: [...GENERIC_REASONING_EFFORTS], default: null, aliases: {} }
    : null;
  return strategies
    .filter((strategy): strategy is ModelStrategy =>
      Object.prototype.hasOwnProperty.call(text, strategy),
    )
    .map((strategy) => ({
      id: strategyEntryName(strategy),
      name: strategyEntryName(strategy),
      display_name: text[strategy].label,
      model: text[strategy].help,
      reasoning: {
        thinking: models.some(supportsThinking) ? "optional" : "unsupported",
        effort,
        history: null,
        source: "legacy",
      },
    }));
}

export type ModelChoiceView = {
  model: string;
  reason: string;
  notes: string[];
  considered: { model: string; facts: string[]; excluded: string | null }[];
};

function lookup(texts: Record<string, string>, key: unknown): string | null {
  return typeof key === "string" &&
    Object.prototype.hasOwnProperty.call(texts, key)
    ? texts[key]!
    : null;
}

/**
 * Turn `GET /api/threads/{id}/model-choice` into display text, or null when no
 * strategy picked the last run's model. The payload is server data, so every
 * field is narrowed and an unknown code is left out.
 */
export function modelChoiceView(
  payload: unknown,
  models: readonly Model[],
  t: Translations,
): ModelChoiceView | null {
  if (typeof payload !== "object" || payload === null) return null;
  const choice = (payload as Record<string, unknown>).choice;
  if (typeof choice !== "object" || choice === null) return null;
  const c = choice as Record<string, unknown>;
  const text = t.modelPicker.choice;
  const reason = lookup(text.reasons, c.reason);
  if (typeof c.model !== "string" || reason === null) return null;
  const label = (name: string) =>
    models.find((model) => model.name === name)?.display_name ?? name;
  return {
    model: label(c.model),
    reason,
    notes: (Array.isArray(c.notes) ? c.notes : [])
      .map((note) => lookup(text.notes, note))
      .filter((note): note is string => note !== null),
    considered: (Array.isArray(c.considered) ? c.considered : []).flatMap(
      (item: unknown) => {
        if (typeof item !== "object" || item === null) return [];
        const row = item as Record<string, unknown>;
        if (typeof row.model !== "string") return [];
        const facts: string[] = [];
        if (row.local === true) facts.push(text.local);
        if (typeof row.quality === "number")
          facts.push(text.quality(row.quality));
        // A price without a currency is a local model's: no charge per token.
        if (typeof row.price === "number" && typeof row.currency === "string")
          facts.push(text.price(row.price, row.currency));
        return [
          {
            model: label(row.model),
            facts,
            excluded: lookup(text.excluded, row.excluded),
          },
        ];
      },
    ),
  };
}
