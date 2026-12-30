import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "@rstest/core";

import {
  getLocaleByLang,
  normalizeLocale,
  SUPPORTED_LOCALES,
} from "@/core/i18n/locale";

describe("UI locale contract", () => {
  it("supports the same locales as the Gateway and VassilMem", () => {
    const contract = JSON.parse(
      readFileSync(
        resolve(__dirname, "../../../../../contracts/ui_locales.v1.json"),
        "utf-8",
      ),
    ) as { languages: Record<string, string> };

    expect([...SUPPORTED_LOCALES].sort()).toEqual(
      Object.keys(contract.languages).sort(),
    );
  });

  it.each([
    ["vi", "vi-VN"],
    ["vi-VN", "vi-VN"],
    ["VI-vn", "vi-VN"],
    ["zh", "zh-CN"],
    ["zh-TW", "zh-CN"],
    ["en-GB", "en-US"],
    ["fr-FR", "en-US"],
    ["", "en-US"],
    [null, "en-US"],
  ] as const)("normalizes %s to %s", (input, expected) => {
    expect(normalizeLocale(input)).toBe(expected);
  });

  it("maps a bare language code to its locale", () => {
    expect(getLocaleByLang("vi")).toBe("vi-VN");
    expect(getLocaleByLang("zh")).toBe("zh-CN");
    expect(getLocaleByLang("fr")).toBe("en-US");
  });
});
