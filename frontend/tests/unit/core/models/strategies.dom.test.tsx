import { afterEach, describe, expect, it, rs } from "@rstest/core";
import { cleanup, render, renderHook, screen } from "@testing-library/react";
import type { PropsWithChildren } from "react";

const mocks = rs.hoisted(() => ({
  policy: "any" as "any" | "local_only",
  choice: undefined as unknown,
  models: {} as Record<string, unknown>,
}));
rs.mock("@/core/models/hooks", () => ({
  useModels: () => mocks.models,
  useThreadModelChoice: () => ({ data: mocks.choice }),
}));
rs.mock("@/core/projects/hooks", () => ({
  useProject: (id: string) => ({
    data: id ? { data_policy: mocks.policy } : undefined,
  }),
}));

import { ModelPickerFooter } from "@/components/workspace/model-picker-footer";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import {
  modelChoiceContext,
  modelChoiceView,
  strategyModels,
} from "@/core/models/strategies";
import type { Model } from "@/core/models/types";
import { useModelChoices } from "@/core/models/use-model-choices";

const cloud: Model = {
  id: "cloud",
  name: "cloud",
  model: "cloud-api",
  display_name: "Cloud",
  supports_thinking: true,
  supports_reasoning_effort: true,
  locality: "remote",
};
const local: Model = {
  id: "local",
  name: "local",
  model: "local-api",
  display_name: "Local",
  supports_thinking: false,
  supports_reasoning_effort: false,
  locality: "local",
};
const undeclared: Model = {
  ...local,
  id: "x",
  name: "x",
  locality: "unknown",
};

const wrapper = ({ children }: PropsWithChildren) => (
  <I18nProvider initialLocale="en-US">{children}</I18nProvider>
);

afterEach(cleanup);

describe("modelChoiceContext", () => {
  it("sends a model or a strategy, never both", () => {
    expect(modelChoiceContext("cloud")).toEqual({ model_name: "cloud" });
    expect(modelChoiceContext("auto:economy")).toEqual({
      model_strategy: "economy",
    });
    expect(modelChoiceContext(undefined)).toEqual({});
  });
});

describe("strategyModels", () => {
  it("offers what any model supports and skips unknown strategies", () => {
    const entries = strategyModels(
      ["auto", "toString", "later"],
      [local, cloud],
      enUS,
    );
    expect(entries.map((entry) => entry.name)).toEqual(["auto:auto"]);
    expect(entries[0]?.reasoning?.thinking).toBe("optional");
    expect(
      strategyModels(["auto"], [local, undeclared], enUS)[0]?.reasoning,
    ).toMatchObject({ thinking: "unsupported", effort: null });
    // Nothing to choose between.
    expect(strategyModels(["auto"], [local], enUS)).toEqual([]);
  });
});

describe("modelChoiceView", () => {
  it("explains the choice and drops codes it does not know", () => {
    const view = modelChoiceView(
      {
        run_id: "r",
        model: "local",
        choice: {
          model: "local",
          reason: "auto_direct",
          notes: ["no_prices", "from_the_future"],
          considered: [
            { model: "local", local: true, quality: 3, price: 0 },
            {
              model: "cloud",
              price: 1.5,
              currency: "USD",
              excluded: "no_vision",
            },
            "broken",
          ],
        },
      },
      [local, cloud],
      enUS,
    );
    expect(view).toEqual({
      model: "Local",
      reason: "Auto: a direct answer uses the cheapest model.",
      notes: ["No model has a price, so price did not decide."],
      considered: [
        { model: "Local", facts: ["local", "quality 3/5"], excluded: null },
        {
          model: "Cloud",
          facts: ["1.5 USD per 1M tokens"],
          excluded: "cannot read images",
        },
      ],
    });
  });

  it("is null when no strategy picked the model", () => {
    for (const payload of [
      null,
      { run_id: "r", model: "local", choice: null },
      { choice: { model: "local", reason: "constructor" } },
    ]) {
      expect(modelChoiceView(payload, [local], enUS)).toBeNull();
    }
  });
});

describe("useModelChoices", () => {
  const choices = (projectId: string | null) =>
    renderHook(() => useModelChoices(projectId), { wrapper }).result.current;

  it("starts a chat with the operator's default strategy when it is offered", () => {
    mocks.models = {
      models: [cloud, local],
      strategies: ["auto", "economy"],
      defaultStrategy: "economy",
    };
    expect(choices(null).defaultChoice?.name).toBe("auto:economy");
    expect(choices(null).choices.map((entry) => entry.name)).toEqual([
      "auto:auto",
      "auto:economy",
      "cloud",
      "local",
    ]);
    // An older Gateway sends no strategies.
    mocks.models = { models: [cloud, local] };
    expect(choices(null).defaultChoice?.name).toBe("cloud");
  });

  it("offers only declared local models in a local-only project", () => {
    mocks.models = {
      models: [cloud, local, { ...local, id: "l2", name: "l2" }, undeclared],
      strategies: ["auto"],
      defaultStrategy: "manual",
    };
    mocks.policy = "local_only";
    const restricted = choices("p");
    expect(restricted.models.map((model) => model.name)).toEqual([
      "local",
      "l2",
    ]);
    expect(restricted.defaultChoice?.name).toBe("local");
    // The strategy maps the mode onto a local model, so it offers what those support.
    expect(restricted.strategies[0]?.reasoning?.thinking).toBe("unsupported");
    render(<ModelPickerFooter choices={restricted} threadId={null} />, {
      wrapper,
    });
    expect(screen.getByText(/2 models are hidden/)).toBeTruthy();
    // The policy belongs to the project, not to other chats.
    expect(choices(null).models).toHaveLength(4);
    mocks.policy = "any";
    expect(choices("p").models).toHaveLength(4);
  });

  it("explains the last run only where strategies are offered", () => {
    mocks.choice = {
      choice: { model: "cloud", reason: "performance", considered: [] },
    };
    mocks.models = { models: [cloud, local], strategies: ["auto"] };
    const { rerender } = render(
      <ModelPickerFooter choices={choices(null)} threadId="t" />,
      { wrapper },
    );
    expect(screen.getByText("Last run used Cloud. Why?")).toBeTruthy();
    mocks.models = { models: [cloud, local], strategies: [] };
    rerender(<ModelPickerFooter choices={choices(null)} threadId="t" />);
    expect(screen.queryByText("Last run used Cloud. Why?")).toBeNull();
  });
});
