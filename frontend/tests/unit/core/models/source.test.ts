import { describe, expect, it } from "@rstest/core";

import { countSources, modelSource } from "@/core/models/source";

const models = [
  { name: "a", provider: "OpenAI", locality: "remote" as const },
  { name: "b", provider: "Anthropic", locality: "remote" as const },
  { name: "c", provider: "vLLM", locality: "local" as const },
  { name: "d", locality: "unknown" as const },
];

describe("model sources", () => {
  it("shows only what the operator declared", () => {
    expect(modelSource(models[0])).toEqual({
      local: false,
      provider: "OpenAI",
    });
    expect(modelSource(models[2])).toEqual({ local: true, provider: null });
    expect(modelSource(models[3])).toBeNull();
    expect(modelSource({ provider: "  " })).toBeNull();
    expect(modelSource(undefined)).toBeNull();
  });

  it("counts a group by source and reads no model as the default one", () => {
    expect(countSources(["b", null, "c", "a", "d", "gone"], models)).toEqual([
      { source: { local: false, provider: "OpenAI" }, count: 2 },
      { source: { local: false, provider: "Anthropic" }, count: 1 },
      { source: { local: true, provider: null }, count: 1 },
    ]);
    expect(countSources(["a"], [])).toEqual([]);
  });
});
