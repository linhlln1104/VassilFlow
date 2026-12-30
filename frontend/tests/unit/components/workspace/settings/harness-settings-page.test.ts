import { describe, expect, it } from "@rstest/core";

import { harnessRows } from "@/components/workspace/settings/harness-settings-page";
import { enUS } from "@/core/i18n/locales/en-US";
import { viVN } from "@/core/i18n/locales/vi-VN";

const settings = {
  progressGuard: true,
  stepBudget: true,
  compactionRearmFraction: 0.5,
  handoffSections: false,
  writeCheck: true,
  runVerdict: true,
  judge: false,
  dataPolicy: "local_only" as const,
  harnessSearch: false,
  harnessSearchMaxK: 1,
  harnessSearchProfile: "reference" as const,
  modelRouting: true,
  autoDelegate: false,
  parallelSubtasks: 3,
};

describe("harnessRows", () => {
  it("lists every harness setting with its value", () => {
    const rows = harnessRows(settings, enUS.settings.harness);
    expect(rows.map((row) => [row.label, row.value])).toEqual([
      ["Progress guard", "On"],
      ["Step budget with a final report", "On"],
      ["Compaction re-arm", "After the history grows by 50%"],
      ["Hand-off sections in summaries", "Off"],
      ["Syntax check after each write", "On"],
      ["Run verdict", "On"],
      ["Judge for subagent reports", "Off"],
      ["Model data policy", "Local models only"],
      ["Automatic model choice", "On"],
      ["Delegation outside Ultra mode", "Off"],
      ["Parallel subtasks on the work board", "Up to 3 at a time"],
      ["Improving requests (Harness²)", "Off"],
    ]);
  });

  it("says when compaction re-arm is off and renders Vietnamese copy", () => {
    const rows = harnessRows(
      { ...settings, compactionRearmFraction: null, dataPolicy: "any" },
      viVN.settings.harness,
    );
    expect(rows[2]).toEqual({
      label: "Kích hoạt lại nén ngữ cảnh",
      value: "Tắt (nén mỗi lần chạm ngưỡng)",
      on: false,
    });
    expect(rows[7]?.value).toBe("Mọi mô hình đã cấu hình");
  });
});
