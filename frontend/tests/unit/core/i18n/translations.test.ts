import { describe, expect, it } from "@rstest/core";

import { clientTranslations } from "@/core/i18n/client-translations";
import { SUPPORTED_LOCALES } from "@/core/i18n/locale";
import { enUS } from "@/core/i18n/locales/en-US";
import { viVN } from "@/core/i18n/locales/vi-VN";
import { zhCN } from "@/core/i18n/locales/zh-CN";
import { loadTranslations } from "@/core/i18n/translations";

type Shape = string | { [key: string]: Shape };

// React components such as the suggestion icons are objects with `$$typeof`.
function isComponent(value: unknown): boolean {
  return typeof value === "object" && value !== null && "$$typeof" in value;
}

// Functions, strings and icons are leaves; plain objects and arrays recurse.
function shapeOf(value: unknown): Shape {
  if (typeof value === "function") return "function";
  if (value === null || typeof value !== "object") return typeof value;
  if (isComponent(value)) return "component";
  if (
    !Array.isArray(value) &&
    Object.getPrototypeOf(value) !== Object.prototype
  )
    return "object";
  return Object.fromEntries(
    Object.entries(value).map(([key, child]) => [key, shapeOf(child)]),
  );
}

function formatters(
  value: unknown,
  path = "",
): [string, (...args: unknown[]) => unknown][] {
  if (typeof value === "function") {
    return [[path, value as (...args: unknown[]) => unknown]];
  }
  if (value === null || typeof value !== "object" || isComponent(value)) {
    return [];
  }
  return Object.entries(value).flatMap(([key, child]) =>
    formatters(child, path ? `${path}.${key}` : key),
  );
}

function valueAt(root: unknown, path: string): unknown {
  return path
    .split(".")
    .reduce<unknown>(
      (node, key) => (node as Record<string, unknown> | undefined)?.[key],
      root,
    );
}

describe("core copy loading", () => {
  it("loads only the requested overseas and domestic copy", async () => {
    const [english, chinese, vietnamese] = await Promise.all([
      loadTranslations("en-US"),
      loadTranslations("zh-CN"),
      loadTranslations("vi-VN"),
    ]);
    expect(english.inputBox.disclaimer).toBe(
      "VassilFlow is AI and can make mistakes",
    );
    expect(chinese.inputBox.disclaimer).toBe(
      "内容由AI生成，重要信息请务必核查",
    );
    expect(english.channels.descriptions.buzz).toBe(
      "Buzz channels and direct messages through your VassilFlow agent.",
    );
    expect(chinese.channels.descriptions.buzz).toBe(
      "通过 VassilFlow 智能体接收 Buzz 频道消息和私聊。",
    );
    expect(chinese.knowledge.scope.title).toBe("知识库范围");
    expect(vietnamese).toBe(viVN);
    expect(vietnamese.locale.localName).toBe("Tiếng Việt");
    expect(vietnamese.inputBox.disclaimer).not.toBe(
      english.inputBox.disclaimer,
    );
  });

  it("selects a client dictionary for every supported locale", () => {
    expect(Object.keys(clientTranslations).sort()).toEqual(
      [...SUPPORTED_LOCALES].sort(),
    );
    expect(clientTranslations["vi-VN"]).toBe(viVN);
  });

  it.each([
    ["zh-CN", zhCN],
    ["vi-VN", viVN],
  ] as const)("gives %s the same key structure as en-US", (_, dictionary) => {
    expect(shapeOf(dictionary)).toEqual(shapeOf(enUS));
  });

  it("returns strings from every Vietnamese formatter", () => {
    const entries = formatters(viVN);
    expect(entries.length).toBeGreaterThan(100);
    const unchecked: string[] = [];
    for (const [path, format] of entries) {
      const english = valueAt(enUS, path) as (...args: unknown[]) => unknown;
      // The runtime cannot see parameter types, so try the argument kinds the
      // English formatter accepts and require the same of the Vietnamese one.
      const candidates = ["2", 2, "x"].map((arg) =>
        Array.from(
          { length: Math.max(format.length, english.length) },
          () => arg,
        ),
      );
      const args = candidates.find((candidate) => {
        try {
          return typeof english(...candidate) === "string";
        } catch {
          return false;
        }
      });
      if (!args) {
        unchecked.push(path);
        continue;
      }
      const text = format(...args);
      expect(typeof text, path).toBe("string");
      expect((text as string).length, path).toBeGreaterThan(0);
    }
    expect(unchecked).toEqual([]);
  });
});
